import re

with open('backend/app/adapters/inbound/http/analytics_routes.py', 'r') as f:
    content = f.read()

# Add logic to ignore local IPs
track_logic = """
@router.post("/track")
async def track_view(request: Request, body: TrackRequest):
    ip = request.client.host if request.client else "unknown"
    if "x-forwarded-for" in request.headers:
        ip = request.headers["x-forwarded-for"].split(",")[0].strip()
        
    if ip in ("127.0.0.1", "::1", "localhost") or ip.startswith("192.168.") or ip.startswith("10."):
        return {"status": "ignored"}
        
    country = await get_country_from_ip(ip)
    
    sessions: async_sessionmaker[AsyncSession] = request.app.state.sessions
    async with sessions() as session:
        view = PageView(path=body.path, ip_address=ip, country=country)
        session.add(view)
        await session.commit()
    return {"status": "ok"}
"""
content = re.sub(r'@router\.post\("/track"\).*?return \{"status": "ok"\}', track_logic.strip(), content, flags=re.DOTALL)

# Add public stats endpoint
public_stats = """
@router.get("/public_stats")
async def get_public_stats(request: Request):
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
"""
content = content + "\n" + public_stats

with open('backend/app/adapters/inbound/http/analytics_routes.py', 'w') as f:
    f.write(content)
