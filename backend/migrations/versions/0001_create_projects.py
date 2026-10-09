"""Create curated portfolio project records."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "projects",
        sa.Column("id", sa.String(100), primary_key=True),
        sa.Column("title", sa.String(250), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("year", sa.String(20), nullable=False),
        sa.Column("context", sa.Text(), nullable=False),
        *[sa.Column(name, postgresql.JSONB(), nullable=False) for name in (
            "technologies", "contributions", "sections", "evidence", "limitations",
        )],
    )


def downgrade():
    op.drop_table("projects")

