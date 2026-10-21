"""Validate least-required runtime privileges on a disposable database only."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import DBAPIError

from scripts.grant_runtime_access import TABLE_PRIVILEGES, grant_runtime_access

URL = os.getenv("PORTFOLIO_TEST_DATABASE_URL", "")


@pytest.mark.postgres
@pytest.mark.skipif(not URL, reason="Set a disposable PORTFOLIO_TEST_DATABASE_URL")
def test_runtime_grants_support_review_without_role_or_schema_writes():
    assert URL.split("?")[0].endswith("_test")
    role = "portfolio_grant_test_" + uuid4().hex[:12]
    engine = create_engine(URL)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.exec_driver_sql(
                    f'CREATE ROLE "{role}" NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT'
                )
                # Mirror provision_local's schema baseline. Grants do not revoke
                # privileges already inherited from PUBLIC on older PostgreSQL.
                connection.exec_driver_sql("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
                grant_runtime_access(connection, role)
                connection.exec_driver_sql(f'SET LOCAL ROLE "{role}"')
                for table in TABLE_PRIVILEGES:
                    connection.exec_driver_sql(f'SELECT * FROM public."{table}" LIMIT 1')
                connection.exec_driver_sql(
                    "INSERT INTO admin_sessions (token_hash,email,expires_at) VALUES ('grant-test','grant@example.test',1)"
                )
                connection.exec_driver_sql(
                    "DELETE FROM admin_sessions WHERE token_hash='grant-test'"
                )
                connection.exec_driver_sql(
                    "INSERT INTO page_views (path,ip_address) VALUES ('/grant-test','127.0.0.1') RETURNING id"
                )
                connection.exec_driver_sql("INSERT INTO analytics_excluded_ips (ip_address) VALUES ('192.0.2.99')")
                connection.exec_driver_sql("INSERT INTO visitor_chat_events (id, question, answer, source, status, ip_address, country) VALUES ('grant-fixture', 'Question', 'Answer', 'typed', 'answered', '192.0.2.98', 'Unknown')")
                connection.exec_driver_sql("DELETE FROM visitor_chat_events WHERE id='grant-fixture'")
                # The runtime role may enqueue through the content trigger and drain,
                # without owning the outbox sequence or trigger function.
                connection.exec_driver_sql("UPDATE projects SET revision=revision WHERE false")
                connection.exec_driver_sql("SELECT id FROM cache_invalidations FOR UPDATE")
                connection.exec_driver_sql("DELETE FROM cache_invalidations")
                for forbidden in [
                    "UPDATE users SET role='admin' WHERE false",
                    "DELETE FROM projects WHERE false",
                    "CREATE TABLE public.forbidden_grant_test (id integer)",
                ]:
                    with pytest.raises(DBAPIError):
                        with connection.begin_nested():
                            connection.exec_driver_sql(forbidden)
            finally:
                transaction.rollback()  # Includes test role, grants and inserted rows.
    finally:
        engine.dispose()
