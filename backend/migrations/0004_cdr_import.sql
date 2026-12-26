-- CDR import (FR-5.1, FR-5.5, FR-5.6): one row per attempt, per call and per
-- refused line. Rules and column meanings: docs/planning/CDR_IMPORT.md.

-- Lets a run prove that its hash is the registered hash of its evidence.
ALTER TABLE app.evidence ADD CONSTRAINT evidence_case_id_hash_key UNIQUE (case_id, id, sha256);

CREATE TABLE app.import_runs (
    id              uuid PRIMARY KEY DEFAULT uuidv7(),
    case_id         uuid NOT NULL,
    evidence_id     uuid NOT NULL,
    source_sha256   text NOT NULL,
    parser_version  text NOT NULL CHECK (parser_version ~ '^[A-Z][A-Z0-9_]{0,49}$'),
    imported_by     uuid NOT NULL REFERENCES app.users (id),
    started_at      timestamptz NOT NULL,
    finished_at     timestamptz,
    -- RUNNING exists only inside the importing transaction.
    status          text NOT NULL DEFAULT 'RUNNING' CHECK (status IN ('RUNNING', 'SUCCEEDED', 'FAILED')),
    failure_code    text CHECK (failure_code ~ '^[A-Z][A-Z_]{2,49}$'),
    failure_fields  text[] NOT NULL DEFAULT '{}',
    header_row      integer CHECK (header_row > 0),
    -- The file's own column names, which give source_values their meaning.
    source_columns  jsonb CHECK (jsonb_typeof(source_columns) = 'array'),
    rows_read       integer NOT NULL DEFAULT 0,
    rows_imported   integer NOT NULL DEFAULT 0 CHECK (rows_imported >= 0),
    rows_rejected   integer NOT NULL DEFAULT 0 CHECK (rows_rejected >= 0),
    rows_duplicate  integer NOT NULL DEFAULT 0 CHECK (rows_duplicate >= 0),
    warnings        jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(warnings) = 'object'),
    -- Set when a changed version of the same file replaced this import.
    superseded_by   uuid,
    CONSTRAINT import_runs_case_id_key UNIQUE (case_id, id),
    CONSTRAINT import_runs_case_evidence_id_key UNIQUE (case_id, evidence_id, id),
    FOREIGN KEY (case_id, evidence_id, source_sha256) REFERENCES app.evidence (case_id, id, sha256),
    FOREIGN KEY (case_id, superseded_by) REFERENCES app.import_runs (case_id, id),
    CHECK (rows_read = rows_imported + rows_rejected + rows_duplicate),
    CHECK ((status = 'FAILED') = (failure_code IS NOT NULL)),
    CHECK ((status = 'RUNNING') = (finished_at IS NULL)),
    CHECK (status = 'SUCCEEDED' OR (rows_imported = 0 AND superseded_by IS NULL)),
    CHECK (superseded_by <> id)
);
CREATE INDEX import_runs_evidence_idx ON app.import_runs (case_id, evidence_id, started_at);
-- The same content is counted once per case, even from two copies of a file.
CREATE UNIQUE INDEX import_runs_content_key ON app.import_runs (case_id, source_sha256)
    WHERE status = 'SUCCEEDED' AND superseded_by IS NULL;

CREATE TABLE app.cdr_records (
    id                uuid PRIMARY KEY DEFAULT uuidv7(),
    case_id           uuid NOT NULL,
    evidence_id       uuid NOT NULL,
    run_id            uuid NOT NULL,
    source_row        integer NOT NULL CHECK (source_row > 0),  -- line number in the file
    calling_number    text NOT NULL CHECK (calling_number ~ '^\+?[0-9]{3,15}$'),
    called_number     text NOT NULL CHECK (called_number ~ '^\+?[0-9]{3,15}$'),
    started_at        timestamptz NOT NULL,
    duration_seconds  integer CHECK (duration_seconds >= 0),
    call_type         text CHECK (call_type IN ('VOICE_OUT', 'VOICE_IN', 'SMS_OUT', 'SMS_IN')),
    imei              text CHECK (imei ~ '^[0-9]{14,16}$'),
    imsi              text CHECK (imsi ~ '^[0-9]{14,15}$'),
    cell_id           text CHECK (length(cell_id) BETWEEN 1 AND 100),
    tower_location    text CHECK (length(tower_location) BETWEEN 1 AND 500),
    warnings          text[] NOT NULL DEFAULT '{}',
    source_values     jsonb NOT NULL CHECK (jsonb_typeof(source_values) = 'array'),
    FOREIGN KEY (case_id, evidence_id, run_id)
        REFERENCES app.import_runs (case_id, evidence_id, id),
    CONSTRAINT cdr_records_source_key UNIQUE (run_id, source_row)
);
CREATE INDEX cdr_records_calling_idx ON app.cdr_records (case_id, calling_number, started_at);
CREATE INDEX cdr_records_called_idx ON app.cdr_records (case_id, called_number, started_at);
CREATE INDEX cdr_records_time_idx ON app.cdr_records (case_id, started_at);
CREATE INDEX cdr_records_imei_idx ON app.cdr_records (case_id, imei) WHERE imei IS NOT NULL;

-- Every line that did not become a record, so nothing disappears silently.
CREATE TABLE app.import_rejects (
    run_id         uuid NOT NULL,
    case_id        uuid NOT NULL,
    source_row     integer NOT NULL CHECK (source_row > 0),
    reason         text NOT NULL CHECK (reason ~ '^[A-Z][A-Z_]{2,49}$'),
    field          text CHECK (field ~ '^[a-z][a-z_]{2,49}$'),
    duplicate_of   integer CHECK (duplicate_of < source_row),
    source_values  jsonb NOT NULL CHECK (jsonb_typeof(source_values) = 'array'),
    PRIMARY KEY (run_id, source_row),
    FOREIGN KEY (case_id, run_id) REFERENCES app.import_runs (case_id, id),
    CHECK ((reason = 'DUPLICATE_ROW') = (duplicate_of IS NOT NULL))
);
CREATE INDEX import_rejects_reason_idx ON app.import_rejects (run_id, reason, source_row);

-- A run is completed once, with counts that match the stored rows. After that
-- only superseded_by can still be set, also once.
CREATE FUNCTION app.import_runs_before_update() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF OLD.status = 'RUNNING' THEN
        IF NEW.status = 'RUNNING' THEN
            RAISE EXCEPTION 'an import can only be completed' USING ERRCODE = 'check_violation';
        END IF;
        IF (SELECT count(*) FROM app.cdr_records WHERE run_id = NEW.id) <> NEW.rows_imported
           OR (SELECT count(*) FROM app.import_rejects WHERE run_id = NEW.id)
              <> NEW.rows_rejected + NEW.rows_duplicate THEN
            RAISE EXCEPTION 'import counts do not match the stored rows'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF OLD.superseded_by IS NOT NULL
       OR to_jsonb(NEW) - 'superseded_by' <> to_jsonb(OLD) - 'superseded_by' THEN
        RAISE EXCEPTION 'a completed import cannot be changed' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER import_runs_before_update BEFORE UPDATE ON app.import_runs
    FOR EACH ROW EXECUTE FUNCTION app.import_runs_before_update();

ALTER TABLE app.import_runs ENABLE ROW LEVEL SECURITY;
CREATE POLICY import_runs_select ON app.import_runs FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY import_runs_insert ON app.import_runs FOR INSERT WITH CHECK (
    imported_by = (SELECT app.current_investigator_id())
    AND case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY import_runs_update ON app.import_runs FOR UPDATE
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));

-- Rows can only be added while their import is running, never afterwards.
ALTER TABLE app.cdr_records ENABLE ROW LEVEL SECURITY;
CREATE POLICY cdr_records_select ON app.cdr_records FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY cdr_records_insert ON app.cdr_records FOR INSERT WITH CHECK (
    case_id = ANY (ARRAY(SELECT app.accessible_case_ids()))
    AND run_id = ANY (ARRAY(SELECT id FROM app.import_runs WHERE status = 'RUNNING')));

ALTER TABLE app.import_rejects ENABLE ROW LEVEL SECURITY;
CREATE POLICY import_rejects_select ON app.import_rejects FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY import_rejects_insert ON app.import_rejects FOR INSERT WITH CHECK (
    case_id = ANY (ARRAY(SELECT app.accessible_case_ids()))
    AND run_id = ANY (ARRAY(SELECT id FROM app.import_runs WHERE status = 'RUNNING')));

REVOKE ALL ON app.import_runs, app.cdr_records, app.import_rejects FROM @APP_ROLE@;
GRANT SELECT,
      INSERT (case_id, evidence_id, source_sha256, parser_version, imported_by, started_at),
      UPDATE (status, finished_at, failure_code, failure_fields, header_row, source_columns,
              rows_read, rows_imported, rows_rejected, rows_duplicate, warnings, superseded_by)
      ON app.import_runs TO @APP_ROLE@;
GRANT SELECT,
      INSERT (case_id, evidence_id, run_id, source_row, calling_number, called_number, started_at,
              duration_seconds, call_type, imei, imsi, cell_id, tower_location, warnings,
              source_values)
      ON app.cdr_records TO @APP_ROLE@;
GRANT SELECT,
      INSERT (run_id, case_id, source_row, reason, field, duplicate_of, source_values)
      ON app.import_rejects TO @APP_ROLE@;
