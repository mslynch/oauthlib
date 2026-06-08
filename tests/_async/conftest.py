"""Configure pytest-asyncio for tests under tests/_async/.

These tests exercise the async tree at `oauthlib._async.*` (and the
`oauthlib.{oauth1,oauth2,openid}.aio` re-export shims) directly. The
parallel sync tests under tests/{oauth1,oauth2,openid}/ stay synchronous
and import from `oauthlib.{oauth1,oauth2,openid}` as before.
"""
import pytest


# `asyncio_mode = auto` means every `async def test_*` runs as an asyncio
# test without needing `@pytest.mark.asyncio` on each. See
# https://pytest-asyncio.readthedocs.io/en/latest/concepts.html#modes
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    for item in items:
        if isinstance(item, pytest.Function) and item.get_closest_marker("asyncio") is None:
            # AsyncIO test detection: if the test function is a coroutine
            # function, mark it for the asyncio plugin.
            import inspect
            if inspect.iscoroutinefunction(item.function):
                item.add_marker(pytest.mark.asyncio)
