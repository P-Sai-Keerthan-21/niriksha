"""The offline check must not claim that the network was off when it was on. Nothing is started here."""

from __future__ import annotations

import unittest
from unittest import mock

from scripts import check_full_start as check


class OfflineTests(unittest.TestCase):
    def test_it_does_not_start_while_the_network_is_on(self) -> None:
        with (mock.patch.object(check.sys, "argv", ["check", "--offline"]), mock.patch.object(check, "port_in_use", return_value=False),
              mock.patch.object(check, "network_is_on", return_value=True), mock.patch.object(check.subprocess, "run") as run,
              self.assertRaisesRegex(SystemExit, "network is still on")):
            check.main()
        run.assert_not_called()

    def test_it_does_not_start_beside_another_database(self) -> None:
        with (mock.patch.object(check, "port_in_use", return_value=True), mock.patch.object(check.subprocess, "run") as run,
              self.assertRaisesRegex(SystemExit, "Close NIRIKSHA")):
            check.main()
        run.assert_not_called()

    def test_only_this_computer_counts_as_local(self) -> None:
        for address, local in (("127.0.0.1:80", True), ("[::1]:80", True), ("0.0.0.0:80", False), ("[::]:80", False),
                               ("192.168.1.5:443", False), ("[fe80::1%5]:443", False)):
            with self.subTest(address):
                self.assertIs(check._local(address), local)

    def test_no_way_out_means_off(self) -> None:
        with mock.patch.object(check.socket.socket, "connect", side_effect=OSError):
            self.assertFalse(check.network_is_on())


if __name__ == "__main__":
    unittest.main()
