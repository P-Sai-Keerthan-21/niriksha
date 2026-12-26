"""psycopg talks to PostgreSQL through the signed libpq.dll of the bundled server.

The psycopg-binary package brings its own unsigned library, which Windows Smart App
Control can block. psycopg finds the library over PATH, where another program may have
put one, so the folder of the server goes first. It runs before psycopg is loaded.
"""

from __future__ import annotations

import os

from app.db.paths import _program_root


def use_bundled_libpq() -> None:
    folder = _program_root() / "pgsql" / "bin"
    if not (folder / "libpq.dll").is_file():
        return  # the start is refused later, with its reason: PostgresPaths.validate_executables
    os.environ["PSYCOPG_IMPL"] = "python"
    others = [part for part in os.environ.get("PATH", "").split(os.pathsep) if part != str(folder)]
    os.environ["PATH"] = os.pathsep.join([str(folder), *others])
