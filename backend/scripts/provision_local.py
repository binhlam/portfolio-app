"""Create only this app's local database and roles; never change existing credentials.

Run explicitly with a PostgreSQL admin account available through local authentication.
All generated secrets are written only to the ignored repository-root .env file, mode 0600.
"""

import os
import secrets
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / ".env"


def main():
    if ENV_FILE.exists():
        raise SystemExit(
            "Root .env already exists; keeping it unchanged. See README for manual setup."
        )
    owner_password = secrets.token_urlsafe(32)
    app_password = secrets.token_urlsafe(32)
    with psycopg.connect("host=localhost port=5432 dbname=postgres", autocommit=True) as admin:
        existing_db = admin.execute(
            "SELECT 1 FROM pg_database WHERE datname = 'portfolio'"
        ).fetchone()
        existing_roles = admin.execute(
            "SELECT rolname FROM pg_roles WHERE rolname IN ('portfolio_owner', 'portfolio_app')"
        ).fetchall()
        if existing_db or existing_roles:
            raise SystemExit(
                "Portfolio database or roles already exist; nothing changed. See README."
            )
        # Exclusive creation prevents accidental overwrite; retain credentials for recovery on failure.
        fd = os.open(ENV_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as file:
            template = (ROOT / ".env.example").read_text()
            replacements = {
                "DB_HOST": "localhost", "DB_PORT": "5432",
                "POSTGRES_USER": "portfolio_app", "DB_PASSWORD": app_password,
                "MIGRATION_DB_USER": "portfolio_owner", "MIGRATION_DB_PASSWORD": owner_password,
                "MEDIA_STORAGE_MODE": "repository", "USE_S3_MEDIA": "false",
            }
            for key, value in replacements.items():
                template = "\n".join(
                    f"{key}={value}" if line.startswith(key + "=") else line
                    for line in template.splitlines()
                ) + "\n"
            file.write(template)
        for name, password in (
            ("portfolio_owner", owner_password),
            ("portfolio_app", app_password),
        ):
            admin.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT"
                ).format(sql.Identifier(name), sql.Literal(password))
            )
        admin.execute("CREATE DATABASE portfolio OWNER portfolio_owner")
        admin.execute("REVOKE ALL ON DATABASE portfolio FROM PUBLIC")
        admin.execute("GRANT CONNECT ON DATABASE portfolio TO portfolio_app")
    with psycopg.connect("host=localhost port=5432 dbname=portfolio", autocommit=True) as admin:
        admin.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        admin.execute("ALTER SCHEMA public OWNER TO portfolio_owner")
        admin.execute("GRANT USAGE ON SCHEMA public TO portfolio_app")
        admin.execute(
            "ALTER DEFAULT PRIVILEGES FOR ROLE portfolio_owner IN SCHEMA public "
            "GRANT SELECT ON TABLES TO portfolio_app"
        )
    print("Created portfolio database, schema owner, read-only application role, and root .env.")
    print(
        "Next: run migrations and scripts/grant_runtime_access.py --role portfolio_app using the root .env migration credentials; seed data and configure the AI provider key (GEMINI_API_KEY or ANTHROPIC_API_KEY)."
    )


if __name__ == "__main__":
    main()
