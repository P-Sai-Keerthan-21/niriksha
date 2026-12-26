-- Text read from scanned pages (FR-6.2 to 6.5). It is a processed extract, kept apart from
-- the evidence file, which is never changed.
--
-- To undo: a later migration drops the function and app.ocr_pages, and deletes the setting.

CREATE TABLE app.ocr_pages (
    case_id       uuid NOT NULL,
    evidence_id   uuid NOT NULL,
    page          integer NOT NULL CHECK (page BETWEEN 1 AND 5000),
    page_count    integer NOT NULL CHECK (page_count BETWEEN 1 AND 5000),
    status        text NOT NULL CHECK (status IN ('READ', 'FAILED')),
    engine        text NOT NULL CHECK (engine ~ '^[A-Z][A-Z0-9_]{2,49}$'),
    -- Percent: how sure the recognition was, on average. Not a proof that the text is right.
    confidence    numeric(5, 2) CHECK (confidence BETWEEN 0 AND 100),
    threshold     integer NOT NULL CHECK (threshold BETWEEN 0 AND 100),
    -- One entry for each piece of text: line, left, right, text, confidence, corrected.
    pieces        jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(pieces) = 'array'),
    needs_review  boolean NOT NULL,
    read_by       uuid NOT NULL REFERENCES app.users (id),
    read_at       timestamptz NOT NULL DEFAULT now(),
    reviewed_by   uuid REFERENCES app.users (id),
    reviewed_at   timestamptz,
    PRIMARY KEY (evidence_id, page),
    FOREIGN KEY (case_id, evidence_id) REFERENCES app.evidence (case_id, id),
    CHECK (page <= page_count),
    CHECK ((reviewed_by IS NULL) = (reviewed_at IS NULL)),
    CHECK ((status = 'READ') = (confidence IS NOT NULL)),
    CHECK (status = 'READ' OR needs_review)
);

-- Text that was used for an import cannot change afterwards, or a reference to it would lie.
CREATE FUNCTION app.ocr_pages_before_update() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF EXISTS (SELECT FROM app.evidence e WHERE e.id = OLD.evidence_id
               AND e.processing_status <> 'NEEDS_OCR') THEN
        RAISE EXCEPTION 'the text of this file is already in use' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.reviewed_at IS NOT NULL THEN
        NEW.reviewed_by := app.current_investigator_id();
        NEW.reviewed_at := now();
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER ocr_pages_before_update BEFORE UPDATE ON app.ocr_pages
    FOR EACH ROW EXECUTE FUNCTION app.ocr_pages_before_update();

ALTER TABLE app.ocr_pages ENABLE ROW LEVEL SECURITY;
CREATE POLICY ocr_pages_select ON app.ocr_pages FOR SELECT
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));
CREATE POLICY ocr_pages_insert ON app.ocr_pages FOR INSERT WITH CHECK (
    case_id = ANY (ARRAY(SELECT app.accessible_case_ids()))
    AND read_by = (SELECT app.current_investigator_id()) AND reviewed_at IS NULL);
CREATE POLICY ocr_pages_update ON app.ocr_pages FOR UPDATE
    USING (case_id = ANY (ARRAY(SELECT app.accessible_case_ids())));

REVOKE ALL ON app.ocr_pages FROM @APP_ROLE@;
GRANT SELECT,
      INSERT (case_id, evidence_id, page, page_count, status, engine, confidence, threshold,
              pieces, needs_review, read_by),
      UPDATE (page_count, status, engine, confidence, threshold, pieces, needs_review, read_at,
              reviewed_by, reviewed_at)
      ON app.ocr_pages TO @APP_ROLE@;

INSERT INTO app.settings (key, value) VALUES ('ocr_min_confidence', 90);
ALTER TABLE app.settings ADD CHECK (key <> 'ocr_min_confidence' OR value BETWEEN 50 AND 100);
