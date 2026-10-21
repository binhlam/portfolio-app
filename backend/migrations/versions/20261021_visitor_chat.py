"""Private visitor conversations and owner traffic exclusions."""

import sqlalchemy as sa
from alembic import op

revision = "20261021_visitor_chat"
down_revision = "20261020_cache_invalidation"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("analytics_excluded_ips", sa.Column("ip_address", sa.String(50), primary_key=True))
    op.create_table("visitor_chat_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("ip_address", sa.String(50), nullable=False),
        sa.Column("country", sa.String(100), nullable=False),
        sa.Column("project_id", sa.String(100), nullable=True),
    )
    op.create_index("ix_visitor_chat_events_created_at", "visitor_chat_events", ["created_at"])


def downgrade():
    op.drop_table("visitor_chat_events")
    op.drop_table("analytics_excluded_ips")
