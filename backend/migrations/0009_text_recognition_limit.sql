-- On an invented scanned statement, wrong texts had a confidence of up to 94.8 percent.
-- A higher limit sends them to the officer. A limit that an administrator chose stays.
--
-- To undo: a later migration sets the value back to 90.

UPDATE app.settings SET value = 95 WHERE key = 'ocr_min_confidence' AND updated_by IS NULL;
