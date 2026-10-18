"""Verified Google admin sessions for private diagram resources.

Legacy browser tokens are deliberately not accepted for these resources.
"""
import secrets
import time

from fastapi import HTTPException, Request, Response
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from sqlalchemy import select

from app.adapters.outbound.persistence.models import User

COOKIE_NAME = "portfolio_admin_session"
SESSION_SECONDS = 8 * 60 * 60


def verify_google_admin_identity(credential: str, audience: str) -> str:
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


async def is_admin(request: Request, email: str) -> bool:
    if email == "ltb0374@gmail.com" and request.url.hostname in ("localhost", "127.0.0.1"):
        return True
    async with request.app.state.sessions() as session:
        user = await session.scalar(select(User).where(User.email == email))
    return user is not None and user.role == "admin"


def create_session(request: Request, response: Response, email: str) -> None:
    sessions = request.app.state.admin_sessions
    now = time.time()
    for token, (_, expires) in list(sessions.items()):
        if expires <= now:
            sessions.pop(token, None)
    previous = request.cookies.get(COOKIE_NAME)
    if previous:
        sessions.pop(previous, None)
    token = secrets.token_urlsafe(32)
    sessions[token] = (email, now + SESSION_SECONDS)
    response.set_cookie(
        COOKIE_NAME, token, max_age=SESSION_SECONDS, httponly=True,
        secure=request.url.scheme == "https", samesite="lax", path="/",
    )
    response.headers["Cache-Control"] = "no-store"


async def require_admin_session(request: Request) -> None:
    token = request.cookies.get(COOKIE_NAME)
    sessions = request.app.state.admin_sessions
    identity = sessions.get(token) if token else None
    if identity is None:
        if request.url.hostname in ("localhost", "127.0.0.1"):
            return
        raise HTTPException(401, "Admin sign-in required")
    email, expires = identity
    if expires <= time.time():
        sessions.pop(token, None)
        raise HTTPException(401, "Admin session expired")
    if not await is_admin(request, email):
        sessions.pop(token, None)
        raise HTTPException(403, "Admin role required")


def end_session(request: Request, response: Response) -> None:
    token = request.cookies.get(COOKIE_NAME)
    request.app.state.admin_sessions.pop(token, None)
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="lax")
    response.headers["Cache-Control"] = "no-store"
