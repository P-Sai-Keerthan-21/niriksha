-- Core investigation schema: identity, cases, evidence metadata, entities,
-- findings and audit. Design and ER diagram: docs/planning/DATABASE_DESIGN.md.
--
-- @APP_ROLE@ is replaced by the migration runner with the restricted API role.
-- The runner wraps this file in one transaction.
--
-- Every case-scoped table has row-level security. The API sets app.user_id for
-- one transaction at a time; with no user set, no row is visible.

-- ---------------------------------------------------------------- identity

CREATE TABLE app.users (
    id           uuid PRIMARY KEY DEFAULT uuidv7(),
    username     text NOT NULL CHECK (username ~ '^[a-z0-9][a-z0-9._-]{2,63}$'),
    display_name text NOT NULL CHECK (length(btrim(display_name)) BETWEEN 1 AND 200),
    -- FR-1.2: exactly one of two roles, so a column rather than a join table.
    role         text NOT NULL CHECK (role IN ('IO', 'ADMIN')),
    is_active    boolean NOT NULL DEFAULT true,
    created_at   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT users_username_key UNIQUE (username)
);

-- ------------------------------------------------------------------- cases

CREATE TABLE app.cases (
    id              uuid PRIMARY KEY DEFAULT uuidv7(),
    owner_id        uuid NOT NULL REFERENCES app.users (id),
    -- Not unique (OQ-7 is open). A unique rule would also tell an officer that a
    -- case they may not see already exists.
    crime_number    text NOT NULL CHECK (length(btrim(crime_number)) BETWEEN 1 AND 100),
    incident_date   date NOT NULL,
    station         text NOT NULL CHECK (length(btrim(station)) BETWEEN 1 AND 200),
    district        text NOT NULL CHECK (length(btrim(district)) BETWEEN 1 AND 200),
    description     text NOT NULL CHECK (length(description) <= 10000),
    status          text NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'CLOSED')),
    evidence_folder text CHECK (length(btrim(evidence_folder)) BETWEEN 1 AND 1000),
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX cases_owner_idx ON app.cases (owner_id, updated_at DESC);

CREATE TABLE app.case_assignments (
    id          uuid PRIMARY KEY DEFAULT uuidv7(),
    case_id     uuid NOT NULL REFERENCES app.cases (id),
    user_id     uuid NOT NULL REFERENCES app.users (id),
    assigned_by uuid NOT NULL REFERENCES app.users (id),
    assigned_at timestamptz NOT NULL DEFAULT now(),
    revoked_at  timestamptz,
    revoked_by  uuid REFERENCES app.users (id),
    CHECK ((revoked_at IS NULL) = (revoked_by IS NULL))
);
-- Revoked rows stay as history; only one assignment per officer can be active.
CREATE UNIQUE INDEX case_assignments_active_key
    ON app.case_assignments (case_id, user_id) WHERE revoked_at IS NULL;
CREATE INDEX case_assignments_user_idx
    ON app.case_assignments (user_id) WHERE revoked_at IS NULL;

-- ---------------------------------------------------------------- evidence

CREATE TABLE app.evidence (
    id                 uuid PRIMARY KEY DEFAULT uuidv7(),
    case_id            uuid NOT NULL REFERENCES app.cases (id),
    original_filename  text NOT NULL CHECK (length(original_filename) BETWEEN 1 AND 255),
    -- Relative to cases.evidence_folder, with forward slashes.
    relative_path      text NOT NULL CHECK (
        length(relative_path) BETWEEN 1 AND 1000
        AND relative_path !~ '(^/|^[A-Za-z]:|\\|(^|/)\.\.(/|$))'
    ),
    file_format        text NOT NULL CHECK (file_format ~ '^[A-Z0-9]{1,10}$'),
    size_bytes         bigint NOT NULL CHECK (size_bytes >= 0),
    sha256             text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    category           text NOT NULL
        CHECK (category IN ('CDR', 'IPDR', 'CAF', 'BANK_STATEMENT', 'OTHER')),
    source_modified_at timestamptz,
    provenance_note    text CHECK (length(provenance_note) <= 2000),
    ingested_at        timestamptz NOT NULL DEFAULT now(),
    ingested_by        uuid NOT NULL REFERENCES app.users (id),
    processing_status  text NOT NULL DEFAULT 'REGISTERED' CHECK (processing_status IN
        ('REGISTERED', 'CONFIRMED', 'PROCESSING', 'PROCESSED', 'FAILED', 'NEEDS_OCR', 'UNSUPPORTED')),
    -- A changed file has a new hash and becomes a new row; the old one stays.
    CONSTRAINT evidence_case_path_hash_key UNIQUE (case_id, relative_path, sha256),
    -- Target for composite foreign keys, so child rows cannot cross cases.
    CONSTRAINT evidence_case_id_key UNIQUE (case_id, id)
);

-- ---------------------------------------------------------------- entities

-- One row per normalised identity, shared by all cases. It holds nothing but
-- the identity: a first-seen date or a note would disclose other cases.
CREATE TABLE app.entities (
    -- Derived from type and value (UUIDv5), so adding an entity that already
    -- exists elsewhere needs no lookup and reveals nothing.
    id               uuid PRIMARY KEY,
    entity_type      text NOT NULL CHECK (entity_type IN
        ('PERSON', 'PHONE', 'EMAIL', 'IP_ADDRESS', 'BANK_ACCOUNT', 'DEVICE', 'DOMAIN')),
    normalized_value text NOT NULL CHECK (length(normalized_value) BETWEEN 1 AND 500),
    CONSTRAINT entities_type_value_key UNIQUE (entity_type, normalized_value),
    CONSTRAINT entities_id_type_key UNIQUE (id, entity_type)
);

CREATE TABLE app.entity_occurrences (
    id                uuid PRIMARY KEY DEFAULT uuidv7(),
    entity_id         uuid NOT NULL,
    entity_type       text NOT NULL,
    case_id           uuid NOT NULL,
    evidence_id       uuid NOT NULL,
    source_reference  text NOT NULL CHECK (length(btrim(source_reference)) BETWEEN 1 AND 200),
    observed_value    text NOT NULL CHECK (length(observed_value) BETWEEN 1 AND 500),
    occurred_at       timestamptz,
    extraction_method text NOT NULL CHECK (extraction_method IN ('MANUAL', 'PARSER', 'OCR')),
    extractor_version text CHECK (length(extractor_version) BETWEEN 1 AND 100),
    recorded_at       timestamptz NOT NULL DEFAULT now(),
    recorded_by       uuid NOT NULL REFERENCES app.users (id),
    FOREIGN KEY (entity_id, entity_type) REFERENCES app.entities (id, entity_type),
    FOREIGN KEY (case_id, evidence_id) REFERENCES app.evidence (case_id, id),
    CHECK (extraction_method = 'MANUAL' OR extractor_version IS NOT NULL),
    CONSTRAINT entity_occurrences_source_key UNIQUE (evidence_id, source_reference, entity_id)
);
CREATE INDEX entity_occurrences_entity_idx ON app.entity_occurrences (entity_id, case_id);
CREATE INDEX entity_occurrences_case_idx ON app.entity_occurrences (case_id, evidence_id);

-- ---------------------------------------------------------------- findings

CREATE TABLE app.findings (
    id            uuid PRIMARY KEY DEFAULT uuidv7(),
    case_id       uuid NOT NULL REFERENCES app.cases (id),
    finding_type  text NOT NULL CHECK (finding_type ~ '^[A-Z][A-Z0-9_]{2,49}$'),
    description   text NOT NULL CHECK (length(btrim(description)) BETWEEN 1 AND 10000),
    origin        text NOT NULL CHECK (origin IN ('AI', 'INVESTIGATOR')),
    model_version text CHECK (length(model_version) BETWEEN 1 AND 200),
    confidence    numeric(4, 3) CHECK (confidence BETWEEN 0 AND 1),
    status        text NOT NULL CHECK (status IN
        ('AI_GENERATED', 'INVESTIGATOR_REVIEWED', 'VERIFIED', 'REJECTED', 'SUPERSEDED')),
    superseded_by uuid,
    created_by    uuid NOT NULL REFERENCES app.users (id),
    created_at    timestamptz NOT NULL DEFAULT now(),
    reviewed_by   uuid REFERENCES app.users (id),
    reviewed_at   timestamptz,
    updated_at    timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT findings_case_id_key UNIQUE (case_id, id),
    FOREIGN KEY (case_id, superseded_by) REFERENCES app.findings (case_id, id),
    CHECK ((origin = 'AI') = (model_version IS NOT NULL)),
    CHECK ((status = 'SUPERSEDED') = (superseded_by IS NOT NULL)),
    CHECK (superseded_by <> id),
    CHECK ((reviewed_by IS NULL) = (reviewed_at IS NULL)),
    CHECK ((status = 'AI_GENERATED') = (reviewed_by IS NULL))
);
CREATE INDEX findings_case_status_idx ON app.findings (case_id, status);

-- Which evidence rows support a finding. A table, not a JSON list, so that every
-- reference is checked by the database. Its natural key is its whole content.
CREATE TABLE app.finding_sources (
    finding_id       uuid NOT NULL,
    case_id          uuid NOT NULL,
    evidence_id      uuid NOT NULL,
    source_reference text NOT NULL CHECK (length(btrim(source_reference)) BETWEEN 1 AND 200),
    PRIMARY KEY (finding_id, evidence_id, source_reference),
    FOREIGN KEY (case_id, finding_id) REFERENCES app.findings (case_id, id),
    FOREIGN KEY (case_id, evidence_id) REFERENCES app.evidence (case_id, id)
);
CREATE INDEX finding_sources_evidence_idx ON app.finding_sources (case_id, evidence_id);

-- ------------------------------------------------------------------- audit

CREATE TABLE app.audit_events (
    -- A gapless sequence, not a UUID: the hash chain needs one defined order.
    seq           bigint PRIMARY KEY,
    occurred_at   timestamptz NOT NULL,
    actor_id      uuid REFERENCES app.users (id),
    computer_name text NOT NULL CHECK (length(computer_name) BETWEEN 1 AND 255),
    action        text NOT NULL CHECK (action ~ '^[A-Z][A-Z_]{2,49}$'),
    outcome       text NOT NULL CHECK (outcome IN ('SUCCESS', 'DENIED', 'FAILED')),
    case_id       uuid REFERENCES app.cases (id),
    target_type   text CHECK (target_type ~ '^[a-z][a-z_]{2,49}$'),
    -- No foreign key: a denied request may name something that does not exist.
    target_id     uuid,
    metadata      jsonb NOT NULL DEFAULT '{}'
        CHECK (jsonb_typeof(metadata) = 'object' AND length(metadata::text) <= 2000),
    prev_hash     text NOT NULL,
    entry_hash    text NOT NULL,
    CHECK (target_id IS NULL OR target_type IS NOT NULL)
);
CREATE INDEX audit_events_case_idx ON app.audit_events (case_id, seq);
CREATE INDEX audit_events_actor_idx ON app.audit_events (actor_id, seq);

-- --------------------------------------------------- who is asking, and what for
--
-- SECURITY DEFINER lets these read users and assignments without the caller
-- needing access, and avoids policies that refer to each other in a loop. Each
-- takes no argument, so a caller learns only about its own session's user.

CREATE FUNCTION app.current_user_id() RETURNS uuid
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp
RETURN nullif(current_setting('app.user_id', true), '')::uuid;

CREATE FUNCTION app.current_investigator_id() RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$ SELECT id FROM app.users WHERE id = app.current_user_id() AND role = 'IO' AND is_active $$;

CREATE FUNCTION app.is_administrator() RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$ SELECT EXISTS (SELECT FROM app.users
                     WHERE id = app.current_user_id() AND role = 'ADMIN' AND is_active) $$;

CREATE FUNCTION app.accessible_case_ids() RETURNS SETOF uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT id FROM app.cases WHERE owner_id = app.current_investigator_id()
    UNION
    SELECT case_id FROM app.case_assignments
    WHERE user_id = app.current_investigator_id() AND revoked_at IS NULL
$$;

CREATE FUNCTION app.is_active_investigator(candidate uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp
AS $$ SELECT EXISTS (SELECT FROM app.users WHERE id = candidate AND role = 'IO' AND is_active) $$;

-- Lets the API refuse to start against a database that was not migrated.
CREATE FUNCTION app.schema_version() RETURNS integer
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$ SELECT coalesce(max(version), 0) FROM migration.history $$;

-- ---------------------------------------------------------------- triggers

CREATE FUNCTION app.cases_before_update() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    -- FR-2.2: exactly one folder per case, chosen once.
    IF OLD.evidence_folder IS NOT NULL
       AND NEW.evidence_folder IS DISTINCT FROM OLD.evidence_folder THEN
        RAISE EXCEPTION 'evidence folder is already set' USING ERRCODE = 'check_violation';
    END IF;
    NEW.updated_at := now();
    RETURN NEW;
END $$;
CREATE TRIGGER cases_before_update BEFORE UPDATE ON app.cases
    FOR EACH ROW EXECUTE FUNCTION app.cases_before_update();

CREATE FUNCTION app.findings_before_insert() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    -- The starting status follows from the origin; the caller cannot choose it.
    IF NEW.origin = 'AI' THEN
        NEW.status := 'AI_GENERATED';
        NEW.reviewed_by := NULL;
        NEW.reviewed_at := NULL;
    ELSE
        NEW.status := 'INVESTIGATOR_REVIEWED';
        NEW.reviewed_by := NEW.created_by;
        NEW.reviewed_at := now();
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER findings_before_insert BEFORE INSERT ON app.findings
    FOR EACH ROW EXECUTE FUNCTION app.findings_before_insert();

CREATE FUNCTION app.findings_before_update() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF (OLD.status, NEW.status) NOT IN (
        ('AI_GENERATED', 'INVESTIGATOR_REVIEWED'),
        ('AI_GENERATED', 'REJECTED'),
        ('AI_GENERATED', 'SUPERSEDED'),
        ('INVESTIGATOR_REVIEWED', 'VERIFIED'),
        ('INVESTIGATOR_REVIEWED', 'REJECTED'),
        ('INVESTIGATOR_REVIEWED', 'SUPERSEDED'),
        ('VERIFIED', 'SUPERSEDED')
    ) THEN
        RAISE EXCEPTION 'finding status transition is not allowed' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.status = 'VERIFIED' AND NOT EXISTS (
        SELECT FROM app.finding_sources WHERE finding_id = NEW.id
    ) THEN
        RAISE EXCEPTION 'a finding without sources cannot be verified'
            USING ERRCODE = 'check_violation';
    END IF;
    -- Always the person making this change, never a value from the caller.
    NEW.reviewed_by := app.current_investigator_id();
    NEW.reviewed_at := now();
    NEW.updated_at := now();
    RETURN NEW;
END $$;
CREATE TRIGGER findings_before_update BEFORE UPDATE ON app.findings
    FOR EACH ROW EXECUTE FUNCTION app.findings_before_update();

CREATE FUNCTION app.finding_sources_before_insert() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    -- The basis of a finding cannot be changed after it was decided.
    IF NOT EXISTS (
        SELECT FROM app.findings
        WHERE id = NEW.finding_id AND status IN ('AI_GENERATED', 'INVESTIGATOR_REVIEWED')
    ) THEN
        RAISE EXCEPTION 'sources can only be added to an undecided finding'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER finding_sources_before_insert BEFORE INSERT ON app.finding_sources
    FOR EACH ROW EXECUTE FUNCTION app.finding_sources_before_insert();

CREATE FUNCTION app.audit_entry_hash(e app.audit_events) RETURNS text
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp
AS $$
    SELECT encode(sha256(convert_to(jsonb_build_array(
        e.seq, to_char(e.occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'),
        e.actor_id, e.computer_name, e.action, e.outcome, e.case_id,
        e.target_type, e.target_id, e.metadata, e.prev_hash
    )::text, 'UTF8')), 'hex')
$$;

CREATE FUNCTION app.audit_events_seal() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    last_seq  bigint;
    last_hash text;
BEGIN
    -- One writer at a time until commit, so two entries never share a parent.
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
CREATE TRIGGER audit_events_seal BEFORE INSERT ON app.audit_events
    FOR EACH ROW EXECUTE FUNCTION app.audit_events_seal();

-- A second barrier behind the missing privileges. It also stops the owner from
-- editing by accident, though the owner could disable it.
CREATE FUNCTION app.audit_events_refuse_change() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    RAISE EXCEPTION 'audit events are append-only' USING ERRCODE = 'insufficient_privilege';
END $$;
CREATE TRIGGER audit_events_refuse_change BEFORE UPDATE OR DELETE OR TRUNCATE ON app.audit_events
    FOR EACH STATEMENT EXECUTE FUNCTION app.audit_events_refuse_change();

-- ------------------------------------------------------ row-level security
--
-- "(SELECT f())" and "ARRAY(SELECT ...)" make PostgreSQL evaluate the check once
-- per query instead of once per row.

ALTER TABLE app.cases ENABLE ROW LEVEL SECURITY;
CREATE POLICY cases_select ON app.cases FOR SELECT USING (
    owner_id = (SELECT app.current_investigator_id())
    OR id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY cases_insert ON app.cases FOR INSERT
    WITH CHECK (owner_id = (SELECT app.current_investigator_id()));
CREATE POLICY cases_update ON app.cases FOR UPDATE
    USING (owner_id = (SELECT app.current_investigator_id()));

ALTER TABLE app.case_assignments ENABLE ROW LEVEL SECURITY;
CREATE POLICY case_assignments_select ON app.case_assignments FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY case_assignments_insert ON app.case_assignments FOR INSERT WITH CHECK (
    assigned_by = (SELECT app.current_investigator_id())
    AND app.is_active_investigator(user_id)
    AND case_id IN (SELECT id FROM app.cases WHERE owner_id = app.current_investigator_id()));
CREATE POLICY case_assignments_update ON app.case_assignments FOR UPDATE
    USING (revoked_at IS NULL
           AND case_id IN (SELECT id FROM app.cases WHERE owner_id = app.current_investigator_id()))
    WITH CHECK (revoked_by = (SELECT app.current_investigator_id()));

ALTER TABLE app.evidence ENABLE ROW LEVEL SECURITY;
CREATE POLICY evidence_select ON app.evidence FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY evidence_insert ON app.evidence FOR INSERT WITH CHECK (
    ingested_by = (SELECT app.current_investigator_id())
    AND case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY evidence_update ON app.evidence FOR UPDATE
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));

ALTER TABLE app.entity_occurrences ENABLE ROW LEVEL SECURITY;
CREATE POLICY entity_occurrences_select ON app.entity_occurrences FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY entity_occurrences_insert ON app.entity_occurrences FOR INSERT WITH CHECK (
    recorded_by = (SELECT app.current_investigator_id())
    AND case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));

-- An entity is visible only through an occurrence the user may already see.
ALTER TABLE app.entities ENABLE ROW LEVEL SECURITY;
CREATE POLICY entities_select ON app.entities FOR SELECT USING (
    EXISTS (SELECT FROM app.entity_occurrences o WHERE o.entity_id = entities.id));
CREATE POLICY entities_insert ON app.entities FOR INSERT
    WITH CHECK ((SELECT app.current_investigator_id()) IS NOT NULL);

ALTER TABLE app.findings ENABLE ROW LEVEL SECURITY;
CREATE POLICY findings_select ON app.findings FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY findings_insert ON app.findings FOR INSERT WITH CHECK (
    created_by = (SELECT app.current_investigator_id())
    AND case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY findings_update ON app.findings FOR UPDATE
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));

ALTER TABLE app.finding_sources ENABLE ROW LEVEL SECURITY;
CREATE POLICY finding_sources_select ON app.finding_sources FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY finding_sources_insert ON app.finding_sources FOR INSERT
    WITH CHECK (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));

-- FR-13.3: administrators read the audit log. Anyone may add to it, but only
-- about a case they can access.
ALTER TABLE app.audit_events ENABLE ROW LEVEL SECURITY;
CREATE POLICY audit_events_select ON app.audit_events FOR SELECT
    USING ((SELECT app.is_administrator()));
CREATE POLICY audit_events_insert ON app.audit_events FOR INSERT WITH CHECK (
    case_id IS NULL OR case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));

-- -------------------------------------------------------------- permissions
--
-- Start from nothing, then grant what an implemented operation needs. Columns
-- that are not listed cannot be written by the API at all. Nothing grants DELETE.

REVOKE ALL ON ALL TABLES IN SCHEMA app FROM @APP_ROLE@;

GRANT SELECT ON app.users, app.cases, app.case_assignments, app.evidence, app.entities,
    app.entity_occurrences, app.findings, app.finding_sources, app.audit_events TO @APP_ROLE@;

GRANT INSERT (owner_id, crime_number, incident_date, station, district, description),
      UPDATE (status, evidence_folder) ON app.cases TO @APP_ROLE@;
GRANT INSERT (case_id, user_id, assigned_by),
      UPDATE (revoked_at, revoked_by) ON app.case_assignments TO @APP_ROLE@;
GRANT INSERT (case_id, original_filename, relative_path, file_format, size_bytes, sha256,
              category, source_modified_at, provenance_note, ingested_by),
      UPDATE (processing_status, category) ON app.evidence TO @APP_ROLE@;
GRANT INSERT ON app.entities TO @APP_ROLE@;
GRANT INSERT (entity_id, entity_type, case_id, evidence_id, source_reference, observed_value,
              occurred_at, extraction_method, extractor_version, recorded_by)
      ON app.entity_occurrences TO @APP_ROLE@;
GRANT INSERT (case_id, finding_type, description, origin, model_version, confidence, created_by),
      UPDATE (status, superseded_by) ON app.findings TO @APP_ROLE@;
GRANT INSERT ON app.finding_sources TO @APP_ROLE@;
GRANT INSERT (computer_name, action, outcome, case_id, target_type, target_id, metadata)
      ON app.audit_events TO @APP_ROLE@;

GRANT EXECUTE ON FUNCTION app.current_user_id(), app.current_investigator_id(),
    app.is_administrator(), app.accessible_case_ids(), app.is_active_investigator(uuid),
    app.schema_version() TO @APP_ROLE@;
