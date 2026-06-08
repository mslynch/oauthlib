# Async support: design notes

This document explains how oauthlib's async API works, the design decisions
behind it, and what's still on the punch list. Read it before editing any
file under `oauthlib/_async/` or before adding async functionality.

## The short version

- The async tree under `oauthlib/_async/...` is the **source of truth**.
- The sync tree at `oauthlib/{oauth1,oauth2,openid}/...` is **generated**
  from it by [`tox -e gen`](../../tox.ini) (or `make gen`), which calls
  [`oauthlib/_scripts/gen_sync.py`](../../oauthlib/_scripts/gen_sync.py).
  The generator strips `async`/`await` using the
  [`unasync`](https://github.com/python-trio/unasync) library.
- The sync API at `oauthlib.{oauth1,oauth2,openid}` is **unchanged** for
  existing users. The async API lives at `oauthlib.{oauth1,oauth2,openid}.aio`
  with **identical class names** — only the module path differs.
- Generated files carry an `@generated` header and are checked into git.
  CI ([`.github/workflows/codegen.yml`](../../.github/workflows/codegen.yml))
  fails if they're stale.

## Why `unasync`, why async-as-source

We evaluated three strategies for adding async support:

1. **`unasync` codegen, async → sync.** Write async as source, strip
   `async`/`await` to generate sync. One source of truth, one set of
   behavior tests. Used by `httpx`, `urllib3`, `sqlalchemy`. **Chosen.**
2. Hand-written parallel async layer over a shared core. Roughly double
   the code-review surface; drifts over time.
3. Sync core + `asyncio.to_thread`-wrapped adapters. "Fake async" — no
   real concurrency benefit, and it encourages users to run blocking DB
   calls inside an event loop, which is the footgun we'd be enabling.

We picked (1) because oauthlib is already sans-I/O: signing, parsing, and
formatting are pure computation. The only I/O is in the user-provided
`RequestValidator` subclass's DB-lookup methods. So the only thing that
needs `await` is the call site where the library hands off to user code
— exactly the kind of mechanical, line-by-line transformation `unasync`
was built for.

We chose **async as source** (vs. sync as source like `urllib3` does)
because new code is more interesting to read with the `await` annotations
present. The generator strips them; it can't add them. So if you only
have sync, you have to mark every site that needs an `await` by hand —
a much bigger ongoing tax than removing `await`s mechanically.

## Public namespace

We chose the `aio` sub-namespace over `Async`-prefixed names:

```python
# sync, unchanged
from oauthlib.oauth2 import WebApplicationServer, RequestValidator

# async, new
from oauthlib.oauth2.aio import WebApplicationServer, RequestValidator
```

vs. the alternative we rejected:

```python
from oauthlib.oauth2 import WebApplicationServer, AsyncWebApplicationServer
```

Two reasons:
- **Class names match across trees.** The `unasync` rule table is smaller
  (no `AsyncFoo` → `Foo` renames for every class) and the user-facing
  identifiers don't accumulate a prefix that they have to type every time.
- **Easier mental model.** A downstream library targeting only the async
  surface (e.g. an `httpx-oauthlib`) imports from `oauthlib.oauth2.aio`
  and gets names that match the rest of its async ecosystem. The
  `Async`-prefix convention works for `httpx` because there are exactly
  two names (`Client`, `AsyncClient`); oauthlib has dozens.

## Layout

```
oauthlib/
  _async/                         # hand-written, source of truth
    _compat.py                    # async _maybe_await helper
    oauth1/rfc5849/...
    oauth2/rfc6749/...
    oauth2/rfc8628/...
    openid/connect/core/...
  _compat.py                      # SYNC twin of _async/_compat.py (hand-written)
  _scripts/                       # not shipped in wheels
    gen_sync.py                   # codegen entry point
    _to_async.py                  # one-shot AST converter, used to seed _async/
  oauth1/                         # generated sync (this is today's tree)
    aio/__init__.py               # hand-written re-export shim
    rfc5849/...                   # generated
  oauth2/
    aio/__init__.py               # hand-written re-export shim
    rfc6749/...                   # generated
    rfc8628/...                   # generated
  openid/
    aio/__init__.py               # hand-written re-export shim
    connect/core/...              # generated
  common.py                       # untouched (pure utils)
  signals.py                      # untouched
  uri_validate.py                 # untouched
```

### What stays sync and is NOT moved into `_async/`

The following are imported from both trees and don't need duplication
because they perform no I/O:

- `oauthlib/common.py`, `oauthlib/signals.py`, `oauthlib/uri_validate.py`
- All `errors.py` modules (just exception classes)
- All `clients/` directories (request builders — they assemble headers
  and signatures, they never await)
- `oauthlib/oauth1/rfc5849/__init__.py` (contains the OAuth1 `Client`
  class and signature constants)
- `oauthlib/oauth1/rfc5849/signature.py` (pure crypto)
- `oauthlib/oauth2/rfc6749/parameters.py`, `utils.py`

For the async tree to import from these via *relative* imports, we use
small stub modules (marked `# unasync: skip` so the codegen ignores them)
at e.g. `oauthlib/_async/oauth2/rfc6749/errors.py` that just re-export
from the sync side.

## The `_maybe_await` helper

User code can hand us callables in three places:

1. `RequestValidator` subclasses — methods like `validate_client_id`,
   `save_bearer_token`. These are abstract; on the async base class
   they're declared `async def`, and users must subclass with `async def`
   too.
2. Custom pre/post validator chains registered on a grant type, e.g.
   `server.auth_grant.custom_validators.pre_token.append(...)`.
3. `token_generator` / `refresh_token_generator` passed to `BearerToken`.

For #1 the contract is strict: async base, async overrides. The user
imports `RequestValidator` from `oauthlib.oauth2.aio` or
`oauthlib.oauth2`; the two are unrelated classes.

For #2 and #3 the contract is **lenient on the async side, strict on the
sync side**. The async tree wraps the call with `_maybe_await`:

```python
# oauthlib/_async/_compat.py
async def _maybe_await(result):
    if inspect.isawaitable(result):
        return await result
    return result
```

So async user callables (`async def my_pre_token(req): ...`) and sync
callables (`def my_pre_token(req): ...`) both work on the async server.

After codegen, the sync output looks like `_maybe_await(callback(req))`
(no `await`), pointing at the hand-written sync twin at
[`oauthlib/_compat.py`](../../oauthlib/_compat.py) — which is the
identity function. So sync users get exactly today's behavior with one
extra function-call frame.

**Why two hand-written `_compat.py` files instead of one shared module:**
`unasync` does per-token rewriting, not module-path rewriting. To keep
the import path right in both trees, the `_async/_compat.py` module's
absolute import path (`oauthlib._async._compat`) is rewritten to
`oauthlib._compat` by a string substitution applied after the unasync
pass — see `POST_SUBSTITUTIONS` in `gen_sync.py`.

## Why `RequestValidator` is two classes, not one

We considered three ways to handle the validator contract:

1. **Two ABCs, one per tree** (chosen). Users subclass `RequestValidator`
   from `oauthlib.oauth2` for sync, or from `oauthlib.oauth2.aio` for
   async. If a project ships both a sync and an async surface, it writes
   two subclasses.
2. A `SyncToAsyncValidatorAdapter` that wraps a sync validator and runs
   each method in `asyncio.to_thread`. Rejected — encourages users to
   shove blocking DB calls into an event loop.
3. One unified class where each method is either sync or async, dispatched
   at runtime via `inspect.iscoroutinefunction`. Rejected — defeats the
   point of codegen and adds an attribute lookup to every validator call.

Option (1) means ~30 method signatures duplicated in user code if a
project ships both surfaces. Real-world auth servers that ship both
already maintain parallel sync/async DB layers and won't blink at this.

## Codegen mechanics

`gen_sync.py` walks `oauthlib/_async/{oauth1,oauth2,openid}/` and emits
the corresponding files under `oauthlib/{oauth1,oauth2,openid}/`. Files
are skipped if:

- They're named `__init__.py` (those are hand-written re-export glue),
- Their first 5 lines contain the marker `# unasync: skip` (the shared
  utility stubs).

For each generated file, in order:

1. `unasync` strips `async`/`await` and applies token-level replacements
   (e.g. `AsyncMock` → `MagicMock` for tests).
2. A post-pass applies string-level replacements that `unasync` can't
   express in a single NAME token (e.g.
   `oauthlib._async._compat` → `oauthlib._compat`,
   `oauthlib._async.oauth2` → `oauthlib.oauth2`).
3. The `@generated` header is prepended.

The result is checked into git. CI re-runs the generator and fails if
`git diff --exit-code` is non-empty.

### Seeding the `_async/` tree from scratch: `_to_async.py`

There's a second script,
[`oauthlib/_scripts/_to_async.py`](../../oauthlib/_scripts/_to_async.py),
that does AST-based async-marking — it identifies which methods call the
validator (or call other already-async methods), marks them `async def`,
and inserts `await` at the call sites. This was used **once**, to seed
the async tree from the existing sync code. **You don't run it
day-to-day.** It's kept in-tree as documentation of how the initial
conversion was done, and so future re-conversions of any file the
generator can't handle can reuse it.

It has known limitations (see `Known limitations` below); it's a
seeding aid, not a maintained tool.

## Workflow: making a change

If you're adding a feature or fixing a bug that touches code in the
generated tree:

1. Find the corresponding file under `oauthlib/_async/`.
2. Edit it (write `async def`, use `await` at validator calls).
3. Run `tox -e gen` (or `make gen`).
4. Run the test suite: `pytest tests/`.
5. Commit both the `_async/` source change AND the regenerated sync
   files. A pre-commit hook will regenerate locally if you forget.

If you edit a generated file directly: the next `tox -e gen` will
overwrite your change. The `@generated` header tells you you're in the
wrong place.

## Writing async tests

Two patterns work:

**Pytest-style (used by smoke tests):**

```python
import pytest
from oauthlib.oauth2.aio import IntrospectEndpoint

@pytest.mark.asyncio
async def test_introspect(...):
    ...
```

**unittest-style (used by the ported test suite):**

```python
import unittest
from oauthlib.oauth2.aio import IntrospectEndpoint, RequestValidator

class IntrospectEndpointTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.validator = AsyncMock(spec=RequestValidator)
        ...

    async def test_introspect(self):
        ...
```

Use `unittest.mock.AsyncMock` instead of `MagicMock` for the validator
— every method on the async `RequestValidator` is a coroutine function,
and `AsyncMock` makes mocked return values awaitable.

The existing sync tests under `tests/{oauth1,oauth2,openid}/` keep
working unchanged against the (generated) sync tree.

[`tests/_async/oauth2/test_introspect_endpoint.py`](../../tests/_async/oauth2/test_introspect_endpoint.py)
is a line-by-line port of the sync introspect test — use it as the
template for migrating the rest of the test suite.

## Known limitations

- **`_to_async.py` doesn't handle cross-class method calls.** When
  converting a file that calls `token_handler.create_token(...)` where
  `token_handler` is a `BearerToken` instance, the AST walker can't know
  the type. Six such sites in oauth2 grant_types had to be `await`-ed by
  hand. The same pattern likely exists in oauth1/openid.
- **`expires_in` on `BearerToken` stays sync-only.** Currently it's an
  int or a sync callable. We didn't make it async-callable because there
  was no compelling use case and async expires-in computation feels off
  for what's normally a static config value.
- **Signals (`oauthlib.signals.scope_changed`) stay sync.** Blinker has
  `send_async` in 1.7+ but we don't depend on blinker at all (it's an
  optional `signals` extra). Receivers must be sync. Revisit if users
  ask.
- **`__init__` is never `async def`.** The `_to_async.py` seed scan
  intentionally excludes dunder names — early in development a stray
  `async def __init__` propagated through every class via the name-based
  classifier, which is wrong: dunders are inherently per-class and
  shouldn't propagate.

## Followup work

The library is fully async-capable. The test suite is not yet fully
ported.

### 1. Port the remaining ~76 test files to `tests/_async/`

Pattern is mechanical:
- `unittest.TestCase` → `unittest.IsolatedAsyncioTestCase`
- `def setUp(self):` stays sync; replace `def test_X(self):` with
  `async def test_X(self):`
- `MagicMock(wraps=RequestValidator())` → `AsyncMock(spec=RequestValidator)`
- `self.endpoint.create_X(...)` → `await self.endpoint.create_X(...)`
- Import from `oauthlib.{oauth1,oauth2,openid}.aio` instead of the sync
  module

See [`tests/_async/oauth2/test_introspect_endpoint.py`](../../tests/_async/oauth2/test_introspect_endpoint.py)
for the template.

This was deferred from the initial PR because it's a large mechanical
diff that's easier to review in isolation. The sync tests already cover
the generated sync tree, so the library is shippable as-is; the async
test port is purely for coverage parity against the async surface.

### 2. Codegen the test suite

Once the tests at `tests/_async/...` exist as hand-written async source,
extend `gen_sync.py` to generate the sync tests from them in-place
(adding `AsyncMock` → `MagicMock` to the replacement table). This drops
the maintenance burden from "two test trees" to one. The current sync
tests would then become generated; CI's staleness check would catch any
drift.

### 3. Type hints on the async `RequestValidator` base

The async classes don't have full type annotations yet (neither do the
sync ones). Worth a follow-up that adds them via `typing.Protocol` or
abstract method signatures with proper `Awaitable[...]` returns.

### 4. Real-world integration test

A small end-to-end test that runs the async server against `aiohttp` (or
similar) would catch event-loop integration issues that mocks don't.
Currently the async tests use `AsyncMock` for the validator, which is
fine for verifying `await` placement but doesn't exercise real
concurrency.

### 5. Documentation

A user-facing async docs section under
[`docs/oauth2/server/`](../oauth2/server/) walking through `AsyncRequestValidator`
implementation against an async DB driver (e.g. `asyncpg`), constructing
an async server, and registering async pre/post token validators. The
sync server docs are a good model — mirror their structure for the async
flow.

### 6. Type-check the async source

The `lint_python.yml` workflow runs `mypy` with
`--ignore-missing-imports ... || true`, so type errors are effectively
silent. The async source is a natural place to tighten this — the
codegen step keeps the sync version in sync, so a single `mypy` config
covering both trees would catch the most common drift.
