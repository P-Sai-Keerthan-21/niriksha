"""Investigation and migration rules that need no database."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.db.connection import SCHEMA_VERSION
from app.db.errors import MigrationError
from app.db.migrate import Migration, load_migrations
from app.investigation import audit
from app.investigation.entity_values import InvalidEntityValue, entity_id, normalize
from app.investigation.evidence_files import EvidenceFileError, identify_file
from app.investigation.models import FINDING_TRANSITIONS, EntityType, FindingStatus


class EntityValueTests(unittest.TestCase):
    def test_different_spellings_of_one_identity_match(self) -> None:
        cases = {
            EntityType.PHONE: ("+91 90000-00001", "09000000001", "919000000001", "9000000001",
                               "0091 9000000001", "௯௦௦௦௦௦௦௦௦௧"),
            EntityType.EMAIL: ("Test.User@Example.COM", " test.user@example.com "),
            EntityType.IP_ADDRESS: ("2001:DB8::1", "2001:0db8:0:0:0:0:0:1"),
            EntityType.DOMAIN: ("Example.com.", "example.com"),
            EntityType.BANK_ACCOUNT: ("0012 3456-789", "00123456789"),
            EntityType.PERSON: ("Synthetic  Person", "synthetic person"),
        }
        for kind, spellings in cases.items():
            with self.subTest(kind):
                self.assertEqual(len({normalize(kind, s) for s in spellings}), 1)

    def test_similar_but_different_numbers_stay_apart(self) -> None:
        values = ("9000000001", "+1 900 000 0001", "9000000002", "1930", "+449000000001")
        self.assertEqual(len({normalize(EntityType.PHONE, v) for v in values}), len(values))

    def test_invalid_values_are_refused_without_repeating_them(self) -> None:
        for kind, value in (
            (EntityType.PHONE, "SECRET-NAME"), (EntityType.EMAIL, "SECRET"),
            (EntityType.IP_ADDRESS, "999.1.1.1 SECRET"), (EntityType.DOMAIN, "SECRET VALUE"),
            (EntityType.PERSON, "  "),
        ):
            with self.subTest(kind), self.assertRaises(InvalidEntityValue) as caught:
                normalize(kind, value)
            self.assertNotIn("SECRET", str(caught.exception))

    def test_id_is_stable_and_depends_on_the_type(self) -> None:
        # Pinned: a change here would orphan every stored entity.
        self.assertEqual(
            str(entity_id(EntityType.PHONE, "+919000000001")), "fc87e865-e318-50cc-8765-c36e13220d9f"
        )
        self.assertNotEqual(entity_id(EntityType.DEVICE, "1234"), entity_id(EntityType.BANK_ACCOUNT, "1234"))


class EvidenceFileTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "case"
        (self.folder / "sub").mkdir(parents=True)

    def test_hash_size_and_format_come_from_the_file(self) -> None:
        content = b"synthetic,data\r\n" * 100_000
        path = self.folder / "sub" / "SYN_a.csv"
        path.write_bytes(content)
        before = (path.stat().st_mtime_ns, path.read_bytes())
        identity = identify_file(self.folder, "sub/SYN_a.csv")
        self.assertEqual(identity.sha256, hashlib.sha256(content).hexdigest())
        self.assertEqual((identity.size_bytes, identity.file_format), (len(content), "CSV"))
        self.assertEqual(identity.relative_path, "sub/SYN_a.csv")
        self.assertEqual((path.stat().st_mtime_ns, path.read_bytes()), before)

    def test_files_outside_the_case_folder_are_refused(self) -> None:
        outside = self.folder.parent / "outside.csv"
        outside.write_text("x", encoding="ascii")
        for attempt in ("../outside.csv", str(outside), "sub/../../outside.csv", "sub", "missing.csv"):
            with self.subTest(attempt), self.assertRaises(EvidenceFileError):
                identify_file(self.folder, attempt)


class AuditMetadataTests(unittest.TestCase):
    def test_only_known_keys_with_codes_counts_and_flags_are_accepted(self) -> None:
        db = mock.Mock()
        audit.record(db, computer_name="PC", action="X", metadata={"to_status": "CLOSED", "link_count": 2})
        self.assertEqual(db.execute.call_count, 1)
        for bad in (
            {"phone": "X"}, {"to_status": "9000000001"}, {"to_status": "a name"},
            {"category": "C:\\cases\\file.csv"}, {"password": "SECRET"},
        ):
            with self.subTest(bad), self.assertRaises(ValueError):
                audit.record(db, computer_name="PC", action="X", metadata=bad)
        self.assertEqual(db.execute.call_count, 1)


class FindingRuleTests(unittest.TestCase):
    def test_ai_finding_cannot_become_verified_without_review(self) -> None:
        self.assertNotIn(FindingStatus.VERIFIED, FINDING_TRANSITIONS[FindingStatus.AI_GENERATED])
        self.assertEqual(set(FINDING_TRANSITIONS), set(FindingStatus))


class MigrationFileTests(unittest.TestCase):
    def write(self, **files: str) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, text in files.items():
            (Path(tmp.name) / f"{name}.sql").write_text(text, encoding="utf-8", newline="")
        return Path(tmp.name)

    def test_shipped_migrations_load_and_match_the_expected_version(self) -> None:
        migrations = load_migrations()
        self.assertEqual(migrations[-1].version, SCHEMA_VERSION)
        self.assertFalse(any(m.is_destructive for m in migrations))

    def test_gaps_bad_names_and_own_transactions_are_refused(self) -> None:
        for files in (
            {"0001_a": "", "0003_c": ""}, {"1_a": ""}, {"0001_a": "SELECT 1;\ncommit ;\n"},
        ):
            with self.subTest(files), self.assertRaises(MigrationError):
                load_migrations(self.write(**files))

    def test_line_endings_do_not_change_the_checksum(self) -> None:
        unix, windows = self.write(**{"0001_a": "A\nB\n"}), self.write(**{"0001_a": "A\r\nB\r\n"})
        self.assertEqual(load_migrations(unix)[0].sha256, load_migrations(windows)[0].sha256)

    def test_destructive_statements_are_recognised(self) -> None:
        for text, expected in (
            ("ALTER TABLE a DROP COLUMN b;", True), ("drop table a;", True),
            ("DELETE FROM a;", True), ("TRUNCATE a;", True),
            ("-- DROP TABLE a\nCREATE TABLE b();", False),
            ("CREATE TRIGGER t BEFORE DELETE OR TRUNCATE ON a ...", False),
        ):
            with self.subTest(text):
                self.assertEqual(Migration(1, "x", text).is_destructive, expected)


if __name__ == "__main__":
    unittest.main()
