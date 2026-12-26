-- The model that the administrator selected (FR-15.1, FR-15.9). NULL: the default of models.json.
ALTER TABLE app.settings ADD COLUMN text_value text
    CHECK (text_value IS NULL OR text_value ~ '^[a-z0-9][a-z0-9.-]{0,39}$');
INSERT INTO app.settings (key, value) VALUES ('assistant_model', 0);

GRANT UPDATE (text_value) ON app.settings TO @APP_ROLE@;
