"""Persist independent ordering within each project category."""
from alembic import op
import sqlalchemy as sa
revision = "20261009_order"
down_revision = "20261008_archive"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("projects", sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"))
    # Preserve the previous alphabetical order, including archived and draft posts.
    op.execute("""WITH ranked AS (
        SELECT id, row_number() OVER (PARTITION BY project_type ORDER BY id) - 1 AS position
        FROM projects
    ) UPDATE projects SET display_order = ranked.position FROM ranked WHERE projects.id = ranked.id""")

def downgrade():
    op.drop_column("projects", "display_order")
