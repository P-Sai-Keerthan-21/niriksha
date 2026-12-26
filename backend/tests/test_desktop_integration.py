"""The desktop application with the real service, on a throwaway database.

Opens windows on the screen, so it runs only with TN_DESKTOP=1. The desktop has to be built
before: npm run build:dev in desktop/. What is clicked is in desktop/tests/e2e/real.spec.ts.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import uvicorn
from scripts import make_demo_data

from app import api, network_guard
from app.security import new_launch_token
from app.server import open_listener
from tests import test_auth_integration as base

setUpModule = base.setUpModule
BACKEND = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.environ.get("TN_DESKTOP") == "1", "set TN_DESKTOP=1 to open the desktop application")
class DesktopTests(base.AuthTestCase):
    def test_the_demonstration_in_the_real_window(self) -> None:
        network_guard.install()  # as in the program: any other computer would be refused
        name, _ = self.new_user()
        token, listener = new_launch_token(), open_listener()
        with (tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as raw,
              mock.patch.object(api, "app_folder", lambda: Path(raw) / "own")):
            folder = Path(raw)
            (folder / "own").mkdir()
            make_demo_data.main(folder / "data")
            server = uvicorn.Server(uvicorn.Config(
                api.create_app(mock.Mock(pool=base.POOL), token), log_config=None, access_log=False))
            thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]})
            thread.start()
            try:
                while not server.started:
                    self.assertTrue(thread.is_alive())
                    time.sleep(0.05)
                endpoint = folder / "endpoint.json"
                endpoint.write_text(json.dumps({"event": "ready", "host": "127.0.0.1",
                                                "port": listener.getsockname()[1], "token": token.reveal()}))
                desktop = BACKEND.parent / "desktop"
                done = subprocess.run(
                    ["node", str(desktop / "node_modules" / "@playwright" / "test" / "cli.js"), "test", "--project=real"],
                    cwd=desktop, timeout=900, env=os.environ | {
                        "TN_DEV_NODE": sys.executable, "TN_DEV_SIDECAR": str(BACKEND / "tests" / "desktop_bridge.py"),
                        "TN_TEST_ENDPOINT": str(endpoint), "TN_TEST_DATA": str(folder / "data"),
                        "TN_TEST_USER": name, "TN_TEST_PASSWORD": base.SECOND,
                        "TN_TEST_ADMIN": self.admin_name, "TN_TEST_ADMIN_PASSWORD": base.ADMIN_PASSWORD})
            finally:
                server.should_exit = True
                thread.join(60)
        self.assertEqual(done.returncode, 0)


if __name__ == "__main__":
    unittest.main()
