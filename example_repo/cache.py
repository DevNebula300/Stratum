"""The single, canonical cache for the service.

Architectural decision STR-001 (see .stratum/decisions.json) mandates that
there is exactly ONE cache abstraction in this codebase. Agents adding a
second, parallel caching mechanism create a split-brain consistency hazard
that no single diff reveals -- this is architectural drift.
"""

_INSTANCE = None


class Cache:
    def __init__(self):
        self._store = {}

    def get(self, key):
        return self._store.get(key)

    def set(self, key, value):
        self._store[key] = value


def get_cache():
    global _INSTANCE
    if _INSTANCE is None:
        _INSTANCE = Cache()
    return _INSTANCE
