"""
oauthlib.openid.aio
~~~~~~~~~~~~~~~~~~~

Async variants of the OpenID Connect server/endpoint classes. Class names
match their sync counterparts in :mod:`oauthlib.openid`; the difference is
that endpoint methods are ``async def`` and ``RequestValidator`` callbacks
are awaited.
"""
from oauthlib._async.openid.connect.core.endpoints.pre_configured import Server
from oauthlib._async.openid.connect.core.endpoints.userinfo import UserInfoEndpoint
from oauthlib._async.openid.connect.core.request_validator import RequestValidator

__all__ = [
    "RequestValidator",
    "Server",
    "UserInfoEndpoint",
]
