"""The real program behind the window, for scripts/check_full_start.py only.

Runs app.server unchanged: it starts PostgreSQL itself, in the test folder that
LOCALAPPDATA names. Only Ollama is looked up where it is really installed.
"""

import os
import sys
from pathlib import Path

if __name__ == "__main__":
    # Electron starts the real one in backend/; the programs that open files are found from there.
    os.chdir(Path(__file__).resolve().parents[1])
    sys.path.insert(0, os.getcwd())
    import app  # noqa: F401  # chooses the database library before psycopg is loaded
    from scripts.test_cluster import require_test_cluster

    from app import server
    from app.assistant import process

    require_test_cluster()
    process.PROGRAMS_VARIABLE = "TN_PROGRAMS"
    sys.exit(server.main())
