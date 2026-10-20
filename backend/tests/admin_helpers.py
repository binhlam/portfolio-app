import time
from types import SimpleNamespace


class MemorySessions:
    def __init__(self):
        self.entries = {}

    async def put(self, token, email, expires):
        self.entries[token] = (email, expires)

    async def get(self, token):
        return self.entries.get(token)

    async def delete(self, token):
        self.entries.pop(token, None)


def authorize_test_app(app, client=None):
    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def scalar(self, statement):
            return SimpleNamespace(role="admin")

    app.state.sessions = Session
    app.state.admin_session_store = MemorySessions()
    app.state.admin_session_store.entries["fixture-session"] = (
        "admin@example.test",
        time.time() + 3600,
    )
    if client:
        client.cookies.set("portfolio_admin_session", "fixture-session")


def database_settings(url):
    """Describe a disposable database using application connection components."""
    from sqlalchemy.engine import make_url

    parsed = make_url(url)
    assert parsed.database.endswith("_test"), "Only disposable databases are accepted"
    return {
        "app_env": "test", "db_host": parsed.host, "db_port": parsed.port,
        "postgres_user": parsed.username, "db_password": parsed.password,
        "postgres_db": parsed.database,
    }
