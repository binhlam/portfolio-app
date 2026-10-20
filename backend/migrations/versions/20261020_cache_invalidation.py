"""Durable post-commit public-cache invalidation, including external SQL writers."""

import sqlalchemy as sa
from alembic import op

revision = "20261020_cache_invalidation"
down_revision = "20261018_admin_workspace"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("cache_invalidations", sa.Column("id", sa.BigInteger(), primary_key=True))
    op.execute("""
    CREATE FUNCTION public.enqueue_cache_invalidation() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
    BEGIN
      INSERT INTO public.cache_invalidations DEFAULT VALUES;
      RETURN NULL;
    END;
    $$
    """)
    for table in ("projects", "about_profile"):
        op.execute(f"""CREATE TRIGGER content_cache_changed
          AFTER INSERT OR UPDATE OR DELETE ON public.{table}
          FOR EACH STATEMENT EXECUTE FUNCTION public.enqueue_cache_invalidation()""")


def downgrade():
    for table in ("projects", "about_profile"):
        op.execute(f"DROP TRIGGER content_cache_changed ON public.{table}")
    op.execute("DROP FUNCTION public.enqueue_cache_invalidation()")
    op.drop_table("cache_invalidations")
