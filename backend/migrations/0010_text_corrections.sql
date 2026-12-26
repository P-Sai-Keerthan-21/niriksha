-- What the machine read from a scan stays as it was read. What an officer corrects is kept
-- beside it, with name and time, so that both can be shown later (FR-6.4, FR-13.1).
--
-- To undo: a later migration drops app.ocr_corrections and restores the function of 0008.

CREATE TABLE app.ocr_corrections (
    case_id       uuid NOT NULL,
    evidence_id   uuid NOT NULL,
    page          integer NOT NULL,
    piece         integer NOT NULL CHECK (piece >= 0),  -- position in app.ocr_pages.pieces, from 0
    text          text NOT NULL CHECK (length(text) <= 500),  -- empty: there is no text there
    corrected_by  uuid NOT NULL DEFAULT app.current_investigator_id() REFERENCES app.users (id),
    corrected_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (evidence_id, page, piece),
    FOREIGN KEY (evidence_id, page) REFERENCES app.ocr_pages (evidence_id, page),
    FOREIGN KEY (case_id, evidence_id) REFERENCES app.evidence (case_id, id)
);

CREATE OR REPLACE FUNCTION app.ocr_pages_before_update() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF EXISTS (SELECT FROM app.evidence e WHERE e.id = OLD.evidence_id
               AND e.processing_status <> 'NEEDS_OCR') THEN
        RAISE EXCEPTION 'the text of this file is already in use' USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.reviewed_at IS NOT NULL THEN
        RAISE EXCEPTION 'this page was already compared' USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.status = 'READ' AND (NEW.status, NEW.pieces, NEW.confidence, NEW.threshold, NEW.engine,
                               NEW.page_count, NEW.read_at)
       IS DISTINCT FROM (OLD.status, OLD.pieces, OLD.confidence, OLD.threshold, OLD.engine,
                         OLD.page_count, OLD.read_at) THEN
        RAISE EXCEPTION 'what was read cannot be changed' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.reviewed_at IS NOT NULL THEN
        NEW.reviewed_by := app.current_investigator_id();
        NEW.reviewed_at := now();
    END IF;
    RETURN NEW;
END $$;

ALTER TABLE app.ocr_corrections ENABLE ROW LEVEL SECURITY;
CREATE POLICY ocr_corrections_select ON app.ocr_corrections FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
-- Only before the page is marked as compared, and never changed afterwards.
CREATE POLICY ocr_corrections_insert ON app.ocr_corrections FOR INSERT WITH CHECK (
    case_id = ANY (ARRAY(SELECT app.accessible_case_ids()))
    AND corrected_by = (SELECT app.current_investigator_id())
    AND EXISTS (SELECT FROM app.ocr_pages o WHERE o.evidence_id = ocr_corrections.evidence_id
                AND o.page = ocr_corrections.page AND o.status = 'READ' AND o.reviewed_at IS NULL));

REVOKE ALL ON app.ocr_corrections FROM @APP_ROLE@;
GRANT SELECT, INSERT (case_id, evidence_id, page, piece, text) ON app.ocr_corrections TO @APP_ROLE@;
