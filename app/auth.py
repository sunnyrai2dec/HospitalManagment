import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any

from fastapi import HTTPException, Request, status

from app.database import get_db

# Secret key for HMAC signing session cookies
SECRET_KEY = os.getenv(
    "HOSPITAL_SECRET_KEY", "med-sec-2026-prod-hospital-portal-secret-key-948120"
)
SESSION_COOKIE_NAME = "hospital_session"
SESSION_DURATION_SECONDS = 86400  # 24 hours


def create_session_token(data: dict[str, Any]) -> str:
    """Create a tamper-proof HMAC-SHA256 signed session token."""
    payload = {**data, "exp": int(time.time()) + SESSION_DURATION_SECONDS}
    raw_json = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw_json).decode("utf-8").rstrip("=")
    signature = hmac.new(
        SECRET_KEY.encode("utf-8"), b64_payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return f"{b64_payload}.{signature}"


def decode_session_token(token: str) -> dict[str, Any] | None:
    """Verify signature and expiration of session token."""
    if not token or "." not in token:
        return None
    try:
        b64_payload, signature = token.split(".", 1)
        expected_sig = hmac.new(
            SECRET_KEY.encode("utf-8"), b64_payload.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(signature, expected_sig):
            return None

        # Add padding back if necessary
        padded = b64_payload + "=" * (-len(b64_payload) % 4)
        raw_json = base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8")
        payload = json.loads(raw_json)

        if payload.get("exp", 0) < time.time():
            return None  # Expired

        return payload
    except (ValueError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        return None


def get_current_user_from_request(request: Request) -> dict[str, Any] | None:
    """Extracts authenticated user from cookies or Authorization header."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header[7:]

    if not token:
        return None

    payload = decode_session_token(token)
    if not payload:
        return None

    # Verify user still exists in DB
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT u.id, u.username, u.role, u.staff_id, u.patient_id, u.is_active,
               s.display_title, s.staff_code, s.department, s.is_icu_specialist,
               p.patient_code, p.assigned_room_id, p.assigned_bed_id
        FROM users u
        LEFT JOIN staff s ON u.staff_id = s.id
        LEFT JOIN patients p ON u.patient_id = p.id
        WHERE u.id = ? AND u.is_active = 1
    """,
        (payload.get("user_id"),),
    )
    user_row = cursor.fetchone()
    conn.close()

    if not user_row:
        return None

    return dict(user_row)


def require_auth(request: Request) -> dict[str, Any]:
    """Dependency for views that require an active session."""
    user = get_current_user_from_request(request)
    if not user:
        if request.url.path.startswith("/api/"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
            )
        raise HTTPException(
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Location": f"/login?redirect={request.url.path}"},
        )
    return user


def require_roles(allowed_roles: list[str]):
    """Role-Based Access Control (RBAC) dependency factory."""

    def role_checker(request: Request) -> dict[str, Any]:
        user = require_auth(request)
        if user["role"] not in allowed_roles:
            if request.url.path.startswith("/api/"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied for current role",
                )
            # Redirect to user's permitted dashboard
            redirect_map = {
                "admin": "/admin",
                "doctor": "/doctor",
                "nurse": "/doctor",  # Nurses collaborate on clinical doctor/nurse portal
                "patient": "/patient",
            }
            target = redirect_map.get(user["role"], "/login")
            raise HTTPException(
                status_code=status.HTTP_307_TEMPORARY_REDIRECT,
                headers={"Location": f"{target}?error=UnauthorizedAccess"},
            )
        return user

    return role_checker


def log_audit_trail(
    action: str,
    resource: str,
    details: str,
    request: Request,
    user: dict[str, Any] | None = None,
):
    """Log security and administrative audit events."""
    conn = get_db()
    cursor = conn.cursor()
    ip = request.client.host if request.client else "127.0.0.1"
    u_id = user["id"] if user else None
    u_name = user["username"] if user else "anonymous"
    cursor.execute(
        """
        INSERT INTO audit_logs (user_id, username, action, resource, details, ip_address)
        VALUES (?, ?, ?, ?, ?, ?)
    """,
        (u_id, u_name, action, resource, details, ip),
    )
    conn.commit()
    conn.close()
