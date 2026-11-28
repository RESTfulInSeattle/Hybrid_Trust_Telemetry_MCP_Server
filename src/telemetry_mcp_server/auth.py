"""Authentication, Bearer token verification, and role-based trust mapping.

Implements Phase 9 HTTP Bearer token authentication for remote SSE and
Streamable-HTTP MCP transports, mapping verified client identities to
Hybrid-Trust DLP enforcement roles (STRICT_LOCAL, REDACTED_CLOUD, AUDIT_ONLY).
"""

from __future__ import annotations

import hmac
import json
import os
from dataclasses import dataclass
from typing import Any

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from pydantic import AnyHttpUrl

from telemetry_mcp_server.config import settings

VALID_SECURITY_MODES: frozenset[str] = frozenset(
    {"STRICT_LOCAL", "REDACTED_CLOUD", "AUDIT_ONLY"}
)


@dataclass(frozen=True)
class ClientRolePolicy:
    """Authorization scopes and DLP trust mode associated with a client role."""

    role: str
    security_mode: str
    scopes: tuple[str, ...]
    description: str


ROLE_POLICIES: dict[str, ClientRolePolicy] = {
    "local_trusted": ClientRolePolicy(
        role="local_trusted",
        security_mode="STRICT_LOCAL",
        scopes=(
            "telemetry:read",
            "telemetry:health",
            "telemetry:delegate",
            "telemetry:security",
        ),
        description="Trusted on-premise local model or SRE workstation (unredacted, audited).",
    ),
    "cloud_agent": ClientRolePolicy(
        role="cloud_agent",
        security_mode="REDACTED_CLOUD",
        scopes=(
            "telemetry:read",
            "telemetry:health",
            "telemetry:delegate",
            "telemetry:security",
        ),
        description="Remote or frontier cloud agent harness (zero-leak DLP enforced).",
    ),
    "auditor": ClientRolePolicy(
        role="auditor",
        security_mode="AUDIT_ONLY",
        scopes=(
            "telemetry:read",
            "telemetry:health",
            "telemetry:security",
        ),
        description="Security compliance auditor (shadow DLP metrics without delegation).",
    ),
}


@dataclass(frozen=True)
class TokenRecord:
    """Configured static Bearer token entry bound to a client ID and role."""

    token: str
    client_id: str
    role: str


def get_role_policy(role: str) -> ClientRolePolicy:
    """Resolve a role name to its ClientRolePolicy, failing closed on unknown roles."""
    normalized = role.strip().lower()
    if normalized not in ROLE_POLICIES:
        valid = ", ".join(sorted(ROLE_POLICIES))
        raise ValueError(f"Unknown client role '{role}'. Expected one of: {valid}.")
    return ROLE_POLICIES[normalized]


def parse_token_registry(
    tokens_raw: str | None = None,
    single_token: str | None = None,
    single_role: str | None = None,
) -> dict[str, TokenRecord]:
    """Parse configured Bearer tokens from JSON or compact key-value strings.

    Supported formats for ``tokens_raw``:
    - JSON object: ``{"tok123": {"client_id": "ide-1", "role": "cloud_agent"}}``
      or ``{"tok123": "cloud_agent"}``
    - Comma-separated entries: ``"tok123:cloud_agent:ide-1,tok456:local_trusted"``

    Args:
        tokens_raw: Raw multi-token configuration string (e.g. from ``MCP_AUTH_TOKENS``).
        single_token: Optional single fallback Bearer token (e.g. from ``MCP_BEARER_TOKEN``).
        single_role: Role assigned to ``single_token`` (defaults to ``cloud_agent``).

    Returns:
        Dictionary mapping raw token strings to validated TokenRecord entries.
    """
    registry: dict[str, TokenRecord] = {}

    if tokens_raw and tokens_raw.strip():
        raw = tokens_raw.strip()
        if raw.startswith("{"):
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError(
                    "MCP_AUTH_TOKENS JSON must be an object mapping tokens."
                )
            for token_val, meta in parsed.items():
                token_str = str(token_val).strip()
                if not token_str:
                    raise ValueError("Token key in MCP_AUTH_TOKENS cannot be empty.")
                if isinstance(meta, str):
                    policy = get_role_policy(meta)
                    registry[token_str] = TokenRecord(
                        token=token_str,
                        client_id=f"{policy.role}-client",
                        role=policy.role,
                    )
                elif isinstance(meta, dict):
                    role_name = str(meta.get("role", "cloud_agent"))
                    policy = get_role_policy(role_name)
                    client_id = str(
                        meta.get("client_id") or f"{policy.role}-client"
                    ).strip()
                    registry[token_str] = TokenRecord(
                        token=token_str,
                        client_id=client_id,
                        role=policy.role,
                    )
                else:
                    raise TypeError(
                        "Each MCP_AUTH_TOKENS entry must be a role string or metadata object."
                    )
        else:
            for item in raw.split(","):
                entry = item.strip()
                if not entry:
                    continue
                parts = [p.strip() for p in entry.split(":")]
                if len(parts) < 2 or len(parts) > 3:
                    raise ValueError(
                        "Compact MCP_AUTH_TOKENS entries must use 'token:role' or 'token:role:client_id'."
                    )
                token_str = parts[0]
                if not token_str:
                    raise ValueError("Token value in MCP_AUTH_TOKENS cannot be empty.")
                policy = get_role_policy(parts[1])
                client_id = (
                    parts[2]
                    if len(parts) == 3 and parts[2]
                    else f"{policy.role}-client"
                )
                registry[token_str] = TokenRecord(
                    token=token_str,
                    client_id=client_id,
                    role=policy.role,
                )

    if single_token and single_token.strip():
        tok = single_token.strip()
        policy = get_role_policy(single_role or "cloud_agent")
        registry.setdefault(
            tok,
            TokenRecord(
                token=tok,
                client_id=f"{policy.role}-client",
                role=policy.role,
            ),
        )

    return registry


class StaticBearerTokenVerifier(TokenVerifier):
    """Constant-time Bearer token verifier mapping tokens to client roles."""

    def __init__(self, records: dict[str, TokenRecord]) -> None:
        self._records = list(records.values())

    @classmethod
    def from_env(
        cls,
        tokens_raw: str | None = None,
        single_token: str | None = None,
        single_role: str | None = None,
    ) -> StaticBearerTokenVerifier:
        """Build a verifier from explicit overrides or environment variables."""
        env_tokens = (
            tokens_raw if tokens_raw is not None else os.getenv("MCP_AUTH_TOKENS")
        )
        env_single = (
            single_token if single_token is not None else os.getenv("MCP_BEARER_TOKEN")
        )
        env_role = (
            single_role
            if single_role is not None
            else os.getenv("MCP_BEARER_ROLE", "cloud_agent")
        )
        registry = parse_token_registry(
            tokens_raw=env_tokens,
            single_token=env_single,
            single_role=env_role,
        )
        return cls(registry)

    @property
    def token_count(self) -> int:
        """Return the number of configured Bearer tokens."""
        return len(self._records)

    async def verify_token(self, token: str) -> AccessToken | None:
        """Validate an incoming Bearer token and return mapped AccessToken metadata."""
        if not token or not self._records:
            return None

        matched: TokenRecord | None = None
        for record in self._records:
            if hmac.compare_digest(token.encode("utf-8"), record.token.encode("utf-8")):
                matched = record

        if matched is None:
            return None

        policy = get_role_policy(matched.role)
        return AccessToken(
            token=matched.token,
            client_id=matched.client_id,
            scopes=list(policy.scopes),
            subject=matched.client_id,
            claims={
                "role": policy.role,
                "security_mode": policy.security_mode,
                "description": policy.description,
            },
        )


def create_auth_settings(
    required_scopes: list[str] | None = None,
    issuer_url: str = "https://telemetry-mcp.local",
) -> AuthSettings:
    """Create MCP AuthSettings configured for Bearer token verification."""
    return AuthSettings(
        issuer_url=AnyHttpUrl(issuer_url),
        resource_server_url=None,
        required_scopes=required_scopes or ["telemetry:read"],
    )


def get_authenticated_client_context() -> dict[str, Any] | None:
    """Return active authenticated SSE/HTTP caller identity from request contextvar."""
    access_token = get_access_token()
    if access_token is None:
        return None

    claims = access_token.claims or {}
    return {
        "client_id": access_token.client_id,
        "subject": access_token.subject,
        "role": claims.get("role", "cloud_agent"),
        "enforced_security_mode": claims.get("security_mode", "REDACTED_CLOUD"),
        "scopes": list(access_token.scopes),
    }


def get_effective_security_mode() -> str:
    """Determine the effective Hybrid-Trust DLP security mode for the current call.

    Precedence:
    1. Authenticated caller role from MCP request context (token-mapped policy).
    2. Runtime ``SECURITY_MODE`` environment variable (when dynamically overridden).
    3. Configured ``settings.security_mode`` default.

    Unknown modes fail closed to ``REDACTED_CLOUD``.
    """
    access_token = get_access_token()
    if access_token is not None:
        claims = access_token.claims or {}
        token_mode = str(claims.get("security_mode", "")).upper()
        if token_mode in VALID_SECURITY_MODES:
            return token_mode
        role = claims.get("role")
        if isinstance(role, str) and role.strip().lower() in ROLE_POLICIES:
            return ROLE_POLICIES[role.strip().lower()].security_mode
        return "REDACTED_CLOUD"

    env_mode = os.getenv("SECURITY_MODE")
    candidate = (env_mode if env_mode is not None else settings.security_mode).upper()
    if candidate in VALID_SECURITY_MODES:
        return candidate
    return "REDACTED_CLOUD"
