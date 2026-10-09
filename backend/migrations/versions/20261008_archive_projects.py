"""Add a reversible archive flag to projects."""
from alembic import op
import sqlalchemy as sa

revision = "20261008_archive"
down_revision = "52352fc13623"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("projects", sa.Column("archive", sa.Boolean(), nullable=False, server_default=sa.false()))

def downgrade():
    op.drop_column("projects", "archive")
