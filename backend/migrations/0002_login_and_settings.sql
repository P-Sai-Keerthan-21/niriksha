-- Login (FR-1.1, FR-1.2, FR-1.4) and administrator-managed settings.

-- Separate from app.users, so reading a user's name never reads a hash.
CREATE TABLE app.user_credentials (
    user_id         uuid PRIMARY KEY REFERENCES app.users (id),
    password_hash   text NOT NULL CHECK (password_hash LIKE '$argon2id$%'),
    -- Set when an administrator chose the password; the user must replace it.
    must_change     boolean NOT NULL,
    failed_attempts integer NOT NULL DEFAULT 0 CHECK (failed_attempts >= 0),
    locked_until    timestamptz,
    changed_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE app.settings (
    key        text PRIMARY KEY CHECK (key ~ '^[a-z][a-z_]{2,49}$'),
    value      integer NOT NULL,
    updated_by uuid REFERENCES app.users (id),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (key <> 'idle_lock_minutes' OR value BETWEEN 1 AND 480)
);
INSERT INTO app.settings (key, value) VALUES ('idle_lock_minutes', 30);

-- Names and roles are readable without a user, because login has to look one up.
-- Only an administrator can add or change users.
ALTER TABLE app.users ENABLE ROW LEVEL SECURITY;
CREATE POLICY users_select ON app.users FOR SELECT USING (true);
CREATE POLICY users_insert ON app.users FOR INSERT WITH CHECK ((SELECT app.is_administrator()));
CREATE POLICY users_update ON app.users FOR UPDATE USING ((SELECT app.is_administrator()));

-- A hash is visible for the one account being logged in to, never as a list,
-- except to an administrator, who needs the row to reset it.
ALTER TABLE app.user_credentials ENABLE ROW LEVEL SECURITY;
CREATE POLICY user_credentials_select ON app.user_credentials FOR SELECT USING (
    user_id = (SELECT app.current_user_id()) OR (SELECT app.is_administrator()));
CREATE POLICY user_credentials_insert ON app.user_credentials FOR INSERT
    WITH CHECK ((SELECT app.is_administrator()));
CREATE POLICY user_credentials_update ON app.user_credentials FOR UPDATE USING (
    user_id = (SELECT app.current_user_id()) OR (SELECT app.is_administrator()));

ALTER TABLE app.settings ENABLE ROW LEVEL SECURITY;
CREATE POLICY settings_select ON app.settings FOR SELECT USING (true);
CREATE POLICY settings_update ON app.settings FOR UPDATE
    USING ((SELECT app.is_administrator()))
    WITH CHECK (updated_by = (SELECT app.current_user_id()));

REVOKE ALL ON app.user_credentials, app.settings FROM @APP_ROLE@;
GRANT INSERT (username, display_name, role), UPDATE (is_active) ON app.users TO @APP_ROLE@;
GRANT SELECT,
      INSERT (user_id, password_hash, must_change),
      UPDATE (password_hash, must_change, failed_attempts, locked_until, changed_at)
      ON app.user_credentials TO @APP_ROLE@;
GRANT SELECT, UPDATE (value, updated_by, updated_at) ON app.settings TO @APP_ROLE@;
