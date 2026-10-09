"""Explicit, idempotent seed of the one curated public project."""
import json

from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import insert

from app.adapters.outbound.persistence.models import ProjectRecord
from app.config import BACKEND_ROOT, Settings


def main():
    settings = Settings()
    engine = create_engine(settings.migration_database_url.get_secret_value())
    projects = json.loads((BACKEND_ROOT / "data/projects.json").read_text())
    with engine.begin() as connection:
        for project in projects:
            statement = insert(ProjectRecord).values(**project)
            connection.execute(statement.on_conflict_do_update(
                index_elements=[ProjectRecord.id],
                set_={key: statement.excluded[key] for key in project if key != "id"},
            ))
    engine.dispose()
    print(f"Seeded {len(projects)} curated project record(s).")


if __name__ == "__main__":
    main()

