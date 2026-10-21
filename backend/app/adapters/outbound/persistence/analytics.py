from sqlalchemy import distinct, func, select

from app.adapters.outbound.persistence.models import AnalyticsExcludedIP, PageView


async def read_statistics(sessions, path=None):
    async with sessions() as session:
        from sqlalchemy import Date, cast

        path_filter = (PageView.path == path) if path else True

        # total stats
        total_views = await session.scalar(select(func.count(PageView.id)).where(path_filter))
        unique_visitors = await session.scalar(
            select(func.count(distinct(PageView.ip_address))).where(path_filter)
        )

        # distinct visitors by country
        countries_result = await session.execute(
            select(PageView.country, func.count(distinct(PageView.ip_address)))
            .where(path_filter, func.lower(func.trim(PageView.country)).not_in(["local", "unknown", ""]),
                   PageView.ip_address.not_in(select(AnalyticsExcludedIP.ip_address)))
            .group_by(PageView.country)
        )
        countries = [
            {"country": row[0] or "Unknown", "views": row[1]} for row in countries_result.all()
        ]

        # daily unique visitors (linear dashboard)
        daily_result = await session.execute(
            select(
                cast(PageView.created_at, Date).label("day"),
                func.count(distinct(PageView.ip_address)),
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
                func.count(distinct(PageView.ip_address)).label("unique_visitors"),
            )
            .where(PageView.path.like("/projects/%"), path_filter)
            .group_by(PageView.path)
            .order_by(func.count(PageView.id).desc())
        )
        post_stats = [
            {
                "path": row[0],
                "label": row[0].replace("/projects/", ""),
                "total_views": row[1],
                "unique_visitors": row[2],
            }
            for row in post_result.all()
        ]

        return {
            "total_views": total_views,
            "unique_visitors": unique_visitors,
            "countries": countries,
            "daily_views": daily_views,
            "post_stats": post_stats,
        }
