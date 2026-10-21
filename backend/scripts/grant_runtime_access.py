"""Explicit post-migration grants for an existing limited runtime role.

Reads the root .env; configure MIGRATION_DB_USER/PASSWORD for a separate schema owner. Does not create/change users,
passwords or role membership. Use --role to name the existing runtime role.
"""

import argparse

from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from app.config import Settings

TABLE_PRIVILEGES = {
    "analytics_excluded_ips": "SELECT, INSERT",
    "visitor_chat_events": "SELECT, INSERT, DELETE",
    "cache_invalidations": "SELECT, UPDATE, DELETE",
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
    url = Settings().migration_database_url.get_secret_value()
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.begin() as connection:
            grant_runtime_access(connection, args.role)
    finally:
        engine.dispose()
    print("Granted required table access; no credentials or role memberships changed.")


if __name__ == "__main__":
    main()
