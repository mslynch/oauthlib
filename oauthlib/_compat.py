"""Sync-side compat helper. Hand-written twin of `oauthlib/_async/_compat.py`.

Identity function: on the sync path, user-supplied callables are required
to be sync, so we pass results through unchanged. Returning a coroutine
from a sync user callable will fail later when the caller tries to use
the result — this is the same failure mode as direct sync invocation.
"""
from __future__ import annotations

from typing import Any


def _maybe_await(result: Any) -> Any:
    return result
