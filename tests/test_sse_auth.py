"""Tests for Phase 9: SSE transport, Bearer token auth, role mapping, and containerization."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from mcp.server.auth.middleware.auth_context import AuthContextMiddleware
from mcp.server.auth.middleware.bearer_auth import (
    AuthenticatedUser,
    BearerAuthBackend,
)
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.authentication import AuthenticationMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from telemetry_mcp_server.auth import (
    ROLE_POLICIES,
    StaticBearerTokenVerifier,
    get_authenticated_client_context,
    get_effective_security_mode,
    parse_token_registry,
)
from telemetry_mcp_server.dlp import sanitize_payload
from telemetry_mcp_server.server import (
    create_mcp_server,
    create_sse_app,
    populate_sample_logs,
)
from telemetry_mcp_server.tools.logs import read_recent_errors
from telemetry_mcp_server.tools.security_posture import get_security_posture

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_parse_token_registry_json_and_compact() -> None:
    """Verify JSON and compact token registry formats map to validated role policies."""
    json_raw = json.dumps(
        {
            "tok-cloud-1": {"client_id": "cursor-cloud", "role": "cloud_agent"},
            "tok-local-1": "local_trusted",
        }
    )
    reg_json = parse_token_registry(tokens_raw=json_raw)
    assert reg_json["tok-cloud-1"].client_id == "cursor-cloud"
    assert reg_json["tok-cloud-1"].role == "cloud_agent"
    assert reg_json["tok-local-1"].role == "local_trusted"

    reg_compact = parse_token_registry(
        tokens_raw="tok-a:auditor:sec-team,tok-b:local_trusted"
    )
    assert reg_compact["tok-a"].role == "auditor"
    assert reg_compact["tok-a"].client_id == "sec-team"
    assert reg_compact["tok-b"].role == "local_trusted"


def test_parse_token_registry_rejects_unknown_role() -> None:
    """Verify unknown client role fails closed with ValueError."""
    with pytest.raises(ValueError, match="Unknown client role"):
        parse_token_registry(tokens_raw="tok-bad:superuser")


@pytest.mark.asyncio
async def test_static_bearer_verifier_validates_and_maps_roles() -> None:
    """Verify constant-time token validation and scope/security_mode mapping."""
    verifier = StaticBearerTokenVerifier(
        parse_token_registry(
            tokens_raw="cloud-secret-123:cloud_agent:ide-cloud,local-secret-456:local_trusted:mac-studio"
        )
    )
    assert verifier.token_count == 2

    cloud_tok = await verifier.verify_token("cloud-secret-123")
    assert cloud_tok is not None
    assert cloud_tok.client_id == "ide-cloud"
    assert cloud_tok.claims is not None
    assert cloud_tok.claims["role"] == "cloud_agent"
    assert cloud_tok.claims["security_mode"] == "REDACTED_CLOUD"
    assert "telemetry:read" in cloud_tok.scopes

    local_tok = await verifier.verify_token("local-secret-456")
    assert local_tok is not None
    assert local_tok.claims is not None
    assert local_tok.claims["security_mode"] == "STRICT_LOCAL"

    assert await verifier.verify_token("wrong-token") is None
    assert await verifier.verify_token("") is None


def test_create_mcp_server_fail_closed_without_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify require_auth=True fails fast if no tokens are configured."""
    monkeypatch.delenv("MCP_AUTH_TOKENS", raising=False)
    monkeypatch.delenv("MCP_BEARER_TOKEN", raising=False)
    with pytest.raises(ValueError, match="Fail-closed"):
        create_mcp_server(require_auth=True)


def test_sse_app_unauthenticated_rejected_and_healthz_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify SSE /messages/ and /sse reject missing/bad Bearer tokens while /healthz responds 200."""
    monkeypatch.setenv("MCP_AUTH_TOKENS", "valid-sse-token:cloud_agent:remote-ide")
    app = create_sse_app(host="0.0.0.0", require_auth=True)

    with TestClient(app) as client:
        # Container readiness probe remains accessible
        health = client.get("/healthz")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health.json()["auth_required"] is True

        # Unauthenticated SSE & message endpoints must return 401 + WWW-Authenticate
        unauth_sse = client.get("/sse")
        assert unauth_sse.status_code == 401
        assert "Bearer" in unauth_sse.headers.get("www-authenticate", "")

        unauth_msg = client.post("/messages/", json={"jsonrpc": "2.0", "id": 1})
        assert unauth_msg.status_code == 401

        # Invalid token must return 401
        bad_msg = client.post(
            "/messages/",
            headers={"Authorization": "Bearer invalid-token"},
            json={"jsonrpc": "2.0", "id": 1},
        )
        assert bad_msg.status_code == 401

        # Valid token passes auth middleware (Reaches SseServerTransport -> 400 missing session_id)
        authed_msg = client.post(
            "/messages/",
            headers={"Authorization": "Bearer valid-sse-token"},
            json={"jsonrpc": "2.0", "id": 1},
        )
        assert authed_msg.status_code == 400


def test_bearer_role_context_drives_dlp_and_posture(
    monkeypatch: pytest.MonkeyPatch,
    mock_log_dir: Path,
) -> None:
    """Verify authenticated Bearer token role dynamically enforces DLP mode in request context."""
    # Even if host env defaults to STRICT_LOCAL, a cloud_agent token must enforce REDACTED_CLOUD
    monkeypatch.setenv("SECURITY_MODE", "STRICT_LOCAL")

    # Add sensitive log data in mock_log_dir
    sensitive_log = mock_log_dir / "payment.log"
    sensitive_log.write_text(
        "[2026-10-25 19:00:00] [ERROR] Card 4111-1111-1111-1111 failed via 10.0.4.12\n",
        encoding="utf-8",
    )

    verifier = StaticBearerTokenVerifier(
        parse_token_registry(
            tokens_raw="tok-cloud:cloud_agent:cloud-ide,tok-local:local_trusted:mac-local,tok-audit:auditor:sec-audit"
        )
    )

    async def inspect_context(request: Request) -> JSONResponse:
        user = request.scope.get("user")
        if not isinstance(user, AuthenticatedUser):
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        logs = read_recent_errors(
            service_name="payment", lines=5, base_dir=mock_log_dir
        )
        posture = json.loads(get_security_posture())
        return JSONResponse(
            {
                "mode": get_effective_security_mode(),
                "client": get_authenticated_client_context(),
                "logs": logs,
                "posture_mode": posture["hybrid_trust_posture"]["active_security_mode"],
                "sample_scrub": sanitize_payload("ssn=000-12-3456"),
            }
        )

    probe_app = Starlette(
        routes=[Route("/probe", inspect_context, methods=["GET"])],
        middleware=[
            Middleware(AuthenticationMiddleware, backend=BearerAuthBackend(verifier)),
            Middleware(AuthContextMiddleware),
        ],
    )

    with TestClient(probe_app) as client:
        # 1. Cloud agent -> REDACTED_CLOUD enforced
        res_cloud = client.get("/probe", headers={"Authorization": "Bearer tok-cloud"})
        assert res_cloud.status_code == 200
        data_cloud: dict[str, Any] = res_cloud.json()
        assert data_cloud["mode"] == "REDACTED_CLOUD"
        assert data_cloud["posture_mode"] == "REDACTED_CLOUD"
        assert data_cloud["client"]["role"] == "cloud_agent"
        assert "[CARD_REDACTED_*1111]" in data_cloud["logs"]
        assert "4111-1111-1111-1111" not in data_cloud["logs"]
        assert "[INTERNAL_IP_REDACTED]" in data_cloud["logs"]
        assert "[SSN_REDACTED]" in data_cloud["sample_scrub"]

        # 2. Local trusted -> STRICT_LOCAL permitted
        res_local = client.get("/probe", headers={"Authorization": "Bearer tok-local"})
        assert res_local.status_code == 200
        data_local = res_local.json()
        assert data_local["mode"] == "STRICT_LOCAL"
        assert data_local["client"]["role"] == "local_trusted"
        assert "4111-1111-1111-1111" in data_local["logs"]
        assert "10.0.4.12" in data_local["logs"]

        # 3. Auditor -> AUDIT_ONLY mode
        res_audit = client.get("/probe", headers={"Authorization": "Bearer tok-audit"})
        assert res_audit.status_code == 200
        data_audit = res_audit.json()
        assert data_audit["mode"] == "AUDIT_ONLY"
        assert set(ROLE_POLICIES["auditor"].scopes) == {
            "telemetry:read",
            "telemetry:health",
            "telemetry:security",
        }


def test_populate_sample_logs_tolerates_read_only_volume(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify server startup log seeding never crashes on read-only /logs mounts."""
    ro_dir = tmp_path / "ro_logs"
    ro_dir.mkdir()
    os.chmod(ro_dir, 0o555)
    try:
        # Must not raise PermissionError
        populate_sample_logs(ro_dir)
        assert list(ro_dir.iterdir()) == []
    finally:
        os.chmod(ro_dir, 0o755)

    # Also honors explicit TELEMETRY_READ_ONLY_LOGS=true
    rw_dir = tmp_path / "rw_logs"
    monkeypatch.setenv("TELEMETRY_READ_ONLY_LOGS", "true")
    populate_sample_logs(rw_dir)
    assert not rw_dir.exists()


def test_dockerfile_meets_phase9_requirements() -> None:
    """Verify Dockerfile implements multi-stage uv build, non-root user, and SSE defaults."""
    dockerfile = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "ghcr.io/astral-sh/uv" in dockerfile
    assert "AS builder" in dockerfile
    assert "useradd" in dockerfile
    assert "USER telemetry" in dockerfile
    assert 'TELEMETRY_LOG_DIR="/logs"' in dockerfile
    assert 'TELEMETRY_READ_ONLY_LOGS="true"' in dockerfile
    assert "--transport" in dockerfile and "sse" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "/healthz" in dockerfile
