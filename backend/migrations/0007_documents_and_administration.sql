-- Generated documents and supplied templates (FR-12.1 to 12.6, FR-4.3, FR-4.4), and
-- the anonymised export for the development team (FR-15.6).
--
-- To undo: a later migration drops the function, document_files, documents and
-- templates, in this order. The generated files stay in the output folder.

CREATE TABLE app.templates (
    id           uuid PRIMARY KEY DEFAULT uuidv7(),
    -- A template belongs to the officer who supplied it, not to a case.
    owner_id     uuid NOT NULL REFERENCES app.users (id),
    name         text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 100),
    kind         text NOT NULL CHECK (kind IN ('REPORT', 'LETTER', 'EMAIL')),
    file_format  text NOT NULL CHECK (file_format IN ('docx', 'txt')),
    content      bytea NOT NULL CHECK (octet_length(content) BETWEEN 1 AND 5242880),
    sha256       text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    fields       text[] NOT NULL DEFAULT '{}',
    created_at   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT templates_owner_content_key UNIQUE (owner_id, kind, sha256)
);

CREATE TABLE app.documents (
    id            uuid PRIMARY KEY DEFAULT uuidv7(),
    case_id       uuid NOT NULL REFERENCES app.cases (id),
    name          text NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
    kind          text NOT NULL CHECK (kind IN ('REPORT', 'LETTER', 'EMAIL')),
    template_key  text CHECK (template_key ~ '^[A-Z][A-Z_]{2,49}$'),
    template_id   uuid REFERENCES app.templates (id),
    language      text NOT NULL CHECK (language IN ('en', 'ta')),
    version       integer NOT NULL CHECK (version > 0),
    fields        jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(fields) = 'object'),
    created_by    uuid NOT NULL REFERENCES app.users (id),
    created_at    timestamptz NOT NULL DEFAULT now(),
    reviewed_by   uuid REFERENCES app.users (id),
    reviewed_at   timestamptz,
    CHECK ((template_key IS NULL) <> (template_id IS NULL)),
    CHECK ((reviewed_by IS NULL) = (reviewed_at IS NULL)),
    CONSTRAINT documents_case_id_key UNIQUE (case_id, id),
    CONSTRAINT documents_version_key UNIQUE (case_id, name, version)
);

CREATE TABLE app.document_files (
    case_id      uuid NOT NULL,
    document_id  uuid NOT NULL,
    file_format  text NOT NULL CHECK (file_format IN ('docx', 'pdf', 'txt')),
    filename     text NOT NULL CHECK (length(filename) BETWEEN 5 AND 200 AND filename !~ '[/\\:]'),
    sha256       text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    size_bytes   bigint NOT NULL CHECK (size_bytes > 0),
    PRIMARY KEY (document_id, file_format),
    FOREIGN KEY (case_id, document_id) REFERENCES app.documents (case_id, id)
);

-- A review is recorded once and names the person who made it.
CREATE FUNCTION app.documents_before_update() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF OLD.reviewed_at IS NOT NULL THEN
        RAISE EXCEPTION 'this document is already reviewed' USING ERRCODE = 'check_violation';
    END IF;
    NEW.reviewed_by := app.current_investigator_id();
    NEW.reviewed_at := now();
    RETURN NEW;
END $$;
CREATE TRIGGER documents_before_update BEFORE UPDATE ON app.documents
    FOR EACH ROW EXECUTE FUNCTION app.documents_before_update();

ALTER TABLE app.templates ENABLE ROW LEVEL SECURITY;
CREATE POLICY templates_select ON app.templates FOR SELECT
    USING (owner_id = (SELECT app.current_investigator_id()));
CREATE POLICY templates_insert ON app.templates FOR INSERT
    WITH CHECK (owner_id = (SELECT app.current_investigator_id()));

ALTER TABLE app.documents ENABLE ROW LEVEL SECURITY;
CREATE POLICY documents_select ON app.documents FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY documents_insert ON app.documents FOR INSERT WITH CHECK (
    created_by = (SELECT app.current_investigator_id())
    AND case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY documents_update ON app.documents FOR UPDATE
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));

ALTER TABLE app.document_files ENABLE ROW LEVEL SECURITY;
CREATE POLICY document_files_select ON app.document_files FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY document_files_insert ON app.document_files FOR INSERT
    WITH CHECK (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));

-- FR-15.6 lets an administrator export anonymised case data, while FR-1.3 keeps case
-- data from administrators. Both hold: the database itself replaces everything that
-- names a person, so the administrator and the program only ever see the result.
--
-- Numbers, accounts, devices and addresses become codes from a secret that exists for
-- one export only. Names, postal addresses, free text, file names and case numbers are
-- left out. Dates are moved, by another number of days in each case. Times are cut to a
-- quarter of an hour, durations to minutes, amounts to two digits.
--
-- This lowers the risk that somebody recognises an event; it cannot exclude it. The file
-- must still be handled as confidential.
CREATE FUNCTION app.anonymised_records(secret text)
RETURNS TABLE (record_type text, record jsonb)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF NOT app.is_administrator() THEN
        RAISE EXCEPTION 'only an administrator may do this' USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF length(secret) < 32 THEN
        RAISE EXCEPTION 'the export needs a secret' USING ERRCODE = 'check_violation';
    END IF;
    RETURN QUERY
    WITH runs AS (
        -- Each case gets its own secret and shift. Whoever recognises one event of one case
        -- learns nothing about the others.
        SELECT r.id, k.own, make_interval(days => 30 + ('x' || left(k.own, 7))::bit(28)::int % 3000)
            AS shift
        FROM app.import_runs r CROSS JOIN LATERAL (SELECT encode(sha256(convert_to(
            secret || '|' || r.case_id::text, 'UTF8')), 'hex') AS own) k
        WHERE r.status = 'SUCCEEDED' AND r.superseded_by IS NULL)
    SELECT 'CDR', jsonb_build_object(
        'case', app.pseudonym(r.own, 'CASE', c.case_id::text),
        'calling', app.pseudonym(r.own, 'NUMBER', c.calling_number),
        'called', app.pseudonym(r.own, 'NUMBER', c.called_number),
        'started_at', app.coarse_time(c.started_at - r.shift),
        'duration_minutes', ceil(c.duration_seconds / 60.0)::int, 'call_type', c.call_type,
        'device', app.pseudonym(r.own, 'DEVICE', c.imei),
        'cell', app.pseudonym(r.own, 'CELL', c.cell_id), 'warnings', c.warnings)
    FROM app.cdr_records c JOIN runs r ON r.id = c.run_id
    UNION ALL
    SELECT 'IPDR', jsonb_build_object(
        'case', app.pseudonym(r.own, 'CASE', i.case_id::text),
        'subscriber', app.pseudonym(r.own, 'NUMBER', i.subscriber),
        'public_ip', app.pseudonym(r.own, 'IP', host(i.public_ip)),
        'destination_ip', app.pseudonym(r.own, 'IP', host(i.destination_ip)),
        'destination_port', i.destination_port,
        'started_at', app.coarse_time(i.started_at - r.shift),
        'ended_at', app.coarse_time(i.ended_at - r.shift),
        'upload_mb', round(i.upload_bytes / 1e6), 'download_mb', round(i.download_bytes / 1e6),
        'device', app.pseudonym(r.own, 'DEVICE', i.imei), 'warnings', i.warnings)
    FROM app.ipdr_records i JOIN runs r ON r.id = i.run_id
    UNION ALL
    SELECT 'CAF', jsonb_build_object(
        'case', app.pseudonym(r.own, 'CASE', f.case_id::text),
        'number', app.pseudonym(r.own, 'NUMBER', f.phone),
        'device', app.pseudonym(r.own, 'DEVICE', f.imei),
        'activated_at', (f.activated_at - r.shift)::date, 'warnings', f.warnings)
    FROM app.caf_records f JOIN runs r ON r.id = f.run_id
    UNION ALL
    SELECT 'BANK_STATEMENT', jsonb_build_object(
        'case', app.pseudonym(r.own, 'CASE', b.case_id::text),
        'account', app.pseudonym(r.own, 'ACCOUNT', b.account_number),
        'counterparty', app.pseudonym(r.own, 'ACCOUNT', b.counterparty_account),
        'transaction_at', app.coarse_time(b.transaction_at - r.shift),
        'has_time', b.has_time, 'debit_rupees', app.coarse_rupees(b.debit_paise), 'credit_rupees', app.coarse_rupees(b.credit_paise),
        'warnings', b.warnings)
    FROM app.bank_records b JOIN runs r ON r.id = b.run_id;
END $$;

CREATE FUNCTION app.coarse_time(value timestamptz) RETURNS timestamptz
LANGUAGE sql IMMUTABLE SET search_path = pg_catalog, pg_temp
AS $$ SELECT date_bin('15 minutes', value, '2000-01-01 00:00:00+00') $$;

-- Rs 842 becomes 840, and Rs 48,250 becomes 48,000.
CREATE FUNCTION app.coarse_rupees(paise bigint) RETURNS bigint
LANGUAGE sql IMMUTABLE SET search_path = pg_catalog, pg_temp
AS $$ SELECT CASE WHEN paise IS NULL THEN NULL ELSE round(paise / 100.0,
          2 - length((paise / 100)::text))::bigint END $$;

CREATE FUNCTION app.pseudonym(secret text, kind text, value text) RETURNS text
LANGUAGE sql IMMUTABLE SET search_path = pg_catalog, pg_temp
AS $$ SELECT kind || '-' || left(encode(sha256(convert_to(
          secret || '|' || kind || '|' || value || '|' || secret, 'UTF8')), 'hex'), 16) $$;

-- Where the hash chain of the audit log first fails, or null (FR-13.2). The program
-- itself may not calculate the hashes, so it asks here.
CREATE FUNCTION app.first_broken_audit_event() RETURNS bigint
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF NOT app.is_administrator() THEN
        RAISE EXCEPTION 'only an administrator may do this' USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN (SELECT position FROM (
        SELECT e.seq, row_number() OVER w AS position, e.entry_hash, e.prev_hash,
            app.audit_entry_hash(e) AS expected_hash,
            lag(e.entry_hash, 1, repeat('0', 64)) OVER w AS expected_prev
        FROM app.audit_events e WINDOW w AS (ORDER BY e.seq)) chain
        WHERE seq <> position OR entry_hash <> expected_hash OR prev_hash <> expected_prev
        ORDER BY position LIMIT 1);
END $$;

REVOKE ALL ON FUNCTION app.first_broken_audit_event() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.first_broken_audit_event() TO @APP_ROLE@;
REVOKE ALL ON FUNCTION app.anonymised_records(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION app.pseudonym(text, text, text), app.coarse_time(timestamptz),
    app.coarse_rupees(bigint) FROM PUBLIC;
REVOKE ALL ON app.templates, app.documents, app.document_files FROM @APP_ROLE@;
GRANT EXECUTE ON FUNCTION app.anonymised_records(text) TO @APP_ROLE@;
GRANT SELECT, INSERT (owner_id, name, kind, file_format, content, sha256, fields)
    ON app.templates TO @APP_ROLE@;
GRANT SELECT, INSERT (case_id, name, kind, template_key, template_id, language, version, fields,
                      created_by), UPDATE (reviewed_at) ON app.documents TO @APP_ROLE@;
GRANT SELECT, INSERT (case_id, document_id, file_format, filename, sha256, size_bytes)
    ON app.document_files TO @APP_ROLE@;
