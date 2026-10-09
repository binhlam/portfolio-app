import re

with open("backend/app/adapters/inbound/http/analytics_routes.py", "r") as f:
    content = f.read()

# I will rewrite the get_stats function.

new_get_stats = """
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

        return {
            "total_views": total_views,
            "unique_visitors": unique_visitors,
            "countries": countries,
            "daily_views": daily_views
        }
"""

content = re.sub(
    r'async def get_stats\(request: Request, path: str = None, token: str = None\):.*?return \{\s*"total_views": total_views,\s*"unique_visitors": unique_visitors,\s*"countries": countries\s*\}',
    new_get_stats.strip(),
    content,
    flags=re.DOTALL
)

with open("backend/app/adapters/inbound/http/analytics_routes.py", "w") as f:
    f.write(content)

