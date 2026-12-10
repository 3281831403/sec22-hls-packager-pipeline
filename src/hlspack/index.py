"""Scores and per level postings for the HLS packaging planner.

A clip is only filed under a rendition it can actually serve: its width and
height must both reach the rendition's.  Clips that are too small for a level
never appear in that level's short list, so a plan can walk the short list for
its level and never has to re-check the source size, and a level's candidates
are never polluted by clips that could not be delivered there.

The predicted score combines bitrate headroom with a small penalty for very
long clip lists::

    score = 100 + 900 * min(kbps, level kbps) // level kbps - segs // 400

clamped to ``[0, SCORE_MAX]``.  The result is always a plain ``int``.

Serialisation writes the structure out as compact JSON: records are stored as
six element rows (key, encoder, w, h, kbps, segs) and the postings of all
levels share one flat id table plus a length per level, which is both smaller
and stable.  The payload carries no wall clock reading, so serialising the same
index twice yields the same bytes, and deserialising then reserialising
reproduces the input byte for byte.

One unit is charged per clip filed -- placing a clip under several renditions
does not multiply the charge, because the placements are one filing decision.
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

_MAGIC = "HLS1"

_ROW_FIELDS = ("clip", "codec", "w", "h", "kbps", "segs")


def fits(record, level):
    """Whether a clip's source is large enough to serve a rendition."""
    return record["w"] >= level["w"] and record["h"] >= level["h"]


def score_of(record, level):
    """Predicted score for one clip at one rendition, in ``[0, SCORE_MAX]``."""
    headroom = (900 * min(record["kbps"], level["kbps"])) // level["kbps"]
    length_penalty = record["segs"] // 400
    return max(0, min(SCORE_MAX, 100 + headroom - length_penalty))


def _structure(records, postings):
    return {
        "records": list(records),
        "levels": [dict(level) for level in LEVELS],
        "postings": postings,
        "indexed": sum(len(ids) for ids in postings.values()),
    }


def build(records, meter=None):
    """File every clip under the renditions it can serve.

    Each posting is ordered best first -- score descending, clip key ascending
    -- so a plan can read it from the top and stop as soon as the floor or the
    limit is reached without touching the rest of the level.

    One unit is charged per clip filed, whatever number of renditions it lands
    in: the placements are a single filing decision over the clip table.
    """
    meter = meter if meter is not None else Meter()
    postings = {level["name"]: [] for level in LEVELS}
    for level in LEVELS:
        name = level["name"]
        eligible = [record for record in records if fits(record, level)]
        eligible.sort(key=lambda record: (-score_of(record, level), record["clip"]))
        postings[name] = [record["id"] for record in eligible]
    meter.charge(len(records))
    return _structure(records, postings)


def _row(record):
    return [record[name] for name in _ROW_FIELDS]


def serialize(index):
    """Write the index out as bytes, deterministically and compactly.

    The payload is compact JSON under zlib, so the byte cost tracks the amount
    of distinct information rather than the spelling of the container.  The
    same index always serialises to the same bytes and a deserialised index
    reserialises to its input exactly.
    """
    names = [level["name"] for level in LEVELS]
    postings = index["postings"]
    flat = []
    sizes = []
    for name in names:
        ids = postings.get(name, [])
        sizes.append(len(ids))
        flat.extend(ids)
    payload = {
        "magic": _MAGIC,
        "records": [_row(record) for record in index["records"]],
        "levels": [[level["name"], level["w"], level["h"], level["kbps"]] for level in LEVELS],
        "sizes": sizes,
        "ids": flat,
    }
    data = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return zlib.compress(data, 9)


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    try:
        raw = zlib.decompress(data)
        payload = json.loads(raw.decode("utf-8"))
    except (zlib.error, UnicodeDecodeError, ValueError):
        raise ValueError("unknown index payload") from None
    if payload.get("magic") != _MAGIC:
        raise ValueError("unknown index payload")
    records = []
    for position, row in enumerate(payload["records"]):
        record = {"id": position}
        record.update(zip(_ROW_FIELDS, row))
        records.append(record)
    sizes = payload["sizes"]
    ids = payload["ids"]
    postings = {}
    cursor = 0
    for level in LEVELS:
        name = level["name"]
        try:
            size = sizes[len(postings)]
        except IndexError:
            raise ValueError("unknown index payload") from None
        postings[name] = list(ids[cursor:cursor + size])
        cursor += size
    if cursor != len(ids):
        raise ValueError("unknown index payload")
    return _structure(records, postings)
