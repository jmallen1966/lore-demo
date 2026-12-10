"""Microsoft Entra ID as the identity provider. A token is a JWT the tenant issued for Lore's app registration:
the signature is checked against the tenant's published keys, then the issuer, audience and validity window. The
person is the token's `oid` claim, stable for life; the roles are the token's `roles` claim, Entra app roles the
client assigns their groups to in the enterprise app. Lore holds no user list and no group ids.

Anything that fails verification is None, with no reason given to the caller. Tokens are never logged."""
from __future__ import annotations

import json
import time
from typing import Callable
from urllib.request import urlopen

import jwt

from app.core.ports.identity import Principal

ALGORITHMS = ["RS256"]
REFETCH_AFTER_S = 60   # how often an unknown key id may trigger a fetch of the tenant's keys


class EntraIdentity:
    def __init__(self, *, tenant: str, client_id: str, keys: Callable[[], dict] | None = None,
                 issuer: str | None = None):
        if not tenant or not client_id:
            raise RuntimeError("LORE_IDENTITY=entra needs LORE_ENTRA_TENANT and LORE_ENTRA_CLIENT_ID")
        self.issuer = issuer or f"https://login.microsoftonline.com/{tenant}/v2.0"
        self.audiences = [client_id, f"api://{client_id}"]
        self._fetch = keys or (lambda: _fetch_json(f"https://login.microsoftonline.com/{tenant}/discovery/v2.0/keys"))
        self._keys: dict[str, object] = {}
        self._fetched_at = 0.0

    def verify(self, token: str) -> Principal | None:
        try:
            kid = jwt.get_unverified_header(token).get("kid")
            key = self._key(kid) if kid else None
            if key is None:
                return None
            claims = jwt.decode(token, key, algorithms=ALGORITHMS, audience=self.audiences, issuer=self.issuer,
                                options={"require": ["exp", "iat", "iss", "aud", "sub"]})
        except (jwt.PyJWTError, ValueError, KeyError, TypeError):
            return None
        user = claims.get("oid") or claims["sub"]
        roles = tuple(r for r in claims.get("roles", ()) if isinstance(r, str))
        return Principal(str(user), roles)

    def _key(self, kid: str):
        if kid not in self._keys and time.monotonic() - self._fetched_at > REFETCH_AFTER_S or not self._keys:
            self._fetched_at = time.monotonic()
            try:
                self._keys = {k["kid"]: jwt.PyJWK(k).key for k in self._fetch().get("keys", []) if "kid" in k}
            except Exception:
                self._keys = {}
        return self._keys.get(kid)


def _fetch_json(url: str) -> dict:
    with urlopen(url, timeout=10) as r:
        return json.loads(r.read())
