"""Opaque, revocable admin sessions shared by all workers through PostgreSQL."""

import hashlib
import secrets
import time

from fastapi import HTTPException
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from sqlalchemy import delete, select

from app.adapters.outbound.persistence.models import AdminSessionRecord, User

COOKIE_NAME = "portfolio_admin_session"
SESSION_SECONDS = 8 * 60 * 60


def verify_google_admin_identity(credential, audience):
    if not credential:
        raise HTTPException(401, "Google credential required")
    if not audience:
        raise HTTPException(503, "Google sign-in is not configured")
    try:
        claims = id_token.verify_oauth2_token(credential, GoogleRequest(), audience)
    except Exception as exc:
        raise HTTPException(401, "Invalid Google credential") from exc
    if claims.get("email_verified") is not True or not claims.get("email"):
        raise HTTPException(401, "Verified email required")
    return claims["email"]


class PostgresAdminSessions:
    def __init__(self, sessions):
        self.sessions = sessions

    async def put(self, token, email, expires):
        async with self.sessions() as session, session.begin():
            await session.execute(
                delete(AdminSessionRecord).where(AdminSessionRecord.expires_at <= int(time.time()))
            )
            session.add(
                AdminSessionRecord(
                    token_hash=hashlib.sha256(token.encode()).hexdigest(),
                    email=email,
                    expires_at=expires,
                )
            )

    async def get(self, token):
        async with self.sessions() as session:
            row = await session.get(AdminSessionRecord, hashlib.sha256(token.encode()).hexdigest())
            return (row.email, row.expires_at) if row else None

    async def delete(self, token):
        async with self.sessions() as session, session.begin():
            await session.execute(
                delete(AdminSessionRecord).where(
                    AdminSessionRecord.token_hash == hashlib.sha256(token.encode()).hexdigest()
                )
            )


def local_dev_enabled(request):
    if not (
        getattr(request.app.state, "allow_dev_admin_login", False)
        and request.url.hostname in {"localhost", "127.0.0.1"}
        and request.client is not None
    ):
        return False
    if request.client.host in {"127.0.0.1", "::1"}:
        return True
    # Docker local ingress is loopback-bound and overwrites this header.
    # Host/X-Forwarded-For alone never grants a development session.
    expected = getattr(request.app.state, "local_admin_proxy_token", "")
    supplied = request.headers.get("x-portfolio-local-proxy", "")
    return len(expected) >= 64 and secrets.compare_digest(supplied, expected)


async def is_admin(request, email):
    if local_dev_enabled(request) and email == "ltb0374@gmail.com":
        return True
    async with request.app.state.sessions() as session:
        user = await session.scalar(select(User).where(User.email == email))
    return user is not None and user.role == "admin"


async def create_session(request, response, email):
    previous = request.cookies.get(COOKIE_NAME)
    if previous:
        await request.app.state.admin_session_store.delete(previous)
    token = secrets.token_urlsafe(32)
    await request.app.state.admin_session_store.put(
        token, email, int(time.time()) + SESSION_SECONDS
    )
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=SESSION_SECONDS,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="lax",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"


async def require_admin_session(request) -> str:
    token = request.cookies.get(COOKIE_NAME)
    identity = await request.app.state.admin_session_store.get(token) if token else None
    if not identity:
        raise HTTPException(401, "Admin sign-in required")
    email, expires = identity
    if expires <= time.time():
        await request.app.state.admin_session_store.delete(token)
        raise HTTPException(401, "Admin session expired")
    if not await is_admin(request, email):
        await request.app.state.admin_session_store.delete(token)
        raise HTTPException(403, "Admin role required")
    return email


async def has_admin_session(request) -> bool:
    """Like require_admin_session, but answers False instead of raising."""
    if not request.cookies.get(COOKIE_NAME):
        return False
    try:
        await require_admin_session(request)
    except HTTPException:
        return False
    return True


async def end_session(request, response):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        await request.app.state.admin_session_store.delete(token)
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="lax")
    response.headers["Cache-Control"] = "no-store"
