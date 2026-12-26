-- Internet sessions (IPDR), subscriber forms (CAF) and bank statements
-- (FR-5.2 to 5.4), with the same rules as call records: every record names its
-- file, import and line, rows are added only while their import runs, and nothing
-- can be changed or deleted afterwards. Rules: docs/planning/EVIDENCE_IMPORT.md.
--
-- To undo: a later migration drops the three tables and restores the trigger
-- function of 0004. That deletes imported records; the evidence files can be
-- imported again.

ALTER TABLE app.import_runs ADD COLUMN record_type text NOT NULL DEFAULT 'CDR'
    CHECK (record_type IN ('CDR', 'IPDR', 'CAF', 'BANK_STATEMENT'));

-- The sheet or page. source_row is unique in the whole file without it.
ALTER TABLE app.cdr_records ADD COLUMN source_place text CHECK (length(source_place) BETWEEN 1 AND 100);
ALTER TABLE app.import_rejects ADD COLUMN source_place text CHECK (length(source_place) BETWEEN 1 AND 100);

CREATE TABLE app.ipdr_records (
    id                uuid PRIMARY KEY DEFAULT uuidv7(),
    case_id           uuid NOT NULL,
    evidence_id       uuid NOT NULL,
    run_id            uuid NOT NULL,
    source_row        integer NOT NULL CHECK (source_row > 0),
    subscriber        text CHECK (subscriber ~ '^\+?[0-9]{3,15}$'),
    private_ip        inet,
    public_ip         inet,
    public_port       integer CHECK (public_port BETWEEN 0 AND 65535),
    destination_ip    inet,
    destination_port  integer CHECK (destination_port BETWEEN 0 AND 65535),
    started_at        timestamptz NOT NULL,
    ended_at          timestamptz,
    upload_bytes      bigint CHECK (upload_bytes >= 0),
    download_bytes    bigint CHECK (download_bytes >= 0),
    imei              text CHECK (imei ~ '^[0-9]{14,16}$'),
    imsi              text CHECK (imsi ~ '^[0-9]{14,15}$'),
    cell_id           text CHECK (length(cell_id) BETWEEN 1 AND 100),
    warnings          text[] NOT NULL DEFAULT '{}',
    source_values     jsonb NOT NULL CHECK (jsonb_typeof(source_values) = 'array'),
    source_place      text CHECK (length(source_place) BETWEEN 1 AND 100),
    CHECK (private_ip IS NOT NULL OR public_ip IS NOT NULL),
    FOREIGN KEY (case_id, evidence_id, run_id)
        REFERENCES app.import_runs (case_id, evidence_id, id),
    CONSTRAINT ipdr_records_source_key UNIQUE (run_id, source_row)
);
CREATE INDEX ipdr_records_subscriber_idx ON app.ipdr_records (case_id, subscriber, started_at);
CREATE INDEX ipdr_records_ip_idx ON app.ipdr_records (case_id, public_ip, started_at);
CREATE INDEX ipdr_records_time_idx ON app.ipdr_records (case_id, started_at);

CREATE TABLE app.caf_records (
    id                     uuid PRIMARY KEY DEFAULT uuidv7(),
    case_id                uuid NOT NULL,
    evidence_id            uuid NOT NULL,
    run_id                 uuid NOT NULL,
    source_row             integer NOT NULL CHECK (source_row > 0),
    phone                  text NOT NULL CHECK (phone ~ '^\+?[0-9]{3,15}$'),
    subscriber_name        text CHECK (length(subscriber_name) BETWEEN 1 AND 500),
    father_or_spouse_name  text CHECK (length(father_or_spouse_name) BETWEEN 1 AND 500),
    date_of_birth          date,
    address                text CHECK (length(address) BETWEEN 1 AND 2000),
    id_type                text CHECK (length(id_type) BETWEEN 1 AND 200),
    id_number              text CHECK (length(id_number) BETWEEN 1 AND 200),
    alternate_phone        text CHECK (alternate_phone ~ '^\+?[0-9]{3,15}$'),
    email                  text CHECK (length(email) BETWEEN 3 AND 320),
    sim_number             text CHECK (length(sim_number) BETWEEN 1 AND 50),
    imei                   text CHECK (imei ~ '^[0-9]{14,16}$'),
    activated_at           date,
    operator               text CHECK (length(operator) BETWEEN 1 AND 200),
    circle                 text CHECK (length(circle) BETWEEN 1 AND 200),
    point_of_sale          text CHECK (length(point_of_sale) BETWEEN 1 AND 500),
    warnings               text[] NOT NULL DEFAULT '{}',
    source_values          jsonb NOT NULL CHECK (jsonb_typeof(source_values) = 'array'),
    source_place           text CHECK (length(source_place) BETWEEN 1 AND 100),
    FOREIGN KEY (case_id, evidence_id, run_id)
        REFERENCES app.import_runs (case_id, evidence_id, id),
    CONSTRAINT caf_records_source_key UNIQUE (run_id, source_row)
);
CREATE INDEX caf_records_phone_idx ON app.caf_records (case_id, phone);

CREATE TABLE app.bank_records (
    id                    uuid PRIMARY KEY DEFAULT uuidv7(),
    case_id               uuid NOT NULL,
    evidence_id           uuid NOT NULL,
    run_id                uuid NOT NULL,
    source_row            integer NOT NULL CHECK (source_row > 0),
    account_number        text CHECK (length(account_number) BETWEEN 1 AND 50),
    holder_name           text CHECK (length(holder_name) BETWEEN 1 AND 500),
    transaction_at        timestamptz NOT NULL,
    has_time              boolean NOT NULL,
    value_date            date,
    description           text CHECK (length(description) BETWEEN 1 AND 2000),
    reference             text CHECK (length(reference) BETWEEN 1 AND 200),
    counterparty_account  text CHECK (length(counterparty_account) BETWEEN 1 AND 200),
    counterparty_name     text CHECK (length(counterparty_name) BETWEEN 1 AND 500),
    -- Money in whole paise. A binary fraction would lose some.
    debit_paise           bigint CHECK (debit_paise >= 0),
    credit_paise          bigint CHECK (credit_paise >= 0),
    balance_paise         bigint,
    channel               text CHECK (length(channel) BETWEEN 1 AND 100),
    warnings              text[] NOT NULL DEFAULT '{}',
    source_values         jsonb NOT NULL CHECK (jsonb_typeof(source_values) = 'array'),
    source_place          text CHECK (length(source_place) BETWEEN 1 AND 100),
    CHECK ((debit_paise IS NULL) <> (credit_paise IS NULL)),
    FOREIGN KEY (case_id, evidence_id, run_id)
        REFERENCES app.import_runs (case_id, evidence_id, id),
    CONSTRAINT bank_records_source_key UNIQUE (run_id, source_row)
);
CREATE INDEX bank_records_account_idx ON app.bank_records (case_id, account_number, transaction_at);
CREATE INDEX bank_records_time_idx ON app.bank_records (case_id, transaction_at);

CREATE OR REPLACE FUNCTION app.import_runs_before_update() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    stored bigint;
BEGIN
    IF OLD.status = 'RUNNING' THEN
        IF NEW.status = 'RUNNING' THEN
            RAISE EXCEPTION 'an import can only be completed' USING ERRCODE = 'check_violation';
        END IF;
        -- All four, so an import cannot hide rows in the table of another type.
        SELECT (SELECT count(*) FROM app.cdr_records WHERE run_id = NEW.id)
             + (SELECT count(*) FROM app.ipdr_records WHERE run_id = NEW.id)
             + (SELECT count(*) FROM app.caf_records WHERE run_id = NEW.id)
             + (SELECT count(*) FROM app.bank_records WHERE run_id = NEW.id) INTO stored;
        IF stored <> NEW.rows_imported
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

ALTER TABLE app.ipdr_records ENABLE ROW LEVEL SECURITY;
CREATE POLICY ipdr_records_select ON app.ipdr_records FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY ipdr_records_insert ON app.ipdr_records FOR INSERT WITH CHECK (
    case_id = ANY (ARRAY(SELECT app.accessible_case_ids()))
    AND run_id = ANY (ARRAY(SELECT id FROM app.import_runs
                            WHERE status = 'RUNNING' AND record_type = 'IPDR')));

ALTER TABLE app.caf_records ENABLE ROW LEVEL SECURITY;
CREATE POLICY caf_records_select ON app.caf_records FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY caf_records_insert ON app.caf_records FOR INSERT WITH CHECK (
    case_id = ANY (ARRAY(SELECT app.accessible_case_ids()))
    AND run_id = ANY (ARRAY(SELECT id FROM app.import_runs
                            WHERE status = 'RUNNING' AND record_type = 'CAF')));

ALTER TABLE app.bank_records ENABLE ROW LEVEL SECURITY;
CREATE POLICY bank_records_select ON app.bank_records FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY bank_records_insert ON app.bank_records FOR INSERT WITH CHECK (
    case_id = ANY (ARRAY(SELECT app.accessible_case_ids()))
    AND run_id = ANY (ARRAY(SELECT id FROM app.import_runs
                            WHERE status = 'RUNNING' AND record_type = 'BANK_STATEMENT')));

REVOKE ALL ON app.ipdr_records, app.caf_records, app.bank_records FROM @APP_ROLE@;
GRANT INSERT (record_type) ON app.import_runs TO @APP_ROLE@;
GRANT INSERT (source_place) ON app.cdr_records TO @APP_ROLE@;
GRANT INSERT (source_place) ON app.import_rejects TO @APP_ROLE@;
GRANT SELECT,
      INSERT (case_id, evidence_id, run_id, source_row, subscriber, private_ip, public_ip,
              public_port, destination_ip, destination_port, started_at, ended_at, upload_bytes,
              download_bytes, imei, imsi, cell_id, warnings, source_values, source_place)
      ON app.ipdr_records TO @APP_ROLE@;
GRANT SELECT,
      INSERT (case_id, evidence_id, run_id, source_row, phone, subscriber_name,
              father_or_spouse_name, date_of_birth, address, id_type, id_number, alternate_phone,
              email, sim_number, imei, activated_at, operator, circle, point_of_sale, warnings,
              source_values, source_place)
      ON app.caf_records TO @APP_ROLE@;
GRANT SELECT,
      INSERT (case_id, evidence_id, run_id, source_row, account_number, holder_name,
              transaction_at, has_time, value_date, description, reference, counterparty_account,
              counterparty_name, debit_paise, credit_paise, balance_paise, channel, warnings,
              source_values, source_place)
      ON app.bank_records TO @APP_ROLE@;
