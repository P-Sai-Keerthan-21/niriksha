"""Stands where Electron expects the sidecar, for test_desktop_integration.py only.

Hands over the address of the service that the test already runs, and ends with its parent.
"""

import os
import sys
from pathlib import Path

if __name__ == "__main__":
    print(Path(os.environ["TN_TEST_ENDPOINT"]).read_text("utf-8"), flush=True)
    sys.stdin.read()
