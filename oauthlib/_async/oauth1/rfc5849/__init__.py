# unasync: skip
"""Stub: async source's relative imports go through here to the sync rfc5849
package's top-level (Client class, signature constants, etc., are sync-only)."""
from oauthlib.oauth1.rfc5849 import *  # noqa: F401, F403
from oauthlib.oauth1.rfc5849 import (  # noqa: F401
    CONTENT_TYPE_FORM_URLENCODED,
    SIGNATURE_HMAC_SHA1,
    SIGNATURE_HMAC_SHA256,
    SIGNATURE_HMAC_SHA512,
    SIGNATURE_PLAINTEXT,
    SIGNATURE_RSA_SHA1,
    SIGNATURE_RSA_SHA256,
    SIGNATURE_RSA_SHA512,
    SIGNATURE_TYPE_AUTH_HEADER,
    SIGNATURE_TYPE_BODY,
    SIGNATURE_TYPE_QUERY,
    errors,
    signature,
    utils,
)
