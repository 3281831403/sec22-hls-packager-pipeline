"""Bounded store for assembled plan results.

The key of an entry is the rendition, the score floor and the limit: the
three things that decide what a result list contains.  The store never holds
more residents than its capacity; when it is full the oldest entry is
dropped (first in, first out), which keeps eviction deterministic — the same
sequence of requests always leaves the store in the same state.  A capacity
of zero simply turns the store off.

Values are handed back exactly as they were stored.
"""

from __future__ import annotations


class Cache:
    """A small key/value store with a bounded resident count."""

    def __init__(self, capacity=8):
        self.capacity = max(0, int(capacity))
        self._data = {}
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key_of(spec):
        return (spec.get("level"), spec.get("min_score"), spec.get("limit"))

    def get(self, spec):
        key = self.key_of(spec)
        if key in self._data:
            self.hits += 1
            return self._data[key]
        self.misses += 1
        return None

    def put(self, spec, value):
        if self.capacity <= 0:
            return
        key = self.key_of(spec)
        if key in self._data:
            self._data[key] = value
            return
        while len(self._data) >= self.capacity:
            self._data.pop(next(iter(self._data)))
        self._data[key] = value

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._data)}

    def keys(self):
        return sorted(self._data, key=repr)
