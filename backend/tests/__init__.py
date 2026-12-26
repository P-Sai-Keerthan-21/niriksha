"""Tests for the sidecar. Nothing here touches the real PostgreSQL cluster.

Tests with a database run on a server of their own: python -m scripts.run_tests
"""

import os
from pathlib import Path

import app  # noqa: F401  # chooses the database library before a test loads psycopg

if os.environ.get("TN_PG_INTEGRATION") == "1":
    from scripts.test_cluster import require_test_cluster

    from app.assistant import process

    require_test_cluster()
    # Only the installed Ollama is looked up outside the folder of the test server.
    process.PROGRAMS_VARIABLE = "TN_PROGRAMS"
    assert Path(os.environ["TN_PROGRAMS"]) != Path(os.environ["LOCALAPPDATA"])
