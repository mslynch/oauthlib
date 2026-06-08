"""End-to-end smoke test for the async oauth2 surface.

These tests validate that the converted async tree under `oauthlib/_async/oauth2/`
works against an `AsyncMock` validator — no awaits missed, no validator calls
left sync. Full-coverage parity tests live alongside the codegenned sync
tests under `tests/_async/...` once the test tree migration lands.
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock

import pytest

from oauthlib._async.oauth2.rfc6749.endpoints.introspect import IntrospectEndpoint
from oauthlib._async.oauth2.rfc6749.endpoints.revocation import RevocationEndpoint
from oauthlib._async.oauth2.rfc6749.request_validator import RequestValidator


@pytest.fixture
def validator() -> AsyncMock:
    v = AsyncMock(spec=RequestValidator)
    v.client_authentication_required.return_value = True
    v.authenticate_client.return_value = True
    return v


@pytest.mark.asyncio
async def test_introspect_returns_validator_claims(validator: AsyncMock) -> None:
    validator.introspect_token.return_value = {"sub": "alice", "scope": "read"}
    endpoint = IntrospectEndpoint(validator)
    headers, body, status = await endpoint.create_introspect_response(
        "https://server.example/introspect",
        "POST",
        "token=abc",
        {"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert status == 200
    assert json.loads(body) == {"active": True, "sub": "alice", "scope": "read"}
    validator.introspect_token.assert_awaited_once()


@pytest.mark.asyncio
async def test_introspect_inactive_token(validator: AsyncMock) -> None:
    validator.introspect_token.return_value = None
    endpoint = IntrospectEndpoint(validator)
    _, body, status = await endpoint.create_introspect_response(
        "https://server.example/introspect",
        "POST",
        "token=abc",
        {"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert status == 200
    assert json.loads(body) == {"active": False}


@pytest.mark.asyncio
async def test_revocation_calls_validator(validator: AsyncMock) -> None:
    endpoint = RevocationEndpoint(validator)
    _, _, status = await endpoint.create_revocation_response(
        "https://server.example/revoke",
        "POST",
        "token=abc",
        {"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert status == 200
    validator.revoke_token.assert_awaited_once()


@pytest.mark.asyncio
async def test_validator_client_auth_awaited(validator: AsyncMock) -> None:
    """Confirms the validator callbacks really are awaited (not called as sync)."""
    validator.authenticate_client.return_value = False
    endpoint = IntrospectEndpoint(validator)
    _, body, status = await endpoint.create_introspect_response(
        "https://server.example/introspect",
        "POST",
        "token=abc",
        {"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert status == 401
    validator.authenticate_client.assert_awaited_once()
