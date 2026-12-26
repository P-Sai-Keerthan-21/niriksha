"""Per-launch token that proves a request comes from the app that started the sidecar.

This is process authentication, not user authentication. Officer login (FR-1)
will use its own session credential; the ``Authorization`` header is left free
for it. The token has no relation to the PostgreSQL owner credential.
"""

from __future__ import annotations

import logging
import secrets

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.db.credentials import SecretValue

logger = logging.getLogger("tn.security")

TOKEN_HEADER = "X-Sidecar-Token"

# The one origin allowed to read responses. Electron must serve the UI from this
# custom scheme: a file:// page sends "Origin: null", which any sandboxed page
# can also send, so "null" is never allowed.
# An internal address, never shown. The same as ORIGIN in desktop/src/main/page.ts.
APP_ORIGIN = "app://tn-investigation"


def new_launch_token() -> SecretValue:
    """Return a fresh 256-bit token. Call once per process; never persist it."""
    return SecretValue(secrets.token_urlsafe(32))


class LaunchTokenMiddleware:
    """Rejects every request without the token, before routing or body parsing.

    Working at this level makes new routes protected by default.
    """

    def __init__(self, app: ASGIApp, token: SecretValue) -> None:
        self._app = app
        self._expected = token.reveal().encode("ascii")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan" or self._authorised(scope):
            await self._app(scope, receive, send)
            return
        # No path or header is logged: a misbehaving client might put a token there.
        logger.warning("request rejected: missing or invalid sidecar token")
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        await JSONResponse({"detail": "unauthorised"}, status_code=401)(scope, receive, send)

    def _authorised(self, scope: Scope) -> bool:
        supplied = Headers(scope=scope).getlist(TOKEN_HEADER)
        # Bytes, because compare_digest rejects non-ASCII str.
        return len(supplied) == 1 and secrets.compare_digest(
            supplied[0].encode("latin-1"), self._expected
        )
