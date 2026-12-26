"""Schema, isolation and audit tests on real PostgreSQL, with synthetic data only.

Run as described in test_app_role_integration.py. Everything happens in
throwaway databases that are dropped at the end.
"""

from __future__ import annotations

import hashlib
import secrets
import tempfile
import threading
import unittest
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from unittest import mock
from uuid import UUID, uuid4

import psycopg
from psycopg import errors
from psycopg_pool import ConnectionPool

from app.db import admin
from app.db import pool as pool_module
from app.db.connection import connection_parameters
from app.db.credentials import SecretValue, load_protected_secret
from app.db.errors import MigrationError, SchemaVersionError
from app.db.lifecycle import PostgresLifecycle
from app.db.migrate import Migration, load_migrations, migrate
from app.db.paths import default_paths
from app.db.session import user_transaction
from app.investigation.access import AccessDenied
from app.investigation.models import (
    EVIDENCE_TRANSITIONS,
    FINDING_TRANSITIONS,
    CaseStatus,
    EntityType,
    EvidenceCategory,
    FindingStatus,
    NewCase,
    NewFinding,
    NewOccurrence,
    ProcessingStatus,
    SourceReference,
)
from app.investigation.service import Conflict, InvestigationService
from tests.pg_support import ENABLED, SKIP_REASON, throwaway_database

OWNER: SecretValue
ACCESS: admin.AppAccess
POOL: ConnectionPool
CASE_TABLES = ("cases", "case_assignments", "evidence", "entities", "entity_occurrences",
               "findings", "finding_sources", "audit_events", "import_runs", "cdr_records",
               "import_rejects", "ipdr_records", "caf_records", "bank_records", "conversations",
               "messages", "message_feedback", "documents", "document_files", "templates")


def open_app_pool(access: admin.AppAccess) -> ConnectionPool:
    with (
        mock.patch.object(pool_module, "APP_ROLE", access.role),
        mock.patch.object(pool_module, "APP_DATABASE", access.database),
    ):
        return pool_module.open_pool(load_protected_secret(access.secret_file))


def setUpModule() -> None:
    global OWNER, ACCESS, POOL
    if not ENABLED:
        return
    paths = default_paths()
    lifecycle = PostgresLifecycle(paths)
    lifecycle.start()
    unittest.addModuleCleanup(lifecycle.shutdown)
    OWNER = load_protected_secret(paths.owner_secret_file)
    ACCESS = unittest.enterModuleContext(throwaway_database(OWNER))
    with admin.owner_connection(OWNER, ACCESS.database) as db:
        migrate(db, load_migrations(), ACCESS.role)
    POOL = open_app_pool(ACCESS)
    unittest.addModuleCleanup(POOL.close)


@unittest.skipUnless(ENABLED, SKIP_REASON)
class InvestigationTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.service = InvestigationService(POOL, computer_name="TEST-PC")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def owner_db(self):  # type: ignore[no-untyped-def]
        return admin.owner_connection(OWNER, ACCESS.database)

    def new_user(self, role: str = "IO", active: bool = True) -> UUID:
        with self.owner_db() as db:
            return db.execute(
                "INSERT INTO app.users (username, display_name, role, is_active) "
                "VALUES (%s, 'Synthetic Officer', %s, %s) RETURNING id",
                (f"user-{secrets.token_hex(6)}", role, active),
            ).fetchone()[0]

    def new_case(self, user: UUID, crime_number: str = "SYN-1/2026") -> UUID:
        case = self.service.create_case(
            user, NewCase(crime_number, date(2026, 12, 1), "Synthetic Station", "Synthetic District")
        )
        folder = self.folder / str(case.id)
        folder.mkdir()
        self.service.set_evidence_folder(user, case.id, folder)
        return case.id

    def new_evidence(self, user: UUID, case: UUID, name: str = "SYN_cdr.csv") -> UUID:
        (self.folder / str(case) / name).write_bytes(b"synthetic " + name.encode())
        return self.service.register_evidence(user, case, name, EvidenceCategory.CDR).id

    def sighting(self, evidence: UUID, value: str = "9000000001", row: str = "row 2") -> NewOccurrence:
        return NewOccurrence(evidence, EntityType.PHONE, value, row, datetime(2026, 12, 1, tzinfo=UTC))

    def count(self, table: str, where: str = "true", *values: object) -> int:
        with self.owner_db() as db:
            return db.execute(f"SELECT count(*) FROM app.{table} WHERE {where}", values).fetchone()[0]


class SchemaTests(InvestigationTestCase):
    def test_every_table_has_a_primary_key_and_no_cascading_delete(self) -> None:
        with self.owner_db() as db:
            tables = {r[0] for r in db.execute(
                "SELECT relname FROM pg_class WHERE relnamespace = 'app'::regnamespace AND relkind = 'r'")}
            with_key = {r[0] for r in db.execute(
                "SELECT conrelid::regclass::text FROM pg_constraint WHERE contype = 'p' "
                "AND connamespace = 'app'::regnamespace")}
            delete_rules = {r[0] for r in db.execute(
                "SELECT confdeltype FROM pg_constraint WHERE contype = 'f' "
                "AND connamespace = 'app'::regnamespace")}
        self.assertEqual(tables, {"users", "user_credentials", "settings", "ocr_pages", "ocr_corrections", *CASE_TABLES})
        self.assertEqual({k.removeprefix("app.") for k in with_key}, tables)
        self.assertEqual(delete_rules, {"a"}, "every foreign key must refuse deletion")

    def test_expected_indexes_exist(self) -> None:
        with self.owner_db() as db:
            names = {r[0] for r in db.execute("SELECT indexname FROM pg_indexes WHERE schemaname = 'app'")}
        self.assertLessEqual({
            "cases_owner_activity_idx", "case_assignments_active_key", "case_assignments_user_idx",
            "evidence_case_path_hash_key", "entities_type_value_key", "entity_occurrences_entity_idx",
            "entity_occurrences_case_idx", "findings_case_status_idx", "finding_sources_evidence_idx",
            "audit_events_case_idx", "audit_events_actor_idx", "import_runs_content_key",
            "cdr_records_calling_idx", "cdr_records_called_idx", "cdr_records_time_idx"}, names)

    def test_invalid_rows_are_refused_by_the_database_itself(self) -> None:
        user = self.new_user()
        case, other_case = self.new_case(user), self.new_case(user)
        evidence = self.new_evidence(user, case)
        digest = "a" * 64
        insert_evidence = ("INSERT INTO app.evidence (case_id, original_filename, relative_path, "
                           "file_format, size_bytes, sha256, category, ingested_by, file_type) "
                           "VALUES (%s, 'f', %s, 'CSV', %s, %s, %s, %s, 'CSV')")
        insert_case = ("INSERT INTO app.cases (owner_id, crime_number, incident_date, station, "
                       "district, description, status) VALUES (%s, %s, '2026-01-01', 's', 'd', '', %s)")
        attempts = (
            (errors.CheckViolation, "INSERT INTO app.users (username, display_name, role) VALUES ('abc', 'x', 'ROOT')", ()),
            (errors.UniqueViolation, "INSERT INTO app.users (username, display_name, role) "
                                     "SELECT username, 'x', 'IO' FROM app.users LIMIT 1", ()),
            (errors.CheckViolation, insert_case, (user, "1", "DELETED")),
            (errors.CheckViolation, insert_case, (user, "  ", "OPEN")),
            (errors.NotNullViolation, insert_case, (user, None, "OPEN")),
            (errors.ForeignKeyViolation, insert_case, (uuid4(), "1", "OPEN")),
            (errors.CheckViolation, insert_evidence, (case, "a.csv", 1, "ABC", "CDR", user)),
            (errors.CheckViolation, insert_evidence, (case, "a.csv", -1, digest, "CDR", user)),
            (errors.CheckViolation, insert_evidence, (case, "a.csv", 1, digest, "SMS", user)),
            (errors.CheckViolation, insert_evidence, (case, "../a.csv", 1, digest, "CDR", user)),
            (errors.CheckViolation, insert_evidence, (case, "C:/a.csv", 1, digest, "CDR", user)),
            (errors.CheckViolation, insert_evidence, (case, "a\\b.csv", 1, digest, "CDR", user)),
            (errors.CheckViolation, "INSERT INTO app.entities VALUES (%s, 'CAR', 'x')", (uuid4(),)),
            (errors.ForeignKeyViolation,  # evidence of one case attached to another
             "INSERT INTO app.finding_sources SELECT f.id, f.case_id, %s, 'row 1' FROM app.findings f "
             "WHERE f.case_id = %s", (evidence, other_case)),
        )
        self.service.create_finding(user, other_case, NewFinding("SYNTHETIC", "x"))
        with self.owner_db() as db:
            for expected, statement, values in attempts:
                with self.subTest(statement[:60], values=values), self.assertRaises(expected):
                    db.execute(statement, values)

    def test_role_can_write_only_the_designed_columns_and_never_delete(self) -> None:
        with self.owner_db() as db:
            columns = db.execute(
                "SELECT c.relname, a.attname FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid "
                "WHERE c.relnamespace = 'app'::regnamespace AND c.relkind = 'r' AND a.attnum > 0 "
                "AND has_column_privilege(%s, c.oid, a.attnum, 'UPDATE')", (ACCESS.role,)).fetchall()
            deletable = db.execute(
                "SELECT relname FROM pg_class WHERE relkind = 'r' AND "
                "relnamespace IN ('app'::regnamespace, 'migration'::regnamespace) "
                "AND has_table_privilege(%s, oid, 'DELETE, TRUNCATE')", (ACCESS.role,)).fetchall()
        self.assertEqual(set(columns), {
            *(("cases", c) for c in ("status", "evidence_folder", "incident_date", "station", "district", "description")),
            ("conversations", "title"), ("conversations", "archived_at"), ("documents", "reviewed_at"),
            ("case_assignments", "revoked_at"), ("case_assignments", "revoked_by"),
            ("evidence", "processing_status"), ("evidence", "category"),
            ("findings", "status"), ("findings", "superseded_by"), ("users", "is_active"),
            *(("user_credentials", c) for c in
              ("password_hash", "must_change", "failed_attempts", "locked_until", "changed_at")),
            *(("settings", c) for c in ("value", "updated_by", "updated_at", "text_value")),
            # Read again after a failure, or reviewed. A trigger ends this when the text is in use.
            *(("ocr_pages", c) for c in ("page_count", "status", "engine", "confidence", "threshold", "pieces",
                                         "needs_review", "read_at", "reviewed_by", "reviewed_at")),
            # A trigger allows these once, when the import finishes; superseded_by once more later.
            *(("import_runs", c) for c in
              ("status", "finished_at", "failure_code", "failure_fields", "header_row", "source_columns", "rows_read",
               "rows_imported", "rows_rejected", "rows_duplicate", "warnings", "superseded_by"))})
        self.assertEqual(deletable, [])
        self.assertEqual(admin.verify(OWNER, ACCESS), [])

    def test_migration_history_is_out_of_the_applications_reach(self) -> None:
        with POOL.connection() as db, self.assertRaises(errors.InsufficientPrivilege):
            db.execute("SELECT * FROM migration.history")


class CaseIsolationTests(InvestigationTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.alice, self.bob = self.new_user(), self.new_user()
        self.case = self.new_case(self.alice)
        self.evidence = self.new_evidence(self.alice, self.case)

    def test_every_operation_refuses_another_officers_case(self) -> None:
        finding = self.service.create_finding(self.alice, self.case, NewFinding("SYNTHETIC", "x")).id
        s, c = self.service, self.case
        operations = {
            "open": lambda u: s.open_case(u, c),
            "status": lambda u: s.set_case_status(u, c, CaseStatus.CLOSED),
            "folder": lambda u: s.set_evidence_folder(u, c, self.folder),
            "assign": lambda u: s.assign_investigator(u, c, u),
            "revoke": lambda u: s.revoke_assignment(u, c, self.alice),
            "register": lambda u: s.register_evidence(u, c, "x.csv", EvidenceCategory.CDR),
            "evidence": lambda u: s.list_evidence(u, c),
            "scan": lambda u: s.scan_folder(u, c),
            "confirm": lambda u: s.confirm_evidence(u, c, [self.evidence]),
            "assignments": lambda u: s.list_assignments(u, c),
            "integrity": lambda u: s.verify_evidence_integrity(u, c, self.evidence),
            "evidence status": lambda u: s.set_evidence_status(u, c, self.evidence, ProcessingStatus.CONFIRMED),
            "category": lambda u: s.correct_evidence_category(u, c, self.evidence, EvidenceCategory.CAF),
            "activity": lambda u: s.activity(u, c),
            "folder for text recognition": lambda u: s.evidence_folder(u, c, "OCR_READ"),
            "import": lambda u: s.import_evidence(u, c, self.evidence),
            "imports": lambda u: s.list_imports(u, c),
            "import summary": lambda u: s.get_import(u, c, uuid4()),
            "rejects": lambda u: s.list_import_rejects(u, c, uuid4()),
            "calls": lambda u: s.list_imported_calls(u, c, uuid4()),
            "record": lambda u: s.record_occurrence(u, c, self.sighting(self.evidence)),
            "occurrences": lambda u: s.list_occurrences(u, c),
            "links": lambda u: s.list_case_links(u, c),
            "finding": lambda u: s.create_finding(u, c, NewFinding("SYNTHETIC", "x")),
            "ai finding": lambda u: s.record_ai_finding(u, c, NewFinding("SYNTHETIC", "x"), "m"),
            "finding status": lambda u: s.change_finding_status(u, c, finding, FindingStatus.VERIFIED),
            "findings": lambda u: s.list_findings(u, c),
            "sources": lambda u: s.list_finding_sources(u, c, finding),
        }
        public = {n for n in dir(InvestigationService) if not n.startswith("_")}
        self.assertEqual(len(operations), len(public - {"create_case", "list_cases", "list_audit_events", "list_colleagues"}),
                         "a new operation needs an entry here")
        # An administrator is refused too (FR-1.3), as are an inactive and an unknown user.
        outsiders = {"officer": self.bob, "admin": self.new_user("ADMIN"),
                     "inactive": self.new_user(active=False), "unknown": uuid4()}
        for who, user in outsiders.items():
            for name, operation in operations.items():
                with self.subTest(who=who, operation=name), self.assertRaises(AccessDenied):
                    operation(user)
            self.assertEqual(s.list_cases(user), [])

    def test_missing_and_forbidden_cases_look_the_same(self) -> None:
        messages = []
        for case in (self.case, uuid4()):
            with self.assertRaises(AccessDenied) as caught:
                self.service.open_case(self.bob, case)
            messages.append(str(caught.exception))
        self.assertEqual(messages[0], messages[1])

    def test_assignment_grants_and_revocation_removes_access(self) -> None:
        self.service.assign_investigator(self.alice, self.case, self.bob)
        self.assertEqual(self.service.open_case(self.bob, self.case).id, self.case)
        self.assertEqual(len(self.service.list_evidence(self.bob, self.case)), 1)
        with self.assertRaises(AccessDenied):  # only the owner manages the case
            self.service.assign_investigator(self.bob, self.case, self.new_user())
        with self.assertRaises(Conflict):
            self.service.assign_investigator(self.alice, self.case, self.bob)
        self.service.revoke_assignment(self.alice, self.case, self.bob)
        with self.assertRaises(AccessDenied):
            self.service.open_case(self.bob, self.case)
        self.service.assign_investigator(self.alice, self.case, self.bob)  # history allows it again
        self.assertEqual(self.count("case_assignments", "case_id = %s", self.case), 2)
        with self.assertRaises(Conflict):
            self.service.assign_investigator(self.alice, self.case, self.new_user("ADMIN"))

    def test_deactivated_owner_loses_access_at_once(self) -> None:
        with self.owner_db() as db:
            db.execute("UPDATE app.users SET is_active = false WHERE id = %s", (self.alice,))
        with self.assertRaises(AccessDenied):
            self.service.open_case(self.alice, self.case)

    def test_row_level_security_blocks_raw_sql_without_the_service(self) -> None:
        self.service.record_occurrence(self.alice, self.case, self.sighting(self.evidence))
        self.service.create_finding(self.alice, self.case, NewFinding(
            "SYNTHETIC", "x", (SourceReference(self.evidence, "row 2"),)))
        self.service.assign_investigator(self.alice, self.case, self.new_user())
        for table in CASE_TABLES:
            with self.subTest(table):
                with user_transaction(POOL, self.bob) as db:
                    self.assertEqual(db.execute(f"SELECT count(*) FROM app.{table}").fetchone(), (0,))
                with POOL.connection() as db:  # no user set at all
                    self.assertEqual(db.execute(f"SELECT count(*) FROM app.{table}").fetchone(), (0,))
        with user_transaction(POOL, self.bob) as db:
            self.assertEqual(db.execute("UPDATE app.cases SET status = 'CLOSED'").rowcount, 0)
            self.assertEqual(db.execute("UPDATE app.findings SET status = 'REJECTED'").rowcount, 0)
        forged = (
            ("INSERT INTO app.findings (case_id, finding_type, description, origin, created_by) "
             "VALUES (%s, 'SYNTHETIC', 'x', 'INVESTIGATOR', %s)", (self.case, self.bob)),
            ("INSERT INTO app.findings (case_id, finding_type, description, origin, created_by) "
             "VALUES (%s, 'SYNTHETIC', 'x', 'INVESTIGATOR', %s)", (self.case, self.alice)),
            ("INSERT INTO app.case_assignments (case_id, user_id, assigned_by) VALUES (%s, %s, %s)",
             (self.case, self.bob, self.bob)),
            ("INSERT INTO app.cases (owner_id, crime_number, incident_date, station, district, "
             "description) VALUES (%s, '1', '2026-01-01', 's', 'd', '')", (self.alice,)),
            ("INSERT INTO app.audit_events (computer_name, action, outcome, case_id) "
             "VALUES ('x', 'FORGED', 'SUCCESS', %s)", (self.case,)),
        )
        for statement, values in forged:
            with self.subTest(statement[:50]), self.assertRaises(errors.InsufficientPrivilege):
                with user_transaction(POOL, self.bob) as db:
                    db.execute(statement, values)

    def test_service_checks_hold_even_without_row_level_security(self) -> None:
        self.service.record_occurrence(self.alice, self.case, self.sighting(self.evidence))
        bobs = self.new_case(self.bob)
        self.service.record_occurrence(self.bob, bobs, self.sighting(self.new_evidence(self.bob, bobs)))
        parameters = connection_parameters(admin.OWNER_ROLE, ACCESS.database, OWNER)
        with ConnectionPool(kwargs=parameters, min_size=1, max_size=2, open=True) as superuser_pool:
            unprotected = InvestigationService(superuser_pool, computer_name="TEST-PC")
            with self.assertRaises(AccessDenied):
                unprotected.open_case(self.bob, self.case)
            self.assertEqual([c.id for c in unprotected.list_cases(self.bob)], [bobs])
            self.assertEqual(unprotected.list_case_links(self.bob, bobs), [])

    def test_user_does_not_leak_to_the_next_request_on_the_same_connection(self) -> None:
        parameters = connection_parameters(ACCESS.role, ACCESS.database, load_protected_secret(ACCESS.secret_file))
        with ConnectionPool(kwargs=parameters, min_size=1, max_size=1, open=True) as single:
            with user_transaction(single, self.alice) as db:
                first = db.info.backend_pid
                self.assertGreater(db.execute("SELECT count(*) FROM app.cases").fetchone()[0], 0)
            with self.assertRaises(ZeroDivisionError), user_transaction(single, self.alice):
                raise ZeroDivisionError
            with single.connection() as db:
                self.assertEqual(db.info.backend_pid, first, "must be the same connection")
                self.assertEqual(db.execute("SELECT app.current_user_id()").fetchone(), (None,))
                self.assertEqual(db.execute("SELECT count(*) FROM app.cases").fetchone(), (0,))


class EntityTests(InvestigationTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.alice, self.bob = self.new_user(), self.new_user()
        self.a, self.b = self.new_case(self.alice, "SYN-A"), self.new_case(self.bob, "SYN-B")
        self.ea, self.eb = self.new_evidence(self.alice, self.a), self.new_evidence(self.bob, self.b)

    def test_shared_entity_is_stored_once_and_discloses_nothing(self) -> None:
        number = "9" + str(secrets.randbelow(10**9)).zfill(9)
        self.service.record_occurrence(self.alice, self.a, self.sighting(self.ea, number))
        with user_transaction(POOL, self.bob) as db:  # before: Bob cannot even see that it exists
            self.assertIsNone(db.execute(
                "SELECT id FROM app.entities WHERE normalized_value = %s", ("+91" + number,)).fetchone())
        self.service.record_occurrence(self.bob, self.b, self.sighting(self.eb, "+91 " + number))
        self.assertEqual(self.count("entities", "normalized_value = %s", "+91" + number), 1)
        self.assertEqual(self.service.list_case_links(self.bob, self.b), [])
        self.assertEqual(self.service.list_case_links(self.alice, self.a), [])
        self.assertEqual([o.case_id for o in self.service.list_occurrences(self.bob, self.b)], [self.b])
        with self.assertRaises(AccessDenied):
            self.service.open_case(self.bob, self.a)
        with self.owner_db() as db:  # the shared row has nothing else to give away
            columns = {r[0] for r in db.execute(
                "SELECT attname FROM pg_attribute WHERE attrelid = 'app.entities'::regclass "
                "AND attnum > 0 AND NOT attisdropped")}
        self.assertEqual(columns, {"id", "entity_type", "normalized_value"})

    def test_link_appears_only_while_both_cases_are_accessible(self) -> None:
        self.service.record_occurrence(self.alice, self.a, self.sighting(self.ea))
        self.service.record_occurrence(self.bob, self.b, self.sighting(self.eb, row="row 7"))
        self.service.assign_investigator(self.bob, self.b, self.alice)
        [link] = self.service.list_case_links(self.alice, self.a)
        self.assertEqual((link.other_case_id, link.other_crime_number, link.other_evidence_id,
                          link.other_source_reference), (self.b, "SYN-B", self.eb, "row 7"))
        self.assertEqual(self.service.list_case_links(self.bob, self.b), [], "Bob still cannot see case A")
        self.service.revoke_assignment(self.bob, self.b, self.alice)
        self.assertEqual(self.service.list_case_links(self.alice, self.a), [])

    def test_occurrence_keeps_the_original_value_and_its_source(self) -> None:
        self.service.record_occurrence(self.alice, self.a, self.sighting(self.ea, "090000-00001"))
        [seen] = self.service.list_occurrences(self.alice, self.a)
        self.assertEqual((seen.observed_value, seen.normalized_value), ("090000-00001", "+919000000001"))
        self.assertEqual((seen.evidence_id, seen.source_reference), (self.ea, "row 2"))
        self.assertEqual((seen.recorded_by, seen.extraction_method), (self.alice, "MANUAL"))
        self.assertEqual(seen.occurred_at, datetime(2026, 12, 1, tzinfo=UTC))
        with self.assertRaises(Conflict):
            self.service.record_occurrence(self.alice, self.a, self.sighting(self.ea, "9000000001"))

    def test_occurrences_are_paged(self) -> None:
        for n in range(5):
            self.service.record_occurrence(self.alice, self.a, self.sighting(self.ea, row=f"row {n}"))
        pages = [self.service.list_occurrences(self.alice, self.a, limit=2, offset=o) for o in (0, 2, 4)]
        self.assertEqual([len(p) for p in pages], [2, 2, 1])
        self.assertEqual(len({o.id for p in pages for o in p}), 5)

    def test_occurrence_cannot_cite_evidence_of_another_case(self) -> None:
        second = self.new_case(self.alice)
        with self.assertRaises(AccessDenied):
            self.service.record_occurrence(self.alice, second, self.sighting(self.ea))


class EvidenceTests(InvestigationTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.user = self.new_user()
        self.case = self.new_case(self.user)

    def test_metadata_and_hash_are_stored_and_tampering_is_detected(self) -> None:
        path = self.folder / str(self.case) / "SYN_x.csv"
        path.write_bytes(b"synthetic content")
        evidence = self.service.register_evidence(
            self.user, self.case, "SYN_x.csv", EvidenceCategory.BANK_STATEMENT, "synthetic source")
        self.assertEqual(evidence.sha256, hashlib.sha256(b"synthetic content").hexdigest())
        self.assertEqual((evidence.size_bytes, evidence.file_format, evidence.category,
                          evidence.ingested_by, evidence.processing_status),
                         (17, "CSV", "BANK_STATEMENT", self.user, "REGISTERED"))
        self.assertEqual(self.service.list_evidence(self.user, self.case), [evidence])
        self.assertTrue(self.service.verify_evidence_integrity(self.user, self.case, evidence.id))
        with self.assertRaises(Conflict):
            self.service.register_evidence(self.user, self.case, "SYN_x.csv", EvidenceCategory.CDR)
        path.write_bytes(b"synthetic CONTENT")
        self.assertFalse(self.service.verify_evidence_integrity(self.user, self.case, evidence.id))
        path.unlink()
        self.assertFalse(self.service.verify_evidence_integrity(self.user, self.case, evidence.id))

    def test_evidence_cannot_be_moved_rehashed_or_deleted(self) -> None:
        evidence = self.new_evidence(self.user, self.case)
        other = self.new_case(self.user)
        for statement, values in (
            ("UPDATE app.evidence SET case_id = %s WHERE id = %s", (other, evidence)),
            ("UPDATE app.evidence SET sha256 = %s WHERE id = %s", ("b" * 64, evidence)),
            ("DELETE FROM app.evidence WHERE id = %s", (evidence,)),
            ("DELETE FROM app.cases WHERE id = %s", (self.case,)),
        ):
            with self.subTest(statement), self.assertRaises(errors.InsufficientPrivilege):
                with user_transaction(POOL, self.user) as db:
                    db.execute(statement, values)
        self.service.record_occurrence(self.user, self.case, self.sighting(evidence))
        with self.owner_db() as db, self.assertRaises(errors.ForeignKeyViolation):
            db.execute("DELETE FROM app.evidence WHERE id = %s", (evidence,))  # not even the owner

    def test_folder_is_chosen_once_and_files_need_confirmation_before_processing(self) -> None:
        with self.assertRaises(Conflict):
            self.service.set_evidence_folder(self.user, self.case, self.folder)
        with self.assertRaises(errors.CheckViolation), user_transaction(POOL, self.user) as db:
            db.execute("UPDATE app.cases SET evidence_folder = 'C:/other' WHERE id = %s", (self.case,))
        evidence = self.new_evidence(self.user, self.case)
        with self.assertRaises(Conflict):
            self.service.set_evidence_status(self.user, self.case, evidence, ProcessingStatus.PROCESSING)
        for status in (ProcessingStatus.CONFIRMED, ProcessingStatus.PROCESSING, ProcessingStatus.PROCESSED):
            self.service.set_evidence_status(self.user, self.case, evidence, status)
        with self.assertRaises(Conflict):
            self.service.correct_evidence_category(self.user, self.case, evidence, EvidenceCategory.CAF)
        self.assertEqual(set(EVIDENCE_TRANSITIONS), set(ProcessingStatus))


class FindingTests(InvestigationTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.user = self.new_user()
        self.case = self.new_case(self.user)
        self.evidence = self.new_evidence(self.user, self.case)
        self.new = NewFinding("SYNTHETIC_PATTERN", "Synthetic lead", (
            SourceReference(self.evidence, "row 2"), SourceReference(self.evidence, "row 9")), Decimal("0.750"))

    def current(self, finding: UUID):  # type: ignore[no-untyped-def]
        return next(f for f in self.service.list_findings(self.user, self.case) if f.id == finding)

    def test_ai_finding_starts_unverified_and_needs_two_human_steps(self) -> None:
        finding = self.service.record_ai_finding(self.user, self.case, self.new, "synthetic-model 1.0")
        self.assertEqual((finding.status, finding.reviewed_by, finding.confidence),
                         ("AI_GENERATED", None, Decimal("0.750")))
        with self.assertRaises(Conflict):
            self.service.change_finding_status(self.user, self.case, finding.id, FindingStatus.VERIFIED)
        for status in (FindingStatus.INVESTIGATOR_REVIEWED, FindingStatus.VERIFIED):
            self.service.change_finding_status(self.user, self.case, finding.id, status)
        after = self.current(finding.id)
        self.assertEqual((after.status, after.reviewed_by, after.origin), ("VERIFIED", self.user, "AI"))
        self.assertEqual(self.service.list_finding_sources(self.user, self.case, finding.id),
                         list(self.new.sources))

    def test_caller_cannot_choose_the_starting_status_or_the_reviewer(self) -> None:
        for column, value in (("status", "VERIFIED"), ("reviewed_by", str(self.user))):
            with self.subTest(column), self.assertRaises(errors.InsufficientPrivilege):
                with user_transaction(POOL, self.user) as db:
                    db.execute(
                        "INSERT INTO app.findings (case_id, finding_type, description, origin, model_version, "
                        f"created_by, {column}) VALUES (%s, 'SYNTHETIC', 'x', 'AI', 'm', %s, %s)",
                        (self.case, self.user, value))

    def test_finding_without_sources_cannot_be_verified(self) -> None:
        finding = self.service.create_finding(self.user, self.case, NewFinding("SYNTHETIC", "x")).id
        with self.assertRaises(Conflict):
            self.service.change_finding_status(self.user, self.case, finding, FindingStatus.VERIFIED)
        with self.assertRaises(errors.CheckViolation), user_transaction(POOL, self.user) as db:
            db.execute("UPDATE app.findings SET status = 'VERIFIED' WHERE id = %s", (finding,))

    def test_sources_are_frozen_once_a_finding_is_decided(self) -> None:
        finding = self.service.create_finding(self.user, self.case, self.new).id
        self.service.change_finding_status(self.user, self.case, finding, FindingStatus.VERIFIED)
        with self.assertRaises(errors.CheckViolation), user_transaction(POOL, self.user) as db:
            db.execute("INSERT INTO app.finding_sources VALUES (%s, %s, %s, 'row 3')",
                       (finding, self.case, self.evidence))

    def test_database_and_python_agree_on_every_transition(self) -> None:
        S = FindingStatus
        route = {S.AI_GENERATED: (), S.INVESTIGATOR_REVIEWED: (S.INVESTIGATOR_REVIEWED,),
                 S.VERIFIED: (S.INVESTIGATOR_REVIEWED, S.VERIFIED), S.REJECTED: (S.REJECTED,),
                 S.SUPERSEDED: (S.SUPERSEDED,)}
        replacement = self.service.create_finding(self.user, self.case, self.new).id
        for start in S:
            for target in S:
                finding = self.service.record_ai_finding(self.user, self.case, self.new, "m").id
                for step in route[start]:
                    self.service.change_finding_status(self.user, self.case, finding, step,
                                                       replacement if step is S.SUPERSEDED else None)
                try:
                    with user_transaction(POOL, self.user) as db:
                        db.execute("UPDATE app.findings SET status = %s, superseded_by = %s WHERE id = %s",
                                   (target, replacement if target is S.SUPERSEDED else None, finding))
                    allowed = True
                except errors.CheckViolation:
                    allowed = False
                with self.subTest(f"{start} -> {target}"):
                    self.assertEqual(allowed, target in FINDING_TRANSITIONS[start])

    def test_superseding_needs_a_finding_from_the_same_case(self) -> None:
        old = self.service.create_finding(self.user, self.case, self.new).id
        elsewhere = self.service.create_finding(self.user, self.new_case(self.user), NewFinding("SYNTHETIC", "x")).id
        for replacement, error in ((None, Conflict), (old, Conflict), (elsewhere, AccessDenied)):
            with self.subTest(error), self.assertRaises(error):
                self.service.change_finding_status(self.user, self.case, old, FindingStatus.SUPERSEDED, replacement)


class AuditTests(InvestigationTestCase):
    def test_events_carry_actor_case_computer_and_no_case_content(self) -> None:
        user, stranger, administrator = self.new_user(), self.new_user(), self.new_user("ADMIN")
        case = self.new_case(user, "SECRET-CRIME-NO")
        evidence = self.new_evidence(user, case, "SECRET-FILE.csv")
        self.service.record_occurrence(user, case, self.sighting(evidence, "9888877777"))
        finding = self.service.create_finding(user, case, NewFinding("SYNTHETIC", "SECRET-TEXT")).id
        self.service.change_finding_status(user, case, finding, FindingStatus.REJECTED)
        with self.assertRaises(AccessDenied):
            self.service.open_case(stranger, case)
        events = self.service.list_audit_events(administrator)
        mine = [e for e in reversed(events) if e.case_id == case]
        self.assertEqual([e.action for e in mine], [
            "CASE_CREATED", "EVIDENCE_FOLDER_SET", "EVIDENCE_REGISTERED", "ENTITY_RECORDED",
            "FINDING_CREATED", "FINDING_STATUS_CHANGED"])
        self.assertEqual({(e.actor_id, e.computer_name, e.outcome) for e in mine}, {(user, "TEST-PC", "SUCCESS")})
        self.assertEqual(mine[-1].metadata, {"from_status": "INVESTIGATOR_REVIEWED", "to_status": "REJECTED"})
        [denied] = [e for e in events if e.outcome == "DENIED" and e.target_id == case]
        self.assertEqual((denied.actor_id, denied.case_id, denied.action), (stranger, None, "CASE_OPENED"))
        everything = repr(events)
        for secret in ("SECRET", "9888877777", str(self.folder)):
            self.assertNotIn(secret, everything)

    def test_only_administrators_read_the_log(self) -> None:
        with self.assertRaises(AccessDenied):
            self.service.list_audit_events(self.new_user())

    def test_application_cannot_change_delete_or_forge_events(self) -> None:
        user = self.new_user()
        self.new_case(user)
        for statement in (
            "UPDATE app.audit_events SET action = 'X'", "DELETE FROM app.audit_events",
            "TRUNCATE app.audit_events",
            "INSERT INTO app.audit_events (computer_name, action, outcome, actor_id) "
            "VALUES ('x', 'FORGED', 'SUCCESS', NULL)",
            "INSERT INTO app.audit_events (computer_name, action, outcome, occurred_at) "
            "VALUES ('x', 'FORGED', 'SUCCESS', now())",
        ):
            with self.subTest(statement), self.assertRaises(errors.InsufficientPrivilege):
                with user_transaction(POOL, user) as db:
                    db.execute(statement)

    def test_failed_change_leaves_no_event_and_failed_event_no_change(self) -> None:
        user = self.new_user()
        case = self.new_case(user)
        before = self.count("audit_events")
        with self.assertRaises(Conflict):
            self.service.set_case_status(user, case, CaseStatus.OPEN)
        self.assertEqual(self.count("audit_events"), before)
        with mock.patch("app.investigation.audit.record", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.service.set_case_status(user, case, CaseStatus.CLOSED)
        self.assertEqual(self.service.open_case(user, case).status, "OPEN")

    def test_chain_survives_parallel_writers_and_reveals_tampering(self) -> None:
        user = self.new_user()
        cases = [self.new_case(user) for _ in range(4)]
        failures: list[Exception] = []

        def work(case: UUID) -> None:
            try:
                for _ in range(10):
                    self.service.open_case(user, case)
            except Exception as exc:
                failures.append(exc)

        threads = [threading.Thread(target=work, args=(case,)) for case in cases]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        self.assertEqual(failures, [])
        self.assertIsNone(admin.first_broken_audit_event(OWNER, ACCESS))

        with self.owner_db() as db, self.assertRaises(errors.InsufficientPrivilege):
            db.execute("UPDATE app.audit_events SET outcome = 'FAILED'")  # the trigger stops the owner too
        change = "UPDATE app.audit_events SET outcome = %s WHERE seq = 5"
        try:
            with self.owner_db() as db:  # what someone with full database access could do
                db.execute("ALTER TABLE app.audit_events DISABLE TRIGGER USER")
                db.execute(change, ("FAILED",))
            self.assertEqual(admin.first_broken_audit_event(OWNER, ACCESS), 5)
        finally:
            with self.owner_db() as db:
                db.execute(change, ("SUCCESS",))
                db.execute("ALTER TABLE app.audit_events ENABLE TRIGGER USER")


class MigrationTests(InvestigationTestCase):
    def test_migrations_are_ordered_repeatable_atomic_and_tamper_evident(self) -> None:
        good = load_migrations()
        broken = Migration(len(good) + 1, "broken", "CREATE TABLE app.half_done (id int);\nSELECT 1/0;")
        drop = Migration(len(good) + 1, "drop", "DROP TABLE app.finding_sources;")
        with throwaway_database(OWNER) as access:
            with self.assertRaises(SchemaVersionError):
                open_app_pool(access)
            with admin.owner_connection(OWNER, access.database) as db:
                self.assertEqual(migrate(db, good, access.role), [m.version for m in good])
                self.assertEqual(migrate(db, good, access.role), [], "a second run changes nothing")
                with self.assertRaises(MigrationError):
                    migrate(db, [*good, broken], access.role)
                self.assertEqual(db.execute("SELECT to_regclass('app.half_done')").fetchone(), (None,))
                self.assertEqual(db.execute("SELECT app.schema_version()").fetchone(), (len(good),))
                with self.assertRaises(MigrationError):
                    migrate(db, [*good, drop], access.role)
                edited = [Migration(1, good[0].name, good[0].text + "\n-- edited"), *good[1:]]
                with self.assertRaises(MigrationError):
                    migrate(db, edited, access.role)
                with self.assertRaises(MigrationError):
                    migrate(db, [], access.role)
            open_app_pool(access).close()
            admin.provision(OWNER, access)  # re-provisioning must not widen the grants
            self.assertEqual(admin.verify(OWNER, access), [])
            with admin.owner_connection(OWNER, access.database) as db:
                self.assertEqual(db.execute(
                    "SELECT has_table_privilege(%s, 'app.cases', 'INSERT')", (access.role,)).fetchone(), (False,))


if __name__ == "__main__":
    unittest.main()
