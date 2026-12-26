-- Conversations with the assistant (FR-11.1 to 11.3), the officer's view of a
-- case's history (FR-2.3) and corrections of a case's description.
--
-- To undo: a later migration drops message_feedback, messages and conversations,
-- in this order. That deletes the stored conversations, so back up first.

CREATE TABLE app.conversations (
    id           uuid PRIMARY KEY DEFAULT uuidv7(),
    case_id      uuid NOT NULL REFERENCES app.cases (id),
    created_by   uuid NOT NULL REFERENCES app.users (id),
    title        text NOT NULL CHECK (length(title) BETWEEN 1 AND 120),
    created_at   timestamptz NOT NULL DEFAULT now(),
    archived_at  timestamptz,
    CONSTRAINT conversations_case_id_key UNIQUE (case_id, id)
);

-- One question with the answer that was given. Never changed afterwards: it shows
-- what an officer was told, even if the evidence was replaced since.
CREATE TABLE app.messages (
    id               uuid PRIMARY KEY DEFAULT uuidv7(),
    case_id          uuid NOT NULL,
    conversation_id  uuid NOT NULL,
    position         integer NOT NULL CHECK (position > 0),
    -- The same id is in every audit event of this question.
    question_id      uuid NOT NULL UNIQUE,
    asked_by         uuid NOT NULL REFERENCES app.users (id),
    asked_at         timestamptz NOT NULL DEFAULT now(),
    question         text NOT NULL CHECK (length(question) BETWEEN 1 AND 1000),
    language         text NOT NULL CHECK (language IN ('en', 'ta')),
    -- The checked search, which the next question may change in part.
    search           jsonb CHECK (jsonb_typeof(search) = 'object'),
    response         jsonb NOT NULL CHECK (jsonb_typeof(response) = 'object'),
    run_ids          uuid[] NOT NULL DEFAULT '{}',
    CONSTRAINT messages_case_id_key UNIQUE (case_id, id),
    CONSTRAINT messages_position_key UNIQUE (conversation_id, position),
    FOREIGN KEY (case_id, conversation_id) REFERENCES app.conversations (case_id, id)
);

-- What an officer thinks of an answer. It changes neither evidence nor model.
CREATE TABLE app.message_feedback (
    id          uuid PRIMARY KEY DEFAULT uuidv7(),
    case_id     uuid NOT NULL,
    message_id  uuid NOT NULL,
    given_by    uuid NOT NULL REFERENCES app.users (id),
    given_at    timestamptz NOT NULL DEFAULT now(),
    rating      text NOT NULL
        CHECK (rating IN ('HELPFUL', 'INCORRECT', 'INCOMPLETE', 'NEEDS_REVIEW')),
    comment     text CHECK (length(comment) BETWEEN 1 AND 1000),
    FOREIGN KEY (case_id, message_id) REFERENCES app.messages (case_id, id)
);
CREATE INDEX message_feedback_message_idx ON app.message_feedback (case_id, message_id);

ALTER TABLE app.conversations ENABLE ROW LEVEL SECURITY;
CREATE POLICY conversations_select ON app.conversations FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY conversations_insert ON app.conversations FOR INSERT WITH CHECK (
    created_by = (SELECT app.current_investigator_id())
    AND case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY conversations_update ON app.conversations FOR UPDATE
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));

ALTER TABLE app.messages ENABLE ROW LEVEL SECURITY;
CREATE POLICY messages_select ON app.messages FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY messages_insert ON app.messages FOR INSERT WITH CHECK (
    asked_by = (SELECT app.current_investigator_id())
    AND case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));

ALTER TABLE app.message_feedback ENABLE ROW LEVEL SECURITY;
CREATE POLICY message_feedback_select ON app.message_feedback FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY message_feedback_insert ON app.message_feedback FOR INSERT WITH CHECK (
    given_by = (SELECT app.current_investigator_id())
    AND case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));

-- Officers may not read the audit log (FR-13.3 gives it to administrators), but
-- FR-2.3 wants the history of a case. This shows a few columns, for own cases only.
CREATE FUNCTION app.case_history(wanted uuid, page_size integer, page_start integer)
RETURNS TABLE (seq bigint, occurred_at timestamptz, actor_name text, action text,
               outcome text, target_type text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT a.seq, a.occurred_at, u.display_name, a.action, a.outcome, a.target_type
    FROM app.audit_events a LEFT JOIN app.users u ON u.id = a.actor_id
    WHERE a.case_id = wanted AND wanted IN (SELECT app.accessible_case_ids())
    ORDER BY a.seq DESC LIMIT least(greatest(page_size, 1), 500) OFFSET greatest(page_start, 0)
$$;
REVOKE ALL ON FUNCTION app.case_history(uuid, integer, integer) FROM PUBLIC;

REVOKE ALL ON app.conversations, app.messages, app.message_feedback FROM @APP_ROLE@;
GRANT EXECUTE ON FUNCTION app.case_history(uuid, integer, integer) TO @APP_ROLE@;
GRANT SELECT, INSERT (case_id, created_by, title), UPDATE (title, archived_at)
    ON app.conversations TO @APP_ROLE@;
GRANT SELECT, INSERT (case_id, conversation_id, position, question_id, asked_by, question,
                      language, search, response, run_ids) ON app.messages TO @APP_ROLE@;
GRANT SELECT, INSERT (case_id, message_id, given_by, rating, comment)
    ON app.message_feedback TO @APP_ROLE@;
GRANT UPDATE (incident_date, station, district, description) ON app.cases TO @APP_ROLE@;
