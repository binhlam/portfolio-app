"""Explicit post-migration grants for an existing limited runtime role.

Requires DATABASE_URL set to the schema owner. Does not create/change users,
passwords or role membership. Use --role to name the existing runtime role.
"""

import argparse
import os

from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

TABLE_PRIVILEGES = {
    "projects": "SELECT, INSERT, UPDATE",
    "about_profile": "SELECT, INSERT, UPDATE",
    "page_views": "SELECT, INSERT",
    "users": "SELECT",
    "admin_sessions": "SELECT, INSERT, DELETE",
    "admin_conversations": "SELECT, INSERT, UPDATE",
    "admin_proposals": "SELECT, INSERT, UPDATE",
    "admin_dashboards": "SELECT, INSERT, UPDATE, DELETE",
    "admin_effects": "SELECT, INSERT, UPDATE",
}


def grant_runtime_access(connection, role):
    quote = connection.dialect.identifier_preparer.quote_identifier
    connection.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {quote(role)}")
    for table, privileges in TABLE_PRIVILEGES.items():
        connection.exec_driver_sql(
            f"GRANT {privileges} ON TABLE public.{quote(table)} TO {quote(role)}"
        )
    connection.exec_driver_sql(f"GRANT USAGE ON SEQUENCE public.page_views_id_seq TO {quote(role)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", required=True)
    args = parser.parse_args()
    url = os.environ.get("DATABASE_URL")
    if not url:
        parser.error("Set DATABASE_URL explicitly to the migration/owner connection")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.begin() as connection:
            grant_runtime_access(connection, args.role)
    finally:
        engine.dispose()
    print("Granted required table access; no credentials or role memberships changed.")


if __name__ == "__main__":
    main()
