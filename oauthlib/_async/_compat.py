# unasync: skip
"""Async-side compat helpers. The sync twin lives at `oauthlib/_compat.py`
and is hand-written (not generated), because `_maybe_await` has different
semantics on each side: async awaits if needed, sync is identity.
"""
from __future__ import annotations

import inspect
from typing import Any


async def _maybe_await(result: Any) -> Any:
    """Await `result` if it's awaitable; otherwise return it as-is.

    Used at validator and user-callback dispatch sites so async endpoints
    accept both sync and async user callables. The sync twin in
    `oauthlib/_compat.py` is the identity function.
    """
    if inspect.isawaitable(result):
        return await result
    return result
