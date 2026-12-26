"""How any part of the backend connects to the local cluster, for any role."""

from __future__ import annotations

from typing import Any

from app.db.credentials import SecretValue
from app.db.paths import PG_HOST, PG_PORT

APP_ROLE = "tnpg_app"
APP_DATABASE = "tn_investigation"
APP_SCHEMA = "app"

# The newest file in backend/migrations. The API refuses any other version.
SCHEMA_VERSION = 11


def connection_parameters(user: str, database: str, password: SecretValue) -> dict[str, Any]:
    return {
        "host": PG_HOST,
        # Set explicitly so a PGHOSTADDR variable cannot redirect the login.
        "hostaddr": PG_HOST,
        "port": PG_PORT,
        "dbname": database,
        "user": user,
        "password": password.reveal(),
        # SCRAM never sends the password and also authenticates the server, so
        # another program listening on this port cannot obtain the credential.
        "require_auth": "scram-sha-256",
        "sslmode": "disable",
        "gssencmode": "disable",
        "connect_timeout": 5,
    }
