"""Intake for raw manifest lines.

Intake is strict: a line is only accepted when it has exactly the six
documented segments, the clip key matches the key shape, the encoder name
(after lower-casing) is a known kind, and every numeric field is a digit
string inside its accepted bounds and step.  Anything else is dropped with a
reason code, and dropped lines never reach the index or the clip table.

One unit is charged per line examined, kept or dropped.
"""

from __future__ import annotations

import re

from . import Meter

KINDS = ("h264", "hevc", "av1", "vp9")
INT_FIELDS = ("w", "h", "kbps", "segs")
RULES = {"w": (128, 7680, 2), "h": (128, 4320, 2), "kbps": (200, 80000, 1), "segs": (1, 3600, 1)}
NFIELDS = 6

_KEY_RE = re.compile(r"[a-z][a-z0-9_-]{1,15}\Z")
_DIGITS = re.compile(r"[0-9]{1,7}\Z")


def clean_kind(kind):
    """Normalise an encoder spelling for filing."""
    return kind.lower()


def _bump(reasons, code):
    reasons[code] = reasons.get(code, 0) + 1


def parse_lines(lines, meter=None):
    """Split raw lines into records.

    Returns ``(records, reasons)``.  ``reasons`` maps a short code to the number
    of lines dropped for it; ids are assigned in acceptance order starting at 0.
    """
    meter = meter if meter is not None else Meter()
    records = []
    reasons = {}
    for line in lines:
        meter.charge(1)
        parts = line.strip().split("|")
        if len(parts) != NFIELDS:
            _bump(reasons, "bad_fields")
            continue
        key = parts[0]
        if not _KEY_RE.match(key):
            _bump(reasons, "bad_key")
            continue
        kind = clean_kind(parts[1])
        if kind not in KINDS:
            _bump(reasons, "bad_kind")
            continue
        values = {}
        bad = None
        for name, text in zip(INT_FIELDS, parts[2:]):
            if not _DIGITS.match(text):
                bad = name
                break
            value = int(text)
            low, high, step = RULES[name]
            if value % step or not (low <= value <= high):
                bad = name
                break
            values[name] = value
        if bad is not None:
            _bump(reasons, "bad_" + bad)
            continue
        record = {"id": len(records), "clip": key, "codec": kind}
        record.update(values)
        records.append(record)
    return records, reasons
