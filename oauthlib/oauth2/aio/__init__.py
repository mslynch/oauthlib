"""
oauthlib.oauth2.aio
~~~~~~~~~~~~~~~~~~~

Async variants of the OAuth 2.0 server/endpoint/grant classes. Class names
match their sync counterparts in :mod:`oauthlib.oauth2`; the difference is
that endpoint methods are ``async def`` and ``RequestValidator`` callbacks
are awaited.

Subclass :class:`RequestValidator` from this module to implement async DB
lookups, async client authentication, etc. See :mod:`oauthlib.oauth2` for
the sync equivalents.
"""
from oauthlib._async.oauth2.rfc6749.endpoints.authorization import AuthorizationEndpoint
from oauthlib._async.oauth2.rfc6749.endpoints.introspect import IntrospectEndpoint
from oauthlib._async.oauth2.rfc6749.endpoints.metadata import MetadataEndpoint
from oauthlib._async.oauth2.rfc6749.endpoints.pre_configured import (
    BackendApplicationServer,
    LegacyApplicationServer,
    MobileApplicationServer,
    Server,
    WebApplicationServer,
)
from oauthlib._async.oauth2.rfc6749.endpoints.resource import ResourceEndpoint
from oauthlib._async.oauth2.rfc6749.endpoints.revocation import RevocationEndpoint
from oauthlib._async.oauth2.rfc6749.endpoints.token import TokenEndpoint
from oauthlib._async.oauth2.rfc6749.grant_types.authorization_code import AuthorizationCodeGrant
from oauthlib._async.oauth2.rfc6749.grant_types.client_credentials import ClientCredentialsGrant
from oauthlib._async.oauth2.rfc6749.grant_types.implicit import ImplicitGrant
from oauthlib._async.oauth2.rfc6749.grant_types.refresh_token import RefreshTokenGrant
from oauthlib._async.oauth2.rfc6749.grant_types.resource_owner_password_credentials import (
    ResourceOwnerPasswordCredentialsGrant,
)
from oauthlib._async.oauth2.rfc6749.request_validator import RequestValidator
from oauthlib._async.oauth2.rfc6749.tokens import BearerToken
from oauthlib._async.oauth2.rfc8628.endpoints.device_authorization import DeviceAuthorizationEndpoint
from oauthlib._async.oauth2.rfc8628.endpoints.pre_configured import DeviceApplicationServer
from oauthlib._async.oauth2.rfc8628.grant_types.device_code import DeviceCodeGrant

__all__ = [
    "AuthorizationCodeGrant",
    "AuthorizationEndpoint",
    "BackendApplicationServer",
    "BearerToken",
    "ClientCredentialsGrant",
    "DeviceApplicationServer",
    "DeviceAuthorizationEndpoint",
    "DeviceCodeGrant",
    "ImplicitGrant",
    "IntrospectEndpoint",
    "LegacyApplicationServer",
    "MetadataEndpoint",
    "MobileApplicationServer",
    "RefreshTokenGrant",
    "RequestValidator",
    "ResourceEndpoint",
    "ResourceOwnerPasswordCredentialsGrant",
    "RevocationEndpoint",
    "Server",
    "TokenEndpoint",
    "WebApplicationServer",
]
