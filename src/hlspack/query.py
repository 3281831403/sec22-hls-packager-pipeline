"""Request validation and result assembly.

Validation is strict: a request must carry exactly the three documented keys,
a known level, an integer score floor inside 0..1000 and an integer limit
inside 1..50.  Rejected requests never reach the index, the cache or the
run statistics.

Assembly walks the pre-sorted posting list for the requested level, applies
the score floor while scanning and stops as soon as the limit is filled, so a
plan never examines more of the library than the answer needs.  Assembled
answers are memoised per (level, floor, limit); a repeat of a request returns
the same answer without re-walking the postings.

One unit is charged per assembled request plus one per emitted hit; a request
served from the store charges nothing.
"""

from __future__ import annotations

from . import Meter
from . import index as index_mod

SCORE_MAX = index_mod.SCORE_MAX
LIMIT_MAX = 50

_FIELDS = ("level", "min_score", "limit")


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def validate(spec):
    """Return ``(ok, reason)`` for a request."""
    if not isinstance(spec, dict):
        return False, "bad_spec"
    if set(spec) != set(_FIELDS):
        return False, "bad_keys"
    level = spec["level"]
    if not isinstance(level, str) or level not in index_mod.LEVEL_BY_NAME:
        return False, "bad_level"
    floor = spec["min_score"]
    if not _is_int(floor) or not (0 <= floor <= SCORE_MAX):
        return False, "bad_floor"
    limit = spec["limit"]
    if not _is_int(limit) or not (1 <= limit <= LIMIT_MAX):
        return False, "bad_limit"
    return True, ""


def _hit(record, name, score):
    return {
        "id": record["clip"],
        "level": name,
        "score": score,
        "kbps": record["kbps"],
    }


def run(index, cache, spec, meter=None):
    """Assemble the hits for a request."""
    meter = meter if meter is not None else Meter()
    hits = cache.get(spec)
    if hits is not None:
        return list(hits)
    meter.charge(1)
    name = spec["level"]
    limit = spec["limit"]
    floor = spec["min_score"]
    level = index_mod.LEVEL_BY_NAME[name]
    records = index["records"]

    hits = []
    for rid in index["postings"][name]:
        record = records[rid]
        score = index_mod.score_of(record, level)
        if score < floor:
            break  # postings are sorted best first
        hits.append(_hit(record, name, score))
        if len(hits) >= limit:
            break
    meter.charge(len(hits))
    cache.put(spec, hits)
    return list(hits)
