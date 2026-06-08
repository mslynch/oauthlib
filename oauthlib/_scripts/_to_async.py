"""One-shot conversion helper: marks methods async and adds `await` to
known async callsites.

Usage:
    python -m oauthlib._scripts._to_async <path/to/sync_file.py> [...]

This is NOT part of the build pipeline; it's a developer tool used once to
seed the `oauthlib/_async/` source tree from the existing sync code. After
seeding, the async tree is the source of truth; edit it directly and run
`gen_sync` to regenerate the sync side.

Heuristics
----------
A method becomes `async def` if any of these is true:
  * It calls `self.request_validator.<name>(...)` (validator I/O).
  * It calls another method on `self` that is itself async.
  * It is decorated with `@catch_errors_and_unavailability` (the decorator's
    async wrapper awaits the wrapped callable).
  * It calls another endpoint/grant_type via attribute on `self`, e.g.
    `self.validate_token_request(...)`, where the called method is in the
    same module and turns out to be async.

After marking, every call site whose target is now async gets `await `
prefixed. Custom-validator chains (`for v in self.custom_validators.X`)
and `token_generator(request)` / `refresh_token_generator(request)` use
`await _maybe_await(...)` so user callables may be sync or async.

This is best-effort. Run, then inspect the diff and fix anything subtle
by hand.
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path


# Decorators on methods that imply the method must be async (because the
# decorator's async wrapper awaits the wrapped function).
ASYNC_REQUIRING_DECORATORS = {"catch_errors_and_unavailability"}

# Attribute chains that, when called, are user-supplied callables — we wrap
# them with `_maybe_await` so user code may be sync OR async on the async side.
CUSTOM_CALLABLE_ATTRS = {
    "custom_validators.pre_auth",
    "custom_validators.post_auth",
    "custom_validators.pre_token",
    "custom_validators.post_token",
}


def _is_self_validator_call(node: ast.Call) -> bool:
    """`self.request_validator.<name>(...)`."""
    func = node.func
    if not isinstance(func, ast.Attribute):
        return False
    inner = func.value
    if not isinstance(inner, ast.Attribute):
        return False
    if inner.attr != "request_validator":
        return False
    if not isinstance(inner.value, ast.Name) or inner.value.id != "self":
        return False
    return True


def _self_method_name(node: ast.Call) -> str | None:
    """If `self.<name>(...)`, return `<name>`; else None."""
    func = node.func
    if (
        isinstance(func, ast.Attribute)
        and isinstance(func.value, ast.Name)
        and func.value.id == "self"
    ):
        return func.attr
    return None


def _has_async_decorator(fn: ast.FunctionDef) -> bool:
    for dec in fn.decorator_list:
        name = None
        if isinstance(dec, ast.Name):
            name = dec.id
        elif isinstance(dec, ast.Attribute):
            name = dec.attr
        elif isinstance(dec, ast.Call):
            target = dec.func
            if isinstance(target, ast.Name):
                name = target.id
            elif isinstance(target, ast.Attribute):
                name = target.attr
        if name in ASYNC_REQUIRING_DECORATORS:
            return True
    return False


def _scan_known_async(roots: list[Path]) -> set[str]:
    """Collect all `async def` method names defined in any .py under `roots`.
    Used so cross-file inherited-async-method calls are detected (e.g.
    `_raise_on_invalid_client` lives in `base.py` but is called from
    `introspect.py`).

    Dunder names are excluded — they're shared across classes (e.g. every
    class has `__init__`) and propagating "async" by name would incorrectly
    mark unrelated dunders async.
    """
    names: set[str] = set()
    for root in roots:
        if not root.exists():
            continue
        for path in root.rglob("*.py"):
            try:
                tree = ast.parse(path.read_text(), filename=str(path))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.AsyncFunctionDef):
                    if node.name.startswith("__") and node.name.endswith("__"):
                        continue
                    names.add(node.name)
    return names


def _classify_methods(tree: ast.Module, *, seed_async: set[str] | None = None) -> set[str]:
    """Iterate to fixed-point: a method is async if (a) it has an async-requiring
    decorator, (b) it makes a validator call, (c) it calls `self.<other>`
    where `<other>` is already known async (in this file or pre-seeded from
    sibling _async modules).
    """
    methods: dict[str, ast.FunctionDef] = {}
    method_class: dict[str, str] = {}

    for cls in ast.walk(tree):
        if isinstance(cls, ast.ClassDef):
            for body_node in cls.body:
                if isinstance(body_node, ast.FunctionDef):
                    methods[body_node.name] = body_node
                    method_class[body_node.name] = cls.name

    async_methods: set[str] = set(seed_async or ())

    # Initial pass: decorator-driven, direct validator calls, and calls to
    # pre-seeded known-async methods (inherited from parent classes).
    for name, fn in methods.items():
        if _has_async_decorator(fn):
            async_methods.add(name)
            continue
        for node in ast.walk(fn):
            if isinstance(node, ast.Call):
                if _is_self_validator_call(node):
                    async_methods.add(name)
                    break
                target = _self_method_name(node)
                if target and target in async_methods:
                    async_methods.add(name)
                    break

    # Fixed-point: propagate async through self.<method> calls.
    changed = True
    while changed:
        changed = False
        for name, fn in methods.items():
            if name in async_methods:
                continue
            for node in ast.walk(fn):
                if isinstance(node, ast.Call):
                    target = _self_method_name(node)
                    if target and target in async_methods:
                        async_methods.add(name)
                        changed = True
                        break

    return async_methods


def _line_starts(src: str) -> list[int]:
    """Char offsets where each 1-indexed line starts."""
    offs = [0]
    for ch in src:
        offs.append(offs[-1] + 1)
    # We want a position for line N starting at offs[?]. Easier: walk and record.
    starts = [0]
    for i, ch in enumerate(src):
        if ch == "\n":
            starts.append(i + 1)
    return starts


def _slice(src: str, lineno: int, col: int, end_lineno: int, end_col: int,
           line_offsets: list[int]) -> tuple[int, int]:
    start = line_offsets[lineno - 1] + col
    end = line_offsets[end_lineno - 1] + end_col
    return start, end


def _custom_callable_attr_path(call: ast.Call) -> str | None:
    """If we're calling a function we got out of e.g. self.custom_validators.pre_token,
    return that attribute path string. The loop pattern is:

        for validator in self.custom_validators.pre_token:
            validator(request)

    So we don't see the chain at the call site — we see `validator(request)`.
    We can't detect this from a single Call node; we handle it via the For
    loop's iter expression elsewhere.
    """
    return None


def _collect_replacements(src: str, tree: ast.Module, async_methods: set[str]) -> list[tuple[int, int, str]]:
    """Return a list of (start_offset, end_offset, replacement_text) edits."""
    line_offsets: list[int] = [0]
    for i, ch in enumerate(src):
        if ch == "\n":
            line_offsets.append(i + 1)

    edits: list[tuple[int, int, str]] = []

    # 1) Mark `def NAME(` -> `async def NAME(` for each async method.
    for cls in ast.walk(tree):
        if isinstance(cls, ast.ClassDef):
            for body_node in cls.body:
                if isinstance(body_node, ast.FunctionDef) and body_node.name in async_methods:
                    # `def` token is at body_node.lineno, body_node.col_offset.
                    # body_node.col_offset points at `d` in `def`.
                    start = line_offsets[body_node.lineno - 1] + body_node.col_offset
                    edits.append((start, start, "async "))

    # Build set of For loops iterating over custom-validator chains so we can
    # rewrite `validator(request)` -> `await _maybe_await(validator(request))`.
    maybe_await_targets: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.For):
            it = node.iter
            chain = _attr_chain(it)
            if chain in CUSTOM_CALLABLE_ATTRS or (chain and chain.startswith("custom_validators.")):
                if isinstance(node.target, ast.Name):
                    maybe_await_targets.add(node.target.id)

    # 2) `await ` before each `self.request_validator.X(...)`.
    # 3) `await ` before each `self.<async_method>(...)`.
    # 4) `await _maybe_await(` around each `validator(...)` inside a custom-validator loop.
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        prepend_await = False
        wrap_maybe_await = False

        if _is_self_validator_call(node):
            prepend_await = True
        else:
            name = _self_method_name(node)
            if name and name in async_methods:
                prepend_await = True
            elif (
                isinstance(func, ast.Name)
                and func.id in maybe_await_targets
            ):
                wrap_maybe_await = True

        if not (prepend_await or wrap_maybe_await):
            continue

        # Find the call's start offset.
        call_line = node.lineno
        call_col = node.col_offset
        call_start = line_offsets[call_line - 1] + call_col
        call_end_line = node.end_lineno
        call_end_col = node.end_col_offset
        call_end = line_offsets[call_end_line - 1] + call_end_col

        if wrap_maybe_await:
            edits.append((call_start, call_start, "await _maybe_await("))
            edits.append((call_end, call_end, ")"))
        else:
            edits.append((call_start, call_start, "await "))

    return edits


def _attr_chain(node: ast.AST) -> str | None:
    """If `node` is an attribute chain rooted at `self`, return the chain
    minus the `self.` prefix, e.g. `self.custom_validators.pre_token` -> `"custom_validators.pre_token"`.
    """
    parts: list[str] = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name) and cur.id == "self":
        return ".".join(reversed(parts))
    return None


def _apply_edits(src: str, edits: list[tuple[int, int, str]]) -> str:
    """Apply non-overlapping edits in reverse order."""
    # Sort by start offset descending; for same offset prefer longer replacements first.
    edits = sorted(edits, key=lambda e: (-e[0], -(e[1] - e[0])))
    out = src
    for start, end, text in edits:
        out = out[:start] + text + out[end:]
    return out


_MAYBE_AWAIT_IMPORT = "from oauthlib._async._compat import _maybe_await\n"


def _ensure_maybe_await_import(src: str) -> str:
    """If `_maybe_await(` appears in `src` but the import is missing,
    insert it after the last top-level `from ... import ...` line.
    """
    if "_maybe_await(" not in src:
        return src
    if "from oauthlib._async._compat import _maybe_await" in src:
        return src
    lines = src.splitlines(keepends=True)
    insert_at = 0
    for i, line in enumerate(lines):
        stripped = line.lstrip()
        if stripped.startswith("from ") or stripped.startswith("import "):
            insert_at = i + 1
    return "".join(lines[:insert_at] + [_MAYBE_AWAIT_IMPORT] + lines[insert_at:])


def convert(src_path: Path, *, seed_async: set[str] | None = None) -> str:
    src = src_path.read_text()
    tree = ast.parse(src, filename=str(src_path))
    async_methods = _classify_methods(tree, seed_async=seed_async)
    edits = _collect_replacements(src, tree, async_methods)
    out = _apply_edits(src, edits)
    return _ensure_maybe_await_import(out)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--in-place", action="store_true",
                        help="overwrite each file with the converted output")
    parser.add_argument("--seed-from", type=Path, action="append", default=[],
                        help="scan this directory for `async def` method names "
                             "and treat them as already-async (use for cross-file "
                             "inheritance; repeat as needed)")
    args = parser.parse_args(argv)

    seed = _scan_known_async(args.seed_from) if args.seed_from else set()

    for path in args.files:
        converted = convert(path, seed_async=seed)
        if args.in_place:
            path.write_text(converted)
            print(f"converted: {path}")
        else:
            sys.stdout.write(converted)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
