"""Private review proposals, shared sessions and configurable admin dashboards."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "20261018_admin_workspace"
down_revision = "2a2b7cbba98b"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "projects", sa.Column("revision", sa.Integer(), nullable=False, server_default="1")
    )
    op.add_column(
        "about_profile", sa.Column("revision", sa.Integer(), nullable=False, server_default="1")
    )
    op.create_table(
        "admin_sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("email", sa.String(250), nullable=False),
        sa.Column("expires_at", sa.Integer(), nullable=False),
    )
    op.create_index("ix_admin_sessions_expires_at", "admin_sessions", ["expires_at"])
    op.create_table(
        "admin_conversations",
        sa.Column("id", sa.String(100), primary_key=True),
        sa.Column("owner", sa.String(250), nullable=False),
        sa.Column("messages", JSONB(), nullable=False),
        sa.Column("active_proposal_id", sa.String(100)),
    )
    op.create_table(
        "admin_proposals",
        sa.Column("id", sa.String(100), primary_key=True),
        sa.Column("owner", sa.String(250), nullable=False),
        sa.Column("conversation_id", sa.String(100), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("operations", JSONB(), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.Integer(), nullable=False),
        sa.Column("lease_id", sa.String(100), nullable=False),
        sa.Column("lease_until", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("result", JSONB(), nullable=False),
    )
    op.create_index("ix_admin_proposals_owner", "admin_proposals", ["owner"])
    op.create_index("ix_admin_proposals_conversation_id", "admin_proposals", ["conversation_id"])
    dashboards = op.create_table(
        "admin_dashboards",
        sa.Column("id", sa.String(100), primary_key=True),
        sa.Column("title", sa.String(150), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("widgets", JSONB(), nullable=False),
        sa.Column("path_filter", sa.String(250), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
    )
    op.bulk_insert(
        dashboards,
        [
            {
                "id": "access",
                "title": "Access Dashboard",
                "description": "Portfolio visitor analytics",
                "path_filter": "",
                "revision": 1,
                "widgets": [
                    {
                        "id": "views",
                        "title": "Total Page Views",
                        "metric": "total_views",
                        "chart": "stat",
                        "width": "half",
                    },
                    {
                        "id": "visitors",
                        "title": "Unique Visitors (IPs)",
                        "metric": "unique_visitors",
                        "chart": "stat",
                        "width": "half",
                    },
                    {
                        "id": "trend",
                        "title": "Daily Unique Visitors",
                        "metric": "daily_views",
                        "chart": "line",
                        "width": "full",
                    },
                    {
                        "id": "posts",
                        "title": "Most Viewed Posts",
                        "metric": "post_stats",
                        "chart": "bar",
                        "width": "full",
                    },
                    {
                        "id": "countries",
                        "title": "Visitors by Country",
                        "metric": "countries",
                        "chart": "bar",
                        "width": "full",
                    },
                ],
            }
        ],
    )
    op.create_table(
        "admin_effects",
        sa.Column("id", sa.String(100), primary_key=True),
        sa.Column("proposal_id", sa.String(100), nullable=False),
        sa.Column("resource", sa.String(30), nullable=False),
        sa.Column("payload", JSONB(), nullable=False),
        sa.Column("started_at", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("result", JSONB(), nullable=False),
    )
    op.create_index("ix_admin_effects_proposal_id", "admin_effects", ["proposal_id"])


def downgrade():
    for table in [
        "admin_effects",
        "admin_dashboards",
        "admin_proposals",
        "admin_conversations",
        "admin_sessions",
    ]:
        op.drop_table(table)
    op.drop_column("about_profile", "revision")
    op.drop_column("projects", "revision")
