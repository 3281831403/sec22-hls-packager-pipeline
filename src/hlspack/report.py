"""Run summary.

The summary is the only thing most operators look at, so it stays small and
flat: counters, the busiest encoders and the segment total.  It contains no
wall-clock readings, so the same run always renders the same text, byte for
byte.
"""

from __future__ import annotations

import json

from . import __version__


def build(state):
    """Collect the counters for a run."""
    stats = state["stats"]

    per_kind = {}
    for record in state["records"]:
        name = record["codec"]
        per_kind[name] = per_kind.get(name, 0) + 1
    busiest = sorted(per_kind.items(), key=lambda pair: (-pair[1], pair[0]))[:3]

    accepted = int(stats.get("accepted", 0))
    rejected = int(stats.get("rejected", 0))
    cache_stats = state["cache"].stats()
    return {
        "clips": accepted,
        "rejected": rejected,
        "reject_reasons": dict(stats.get("reject_reasons", {})),
        "total": accepted + rejected,
        "indexed": int(state["index"]["indexed"]),
        "plans": int(stats.get("plans", 0)),
        "candidates": int(stats.get("candidates", 0)),
        "cache_hits": int(cache_stats["hits"]),
        "cache_misses": int(cache_stats["misses"]),
        "top_codecs": [[name, count] for name, count in busiest],
        "segments": sum(int(record["segs"]) for record in state["records"]),
        "version": __version__,
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1)
