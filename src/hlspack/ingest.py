"""Intake for raw manifest lines.

Every line is checked against the documented manifest grammar before it is
filed: six pipe separated fields, a lower case key, a known encoder name and
four integer fields inside their accepted bounds.  A line that fails any check
is dropped whole -- a number that does not parse is never turned into zero and
a misspelt encoder is never repaired.  Dropped lines are tallied by reason so
the run summary can account for them without touching any other counter.

Accounting is one unit per inspected line for the split; filing an accepted
clip under its renditions is charged separately by :mod:`hlspack.index`.
"""

from __future__ import annotations

import re

from . import Meter

KINDS = ("h264", "hevc", "av1", "vp9")

INT_FIELDS = ("w", "h", "kbps", "segs")
RULES = {
    "w": (128, 7680, 2),
    "h": (128, 4320, 2),
    "kbps": (200, 80000, 1),
    "segs": (1, 3600, 1),
}

_FIELDS = 6
_KEY_RE = re.compile(r"[a-z][a-z0-9_-]{1,15}\Z")
_DIGITS_RE = re.compile(r"[0-9]{1,7}\Z")


def clean_kind(kind):
    """Normalise an encoder spelling for display.

    Case is the only thing normalised: a misspelt or padded name still has to
    match a known encoder exactly, so it is rejected rather than repaired.
    """
    return kind.lower()


def _bump(reasons, code):
    reasons[code] = reasons.get(code, 0) + 1


def _number(text, name):
    """Parse one integer field, returning ``None`` when it is out of range."""
    if not _DIGITS_RE.match(text):
        return None
    value = int(text)
    low, high, step = RULES[name]
    if step > 1 and value % step:
        return None
    if not (low <= value <= high):
        return None
    return value


def parse_line(line, meter=None):
    """Split one raw line into a record or a rejection reason.

    Returns ``(record, reason)`` where exactly one of the two is ``None``.
    The record carries no id; the caller assigns ids in acceptance order.
    """
    meter = meter if meter is not None else Meter()
    meter.charge(1)
    parts = line.strip().split("|")
    if len(parts) != _FIELDS:
        return None, "bad_fields"
    key, kind = parts[0], parts[1]
    if not _KEY_RE.match(key):
        return None, "bad_key"
    kind = clean_kind(kind)
    if kind not in KINDS:
        return None, "bad_kind"
    record = {"clip": key, "codec": kind}
    for name, text in zip(INT_FIELDS, parts[2:]):
        value = _number(text, name)
        if value is None:
            return None, "bad_" + name
        record[name] = value
    return record, None


def parse_lines(lines, meter=None):
    """Split raw lines into records.

    Returns ``(records, reasons)``.  ``reasons`` maps a short code to the number
    of lines dropped for it; ids are assigned in acceptance order starting at 0.
    """
    meter = meter if meter is not None else Meter()
    records = []
    reasons = {}
    for line in lines:
        record, reason = parse_line(line, meter=meter)
        if reason is not None:
            _bump(reasons, reason)
            continue
        record["id"] = len(records)
        records.append(record)
    return records, reasons
