from fastapi import APIRouter, Request, Response, Depends, HTTPException, UploadFile, File
import httpx
import os
import json
from google import genai
from google.genai import types
from pydantic import BaseModel
from sqlalchemy import select, func, distinct
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession
from app.adapters.outbound.persistence.models import PageView

router = APIRouter(prefix="/api/analytics")

class TrackRequest(BaseModel):
    path: str

async def get_country_from_ip(ip: str) -> str:
    if ip in ("127.0.0.1", "::1", "localhost") or ip.startswith("192.168.") or ip.startswith("10."):
        return "Local"
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"http://ip-api.com/json/{ip}", timeout=2.0)
            data = resp.json()
            return data.get("country", "Unknown")
    except Exception:
        return "Unknown"

@router.post("/track")
async def track_view(request: Request, body: TrackRequest):
    ip = request.client.host if request.client else "unknown"
    
    # Check headers for real IP (Cloudflare, Ngrok, etc)
    forwarded_for = request.headers.get("x-forwarded-for")
    real_ip = request.headers.get("x-real-ip")
    cf_ip = request.headers.get("cf-connecting-ip")
    
    if cf_ip:
        ip = cf_ip
    elif forwarded_for:
        # x-forwarded-for can be a list of IPs; behind 2 Nginx hops (Public Edge -> Private Frontend),
        # the first public IP in X-Forwarded-For is the original visitor IP
        ips = [i.strip() for i in forwarded_for.split(",")]
        public_ips = [i for i in ips if not i.startswith("127.") and not i.startswith("192.168.") and not i.startswith("10.")]
        if public_ips:
            ip = public_ips[0]
        elif real_ip:
            ip = real_ip
        else:
            ip = ips[0]
    elif real_ip:
        ip = real_ip

    # If it's still local and we want to simulate a public IP for testing:
    # We can fetch the machine's public IP
    if ip in ("127.0.0.1", "::1", "localhost") or ip.startswith("192.168.") or ip.startswith("10."):
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get("https://api64.ipify.org?format=json", timeout=2.0)
                ip = resp.json().get("ip", ip)
        except Exception:
            pass

    country = await get_country_from_ip(ip)

    sessions: async_sessionmaker[AsyncSession] = request.app.state.sessions
    async with sessions() as session:
        view = PageView(path=body.path, ip_address=ip, country=country)
        session.add(view)
        await session.commit()
    return {"status": "ok"}

@router.get("/stats")
async def get_stats(request: Request, path: str = None, token: str = None):
    auth = request.headers.get("Authorization")
    if auth != "Bearer ltp0374-admin-token" and token != "ltp0374-admin-token":
        if auth and "ltp0374-admin-token" in auth:
            pass # allow
        else:
            raise HTTPException(status_code=401, detail="Unauthorized")

    sessions: async_sessionmaker[AsyncSession] = request.app.state.sessions
    async with sessions() as session:
        from sqlalchemy import cast, Date
        
        path_filter = (PageView.path == path) if path else True
        
        # total stats
        total_views = await session.scalar(select(func.count(PageView.id)).where(path_filter))
        unique_visitors = await session.scalar(select(func.count(distinct(PageView.ip_address))).where(path_filter))
        
        # distinct visitors by country
        countries_result = await session.execute(
            select(PageView.country, func.count(distinct(PageView.ip_address)))
            .where(path_filter)
            .group_by(PageView.country)
        )
        countries = [{"country": row[0] or "Unknown", "views": row[1]} for row in countries_result.all()]
        
        # daily unique visitors (linear dashboard)
        daily_result = await session.execute(
            select(
                cast(PageView.created_at, Date).label("day"),
                func.count(distinct(PageView.ip_address))
            )
            .where(path_filter)
            .group_by(cast(PageView.created_at, Date))
            .order_by(cast(PageView.created_at, Date))
        )
        daily_views = [{"date": str(row[0]), "views": row[1]} for row in daily_result.all()]

        # per-post stats: only /projects/* paths, sorted by total views desc
        post_result = await session.execute(
            select(
                PageView.path,
                func.count(PageView.id).label("total_views"),
                func.count(distinct(PageView.ip_address)).label("unique_visitors")
            )
            .where(PageView.path.like("/projects/%"))
            .group_by(PageView.path)
            .order_by(func.count(PageView.id).desc())
        )
        post_stats = [
            {
                "path": row[0],
                "label": row[0].replace("/projects/", ""),
                "total_views": row[1],
                "unique_visitors": row[2]
            }
            for row in post_result.all()
        ]

        return {
            "total_views": total_views,
            "unique_visitors": unique_visitors,
            "countries": countries,
            "daily_views": daily_views,
            "post_stats": post_stats
        }

@router.post("/login")
async def login(request: Request, response: Response, body: dict):
    from starlette.concurrency import run_in_threadpool
    from app.adapters.inbound.http.admin_session import (
        verify_google_admin_identity, is_admin, create_session,
    )
    # Allow localhost dev sign-in without Google OAuth
    if (body.get("credential") == "dev-local-admin" or body.get("dev_bypass") is True) and request.url.hostname in ("localhost", "127.0.0.1", "testserver"):
        email = "ltb0374@gmail.com"
        create_session(request, response, email)
        return {"token": "ltp0374-admin-token"}

    email = await run_in_threadpool(
        verify_google_admin_identity, body.get("credential", ""),
        request.app.state.google_client_id,
    )
    if not await is_admin(request, email):
        raise HTTPException(403, "Admin role required")
    create_session(request, response, email)
    # Existing admin screens retain their current API contract. Private diagrams
    # require the verified, opaque HttpOnly session cookie, never this legacy token.
    return {"token": "ltp0374-admin-token"}


@router.post("/logout")
async def logout(request: Request, response: Response):
    from app.adapters.inbound.http.admin_session import end_session
    end_session(request, response)
    return {"status": "ok"}


@router.get("/public_stats")
async def get_public_stats(request: Request):
    """Public endpoint: returns total views and per-path view counts (no auth needed)."""
    sessions: async_sessionmaker[AsyncSession] = request.app.state.sessions
    async with sessions() as session:
        total_views = await session.scalar(select(func.count(PageView.id))) or 0
        path_views_result = await session.execute(
            select(PageView.path, func.count(PageView.id)).group_by(PageView.path)
        )
        path_views = {row[0]: row[1] for row in path_views_result.all()}
        return {
            "total": total_views,
            "paths": path_views
        }

@router.get("/profile")
async def get_profile(request: Request):
    from sqlalchemy import select
    from app.adapters.outbound.persistence.models import AboutProfile
    sessions = request.app.state.sessions
    async with sessions() as session:
        profile = await session.scalar(select(AboutProfile).where(AboutProfile.id == "main"))
        if not profile:
            return {}
        return {
            "name": profile.name,
            "title": profile.title,
            "body": profile.body,
            "resume_url": profile.resume_url,
            "email": profile.email,
            "phone": profile.phone,
            "linkedin": profile.linkedin,
            "github": profile.github,
            "experience": profile.experience,
            "education": profile.education,
            "tech_stack": profile.tech_stack,
            "photo_base64": profile.photo_base64,
        }

@router.put("/profile")
async def update_profile(request: Request, body: dict):
    auth = request.headers.get("Authorization")
    if not auth or "ltp0374-admin-token" not in auth:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    from sqlalchemy import update
    from app.adapters.outbound.persistence.models import AboutProfile
    sessions = request.app.state.sessions
    async with sessions() as session:
        await session.execute(
            update(AboutProfile)
            .where(AboutProfile.id == "main")
            .values(
                name=body.get("name"),
                title=body.get("title"),
                body=body.get("body", []),
                resume_url=body.get("resume_url"),
                email=body.get("email"),
                phone=body.get("phone"),
                linkedin=body.get("linkedin"),
                github=body.get("github"),
                experience=body.get("experience", []),
                education=body.get("education", []),
                tech_stack=body.get("tech_stack", []),
                photo_base64=body.get("photo_base64")
            )
        )
        await session.commit()
    return {"status": "ok"}


@router.post("/parse-cv")
async def parse_cv(request: Request, file: UploadFile = File(...)):
    auth = request.headers.get("Authorization")
    if not auth or "ltp0374-admin-token" not in auth:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    contents = await file.read()
    
    from app.config import Settings
    settings = Settings()
    api_key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else None
    model = settings.gemini_models.split(",")[0] if settings.gemini_models else "gemini-2.5-flash"
    if not api_key:
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY not configured")
        
    client = genai.Client(api_key=api_key)
    
    prompt = """
    Extract the following information from the uploaded CV PDF:
    - experience: A list of objects, each with 'period' (e.g. '08/2024 - PRESENT'), 'role', 'company', 'location' (city and country if available, otherwise omit). DO NOT extract descriptions or bullet points.
    - education: A list of objects, each with 'period', 'degree', 'institution', 'details', and 'achievement' (optional — only if CV mentions an award, distinction, or scholarship, otherwise omit).
    - tech_stack: A list of objects, each with 'category' (e.g. 'Programming', 'Databases') and 'items' (a list of strings).
    - name: Full name
    - title: Professional title
    - email: Email address
    - phone: Phone number
    - linkedin: LinkedIn URL
    - github: GitHub URL
    
    Respond STRICTLY in JSON format matching this exact structure.
    """
    
    try:
        response = await client.aio.models.generate_content(
            model=model,
            contents=[
                types.Part.from_bytes(data=contents, mime_type=file.content_type),
                prompt
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
            )
        )
        
        return json.loads(response.text)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
