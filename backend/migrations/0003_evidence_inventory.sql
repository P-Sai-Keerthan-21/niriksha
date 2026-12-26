-- What a folder scan reports (FR-3.1 to FR-3.5), and a case's last activity (FR-2.3).

ALTER TABLE app.evidence
    ADD COLUMN file_type text NOT NULL CHECK (file_type IN
        ('CSV', 'EXCEL', 'PDF_TEXT', 'PDF_SCANNED', 'IMAGE', 'TEXT', 'UNSUPPORTED')),
    ADD COLUMN status_reason text CHECK (status_reason ~ '^[A-Z][A-Z_]{2,49}$'),
    -- Unknown until the content can be read, for example before OCR.
    ALTER COLUMN category DROP NOT NULL,
    ADD CHECK (category IS NOT NULL OR processing_status IN ('NEEDS_OCR', 'UNSUPPORTED')),
    ADD CHECK (processing_status <> 'UNSUPPORTED' OR status_reason IS NOT NULL);
-- processing_status now also depends on the content, so the scan sets it.
GRANT INSERT (file_type, status_reason, processing_status) ON app.evidence TO @APP_ROLE@;

ALTER TABLE app.cases ADD COLUMN last_activity_at timestamptz NOT NULL DEFAULT now();
CREATE INDEX cases_owner_activity_idx ON app.cases (owner_id, last_activity_at DESC);
DROP INDEX app.cases_owner_idx;

CREATE OR REPLACE FUNCTION app.cases_before_update() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF OLD.evidence_folder IS NOT NULL
       AND NEW.evidence_folder IS DISTINCT FROM OLD.evidence_folder THEN
        RAISE EXCEPTION 'evidence folder is already set' USING ERRCODE = 'check_violation';
    END IF;
    -- updated_at means the case itself changed, not that someone worked on it.
    IF NEW.last_activity_at = OLD.last_activity_at THEN
        NEW.updated_at := now();
    END IF;
    RETURN NEW;
END $$;

-- As in 0001, plus the case's last activity, which every audited event moves.
CREATE OR REPLACE FUNCTION app.audit_events_seal() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    last_seq  bigint;
    last_hash text;
BEGIN
    -- Before the audit lock: a transaction that already changed this case would
    -- otherwise wait for that lock while its holder waits for the case.
    UPDATE app.cases SET last_activity_at = clock_timestamp() WHERE id = NEW.case_id;
    PERFORM pg_advisory_xact_lock(hashtextextended('app.audit_events', 0));
    SELECT seq, entry_hash INTO last_seq, last_hash
    FROM app.audit_events ORDER BY seq DESC LIMIT 1;
    NEW.seq := coalesce(last_seq, 0) + 1;
    NEW.occurred_at := clock_timestamp();
    NEW.actor_id := (SELECT id FROM app.users WHERE id = app.current_user_id());
    NEW.prev_hash := coalesce(last_hash, repeat('0', 64));
    NEW.entry_hash := app.audit_entry_hash(NEW);
    RETURN NEW;
END $$;
