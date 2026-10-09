"""add_users_table_and_profile_phone"""
from alembic import op
import sqlalchemy as sa

revision = '2a2b7cbba98b'
down_revision = '20261009_order'
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()

    if "users" not in tables:
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("username", sa.String(length=100), nullable=False),
            sa.Column("email", sa.String(length=250), nullable=False),
            sa.Column("role", sa.String(length=50), server_default="user", nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("email"),
        )

    if "about_profile" in tables:
        columns = [c["name"] for c in inspector.get_columns("about_profile")]
        if "phone" not in columns:
            op.add_column("about_profile", sa.Column("phone", sa.String(length=100), nullable=True))

def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()
    if "about_profile" in tables:
        columns = [c["name"] for c in inspector.get_columns("about_profile")]
        if "phone" in columns:
            op.drop_column("about_profile", "phone")
    if "users" in tables:
        op.drop_table("users")
