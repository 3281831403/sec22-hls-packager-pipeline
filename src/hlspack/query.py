"""Request validation and result assembly.

Validation is strict: a request must have exactly the documented keys with the
documented types and ranges.  ``level`` must name a rendition, ``min_score``
must be an ``int`` (booleans are not accepted) inside ``[0, SCORE_MAX]`` and
``limit`` must be an ``int`` inside ``[1, LIMIT_MAX]``.  A request that fails
any check is rejected without touching the cache, the counters or the meter,
so a rejected request never changes the summary or the serialised index and
never populates a result with a size the caller did not earn.

Each level's postings are kept in best-first order (score descending, clip key
ascending), so assembly walks the short list from the top, stops at the first
hit that misses the floor and stops again once the limit is reached.  The floor
is therefore applied before trimming, and the answer is exactly the one an
independent reading of the batch would give.

The cache is consulted first: a hit hands back a fresh copy and costs nothing.
A miss inspects the posting and charges one unit per candidate read.
"""

from __future__ import annotations

from . import Meter
from . import index as index_mod

SCORE_MAX = 1000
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
        return False, "bad_score"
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


def _assemble(index, spec, meter):
    name = spec["level"]
    limit = spec["limit"]
    floor = spec["min_score"]
    level = index_mod.LEVEL_BY_NAME[name]

    by_id = index["records"]
    hits = []
    for record_id in index["postings"].get(name, ()):
        meter.charge(1)
        record = by_id[record_id]
        score = index_mod.score_of(record, level)
        if score < floor:
            break
        hits.append(_hit(record, name, score))
        if len(hits) >= limit:
            break
    return hits


def run(index, cache, spec, meter=None):
    """Assemble the hits for a request."""
    meter = meter if meter is not None else Meter()
    hits = cache.get(spec)
    if hits is not None:
        return hits
    hits = _assemble(index, spec, meter)
    cache.put(spec, hits)
    return hits
