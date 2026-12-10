"""Bounded store for assembled plan results.

The key of an entry is the rendition, the score floor and the limit: the three
things that decide which hits a request may return.  When the store is full the
least recently used resident is dropped, so a burst of distinct requests cannot
grow it without bound and the choice of victim never depends on chance: the
same sequence of calls always leaves the same residents behind.

Values are handed back as fresh copies, so a caller that reorders or trims a
result cannot corrupt what a later request sees.  Nothing is retained when the
capacity is zero.
"""

from __future__ import annotations

from collections import OrderedDict


class Cache:
    """A small key/value store with a bounded resident count."""

    def __init__(self, capacity=8):
        capacity = int(capacity)
        self.capacity = capacity if capacity > 0 else 0
        self._data = OrderedDict()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key_of(spec):
        return (spec.get("level"), spec.get("min_score"), spec.get("limit"))

    def get(self, spec):
        key = self.key_of(spec)
        value = self._data.get(key)
        if value is None:
            self.misses += 1
            return None
        self.hits += 1
        self._data.move_to_end(key)
        return [dict(hit) for hit in value]

    def put(self, spec, value):
        key = self.key_of(spec)
        self._data[key] = tuple(dict(hit) for hit in value)
        self._data.move_to_end(key)
        while len(self._data) > self.capacity:
            self._data.popitem(last=False)

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._data)}

    def keys(self):
        return sorted(self._data, key=repr)
