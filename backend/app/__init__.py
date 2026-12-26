"""NIRIKSHA Backend, the sidecar of the desktop program."""

from app.db.driver import use_bundled_libpq

use_bundled_libpq()  # before any module loads psycopg
