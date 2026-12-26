"""Login rules that need no database."""

from __future__ import annotations

import re
import unittest
from unittest import mock
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api import create_app
from app.auth.errors import WeakPassword
from app.auth.passwords import Passwords, check_new_password
from app.auth.service import wait_seconds
from app.auth.sessions import SessionStore
from app.security import TOKEN_HEADER, new_launch_token
from tests.fixtures import FakeClock

GOOD = "synthetic lamp river 42"


class PasswordTests(unittest.TestCase):
    def test_hash_is_salted_argon2id_and_hides_the_password(self) -> None:
        passwords = Passwords()
        first, second = passwords.hash(GOOD), passwords.hash(GOOD)
        self.assertTrue(first.startswith("$argon2id$"))
        self.assertNotEqual(first, second)
        self.assertNotIn("synthetic", first)
        self.assertTrue(passwords.verify(first, GOOD))
        self.assertFalse(passwords.verify(first, GOOD + " "))
        self.assertFalse(passwords.verify(None, "decoy"), "an unknown user can never log in")
        self.assertFalse(passwords.verify("not a hash", GOOD))

    def test_tamil_password_matches_however_it_was_composed(self) -> None:
        composed, decomposed = "\u0b95\u0bca" * 8, "\u0b95\u0bc6\u0bbe" * 8
        self.assertNotEqual(composed, decomposed)
        passwords = Passwords()
        self.assertTrue(passwords.verify(passwords.hash(composed), decomposed))

    def test_weak_passwords_are_refused_without_repeating_them(self) -> None:
        for weak in ("short", "x" * 129, "aaaaaaaaaaaaaaaa", "Password123456", "my officer1 login",
                     "tamilnadupolice"):
            with self.subTest(weak), self.assertRaises(WeakPassword) as caught:
                check_new_password(weak, "officer1")
            self.assertNotIn(weak, str(caught.exception))
        check_new_password(GOOD, "officer1")
        check_new_password("நல்ல கடவுச்சொல் 42", "officer1")

    def test_wait_grows_and_is_capped(self) -> None:
        self.assertEqual([wait_seconds(n) for n in (0, 4, 5, 6, 7, 8, 9, 50)],
                         [0, 0, 60, 120, 240, 480, 900, 900])


class SessionStoreTests(unittest.TestCase):
    def test_tokens_are_unique_and_not_kept(self) -> None:
        store, user = SessionStore(), uuid4()
        tokens = {store.create(user) for _ in range(20)}
        self.assertEqual(len(tokens), 20)
        self.assertFalse(any(t in repr(vars(store)) for t in tokens))

    def test_ended_session_is_never_revived(self) -> None:
        store = SessionStore(FakeClock())
        token = store.create(uuid4())
        session = store.find(token)
        assert session is not None
        store.end(session)
        store.touch(session)  # a slow request finishing after logout
        store.set_locked(session, False)
        self.assertIsNone(store.find(token))


class RouteProtectionTests(unittest.TestCase):
    OPEN = {("/health", "get"), ("/auth/login", "post")}

    def setUp(self) -> None:
        self.token = new_launch_token()
        runtime = mock.Mock()
        app = create_app(runtime, self.token)
        # Reads the assembled application, so routers added later are included.
        self.routes = {(path, method) for path, item in app.openapi()["paths"].items() for method in item}
        self.http = TestClient(app, base_url="http://127.0.0.1",
                               headers={TOKEN_HEADER: self.token.reveal()})
        self.http.__enter__()
        self.addCleanup(self.http.__exit__, None, None, None)

    def test_every_route_but_login_and_health_needs_a_session(self) -> None:
        self.assertGreater(len(self.routes), 10)
        self.assertLessEqual(self.OPEN, self.routes)
        for path, method in sorted(self.routes - self.OPEN):
            for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": "Basic eDp5"}):
                with self.subTest(path=path, method=method, headers=headers):
                    url = re.sub(r"\{\w+\}", str(uuid4()), path)
                    response = self.http.request(method, url, headers=headers, json={})
                    self.assertEqual((response.status_code, response.json()["code"]), (401, "not_logged_in"))

    def test_invalid_request_does_not_echo_the_password(self) -> None:
        for body in ({"username": "", "password": "SECRET-VALUE"}, {"password": ["SECRET-VALUE"]},
                     {"username": "x", "password": "SECRET-VALUE" * 50}):
            response = self.http.post("/auth/login", json=body)
            self.assertEqual(response.status_code, 422)
            self.assertNotIn("SECRET", response.text)
        response = self.http.post("/auth/login", content=b'{"password": "SECRET-VALUE"')
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("SECRET", response.text)


if __name__ == "__main__":
    unittest.main()
