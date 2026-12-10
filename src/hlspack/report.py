"""Run summary.

The summary is the only thing most operators look at, so it stays small and
flat: counters plus the busiest encoders.  It is rendered with a readable
layout because it is pasted into hand-over tickets.

Every field is a function of the accepted batch and of the requests that were
answered, never of the wall clock, so two runs over the same input produce the
same summary character for character.  ``top_codecs`` is ordered by count
descending and then by name, so ties cannot reshuffle between runs.
"""

from __future__ import annotations

import json


def build(state):
    """Collect the counters for a run."""
    stats = state["stats"]
    records = state["records"]

    per_kind = {}
    for record in records:
        name = record["codec"]
        per_kind[name] = per_kind.get(name, 0) + 1
    ranked = sorted(per_kind.items(), key=lambda pair: (-pair[1], pair[0]))
    busiest = [[name, count] for name, count in ranked[:3]]

    accepted = len(records)
    rejected = int(stats.get("rejected", 0))
    cache_stats = state["cache"].stats()
    return {
        "clips": accepted,
        "rejected": rejected,
        "reject_reasons": dict(sorted(stats.get("reject_reasons", {}).items())),
        "total": accepted + rejected,
        "indexed": int(state["index"].get("indexed", 0)),
        "plans": int(stats.get("plans", 0)),
        "candidates": int(stats.get("candidates", 0)),
        "cache_hits": int(cache_stats["hits"]),
        "cache_misses": int(cache_stats["misses"]),
        "top_codecs": busiest,
        "segments": sum(int(record["segs"]) for record in records),
        "version": "1",
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1, sort_keys=True)
