"""Sapling MCP (Trov #163, #164): Claude connects to a student's Sapling.

Module map:

* ``urls``: where things live (issuer, resource, endpoints, consent page)
  and the fixed policy: scopes, TTLs, the redirect allowlist.
* ``store``: the only reader and writer of the four service-only mcp_*
  tables (20261212223706_mcp_connect.sql).
* ``tokens``: mint (hashed at rest), verify, rotate; the ``Principal``.
* ``registration``: RFC 7591 dynamic client registration.
* ``consent``: /authorize, the consent page's read and decision.
* ``grants``: the token endpoint (PKCE S256, refresh rotation); creates
  the connection.
* ``metadata``: RFC 9728 / RFC 8414 discovery documents, the 401 challenge.
* ``connections``: Settings' GET / PATCH / DELETE of the connection.
* ``activity``: what Claude added (the provenance columns).
* ``gate``: the /mcp checks before the SDK runs (token, flag, rate limit).
* ``server``: the SDK server and tool registry (``whoami`` only, for now).
* ``events``: the four ``mcp.*`` events.

Routes: routes/mcp.py (/api/mcp/*, session), routes/mcp_oauth.py (public
OAuth + discovery), routes/mcp_server.py (the /mcp endpoint).
"""
from services.mcp import connections, consent, gate, grants, metadata, registration, server, urls
from services.mcp.consent import FLAG
from services.mcp.errors import AuthorizeFatal, Invalid, McpError, NotFound, OAuthError
from services.mcp.server import PRINCIPAL_KEY

__all__ = [
    "FLAG",
    "PRINCIPAL_KEY",
    "AuthorizeFatal",
    "Invalid",
    "McpError",
    "NotFound",
    "OAuthError",
    "connections",
    "consent",
    "gate",
    "grants",
    "metadata",
    "registration",
    "server",
    "urls",
]
