"""Scores and per level postings for the HLS packaging planner.

A clip is filed only under the renditions its source dimensions can actually
feed, and each posting list is kept sorted best first (score descending, clip
name as tie-break) so a plan can walk the head of one short list instead of
the whole library.  The score is clamped to the documented 0..1000 range.

Serialisation is a compact, deterministic payload: the records and nothing
derived from them (postings are rebuilt on load), compressed so the on-disk
size stays proportional to the number of clips rather than the number of
placements.  No wall-clock readings are included, so the same batch always
serialises to the same bytes, and a load/save round trip is byte identical.

One unit is charged per clip filed.
"""

from __future__ import annotations

import json
import zlib

from . import Meter

LEVELS = (
    {"name": "l240", "w": 320, "h": 180, "kbps": 400},
    {"name": "l360", "w": 640, "h": 360, "kbps": 800},
    {"name": "l480", "w": 854, "h": 480, "kbps": 1500},
    {"name": "l720", "w": 1280, "h": 720, "kbps": 2800},
    {"name": "l1080", "w": 1920, "h": 1080, "kbps": 5500},
)

LEVEL_BY_NAME = {level["name"]: level for level in LEVELS}

SCORE_MAX = 1000

_MAGIC = "HLS2"


def score_of(record, level):
    """Predicted score for one clip at one rendition, clamped to 0..1000."""
    score = 100 + (900 * min(record["kbps"], level["kbps"])) // level["kbps"] - record["segs"] // 400
    return max(0, min(SCORE_MAX, score))


def _fits(record, level):
    return record["w"] >= level["w"] and record["h"] >= level["h"]


def _postings_for(records):
    postings = {}
    for level in LEVELS:
        fitting = [record for record in records if _fits(record, level)]
        fitting.sort(key=lambda record: (-score_of(record, level), record["clip"]))
        postings[level["name"]] = [record["id"] for record in fitting]
    return postings


def _structure(records, postings):
    return {
        "records": list(records),
        "levels": [dict(level) for level in LEVELS],
        "postings": postings,
        "indexed": sum(len(ids) for ids in postings.values()),
    }


def build(records, meter=None):
    """File every clip under the renditions it fits; one unit per clip."""
    meter = meter if meter is not None else Meter()
    meter.charge(len(records))
    return _structure(records, _postings_for(records))


def serialize(index):
    """Write the index out as deterministic bytes."""
    payload = {
        "magic": _MAGIC,
        "records": index["records"],
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return zlib.compress(raw, 9)


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    payload = json.loads(zlib.decompress(data).decode("utf-8"))
    if payload.get("magic") != _MAGIC:
        raise ValueError("unknown index payload")
    records = payload["records"]
    for position, record in enumerate(records):
        record["id"] = position
    return _structure(records, _postings_for(records))
