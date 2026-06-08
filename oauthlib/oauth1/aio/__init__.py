"""
oauthlib.oauth1.aio
~~~~~~~~~~~~~~~~~~~

Async variants of the OAuth 1.0 server/endpoint classes. Class names match
their sync counterparts in :mod:`oauthlib.oauth1`; the difference is that
endpoint methods are ``async def`` and ``RequestValidator`` callbacks are
awaited.
"""
from oauthlib._async.oauth1.rfc5849.endpoints.access_token import AccessTokenEndpoint
from oauthlib._async.oauth1.rfc5849.endpoints.authorization import AuthorizationEndpoint
from oauthlib._async.oauth1.rfc5849.endpoints.pre_configured import WebApplicationServer
from oauthlib._async.oauth1.rfc5849.endpoints.request_token import RequestTokenEndpoint
from oauthlib._async.oauth1.rfc5849.endpoints.resource import ResourceEndpoint
from oauthlib._async.oauth1.rfc5849.endpoints.signature_only import SignatureOnlyEndpoint
from oauthlib._async.oauth1.rfc5849.request_validator import RequestValidator

__all__ = [
    "AccessTokenEndpoint",
    "AuthorizationEndpoint",
    "RequestTokenEndpoint",
    "RequestValidator",
    "ResourceEndpoint",
    "SignatureOnlyEndpoint",
    "WebApplicationServer",
]
