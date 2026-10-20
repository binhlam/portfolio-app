"""Explicitly enable loopback-only Docker development login in ignored root .env."""

import os
import secrets
from pathlib import Path

path = Path(__file__).resolve().parents[2] / ".env"
lines = path.read_text().splitlines() if path.exists() else []
existing = dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
if existing.get("APP_ENV", "").strip("\"'") != "local":
    raise SystemExit("Set APP_ENV=local in the root .env before enabling development login.")
token = existing.get("LOCAL_ADMIN_PROXY_TOKEN", "").strip("\"'")
if len(token) != 64 or any(c not in "0123456789abcdef" for c in token):
    token = secrets.token_hex(32)
values = {"ALLOW_DEV_ADMIN_LOGIN": "true", "LOCAL_ADMIN_PROXY_TOKEN": token}
lines = [line for line in lines if line.split("=", 1)[0] not in values]
path.write_text("\n".join(lines + [f"{key}={value}" for key, value in values.items()]) + "\n")
os.chmod(path, 0o600)
print("Local Docker sign-in configured in ignored .env. Set APP_ENV=local; production validation rejects development login.")
