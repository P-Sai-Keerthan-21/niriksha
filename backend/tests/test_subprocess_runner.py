"""SubprocessRunner tests that use real, short-lived Python processes.

``pg_ctl start`` exits at once but leaves a server that inherits its output
handles. Mocks cannot show the resulting hang, so these tests recreate that
shape with a Python child that leaves a sleeping grandchild behind. PostgreSQL
is not involved.
"""

from __future__ import annotations

import sys
import time
import unittest

from app.db.commands import SubprocessRunner

GRANDCHILD_SECONDS = 8
PROMPT_SECONDS = 5

_SPAWN_GRANDCHILD = (
    "import subprocess, sys; "
    f"subprocess.Popen([sys.executable, '-c', 'import time; time.sleep({GRANDCHILD_SECONDS})']); "
    "print('launched', flush=True); "
)


class SubprocessRunnerTests(unittest.TestCase):
    def test_output_and_exit_code_are_captured(self) -> None:
        code = "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)"
        result = SubprocessRunner().run([sys.executable, "-c", code], timeout=30)
        self.assertEqual(result.returncode, 3)
        self.assertEqual(result.stdout.strip(), "out")
        self.assertEqual(result.stderr.strip(), "err")

    def test_returns_when_the_child_exits_even_if_a_grandchild_keeps_running(self) -> None:
        started = time.monotonic()
        result = SubprocessRunner().run([sys.executable, "-c", _SPAWN_GRANDCHILD], timeout=30)
        elapsed = time.monotonic() - started
        self.assertEqual(result.returncode, 0)
        self.assertIn("launched", result.stdout)
        self.assertLess(elapsed, PROMPT_SECONDS, "runner waited for the grandchild")

    def test_timeout_is_honoured_even_if_a_grandchild_keeps_running(self) -> None:
        code = _SPAWN_GRANDCHILD + "import time; time.sleep(60)"
        started = time.monotonic()
        result = SubprocessRunner().run([sys.executable, "-c", code], timeout=2)
        elapsed = time.monotonic() - started
        self.assertEqual(result.returncode, -1)
        self.assertLess(elapsed, PROMPT_SECONDS, "timeout did not bound the call")


if __name__ == "__main__":
    unittest.main()
