from alembic import context
from sqlalchemy import create_engine, pool

from app.adapters.outbound.persistence.models import Base
from app.config import Settings

settings = Settings()
url = settings.migration_database_url.get_secret_value()
if not url:
    raise RuntimeError("MIGRATION_DATABASE_URL must be set to the schema owner's connection URL.")

if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()

