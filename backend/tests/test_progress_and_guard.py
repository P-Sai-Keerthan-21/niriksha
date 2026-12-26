"""The network guard, live progress and the encryption status."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from uuid import uuid4

from app.disk_encryption import Encryption, of_drive
from app.progress import Progress, Step, Work

BACKEND = Path(__file__).resolve().parents[1]
# In a process of its own, because the guard cannot be removed again.
GUARDED = """
import socket, urllib.request
from app import network_guard
network_guard.install()
def refused(action):
    try: action()
    except network_guard.NetworkRefused: return True
    except urllib.error.URLError as e: return isinstance(e.reason, network_guard.NetworkRefused)
    except OSError: return False
    return False
server = socket.create_server(("127.0.0.1", 0))
socket.create_connection(server.getsockname()).close()
udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
print(refused(lambda: socket.create_connection(("192.0.2.1", 80), 1)),
      refused(lambda: socket.getaddrinfo("example.com", 80)),
      refused(lambda: udp.sendto(b"x", ("192.0.2.1", 53))),
      refused(lambda: urllib.request.urlopen("http://192.0.2.1/", timeout=1)),
      refused(lambda: socket.create_connection(("2001:db8::1", 80), 1)))
"""


class NetworkGuardTests(unittest.TestCase):
    def test_only_this_computer_can_be_reached(self) -> None:
        done = subprocess.run([sys.executable, "-c", GUARDED], cwd=BACKEND, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stdout.split(), ["True"] * 5, done.stderr)

    def test_the_program_installs_it_before_anything_else(self) -> None:
        source = (BACKEND / "app/server.py").read_text(encoding="utf-8")
        self.assertLess(source.index("network_guard.install()"), source.index("paths = default_paths()"))


class ProgressTests(unittest.TestCase):
    def test_shows_real_steps_to_the_officer_who_started_them(self) -> None:
        progress, user, case = Progress(), uuid4(), uuid4()
        with progress.of(user, case, Work.OCR, Step.CHECKING_FILE) as work:
            [seen] = progress.list(user, case)
            self.assertEqual((seen.step, seen.total), (Step.CHECKING_FILE, None))
            work.step(Step.READING_PAGES, 4)
            work.advance(3)
            [seen] = progress.list(user, case)
            self.assertEqual((seen.step, seen.done, seen.total), (Step.READING_PAGES, 3, 4))
            self.assertEqual(progress.list(uuid4(), case) + progress.list(user, uuid4()), [])
        self.assertEqual(progress.list(user, case), [])

    def test_ends_when_the_work_fails(self) -> None:
        progress, user, case = Progress(), uuid4(), uuid4()
        with self.assertRaises(ValueError), progress.of(user, case, Work.SCAN, Step.READING_FILES):
            raise ValueError
        self.assertEqual(progress.list(user, case), [])


class EncryptionTests(unittest.TestCase):
    def test_reads_the_answer_of_windows(self) -> None:
        for answer, expected in (("1\r\n", Encryption.ON), ("2", Encryption.OFF), ("5", Encryption.OFF), ("", Encryption.UNKNOWN), ("x", Encryption.UNKNOWN)):
            with self.subTest(answer):
                self.assertIs(of_drive(Path("C:/"), lambda _drive, a=answer: a), expected)

    def test_unknown_if_windows_cannot_be_asked(self) -> None:
        def fails(_drive: str) -> str:
            raise OSError
        self.assertIs(of_drive(Path("C:/"), fails), Encryption.UNKNOWN)
