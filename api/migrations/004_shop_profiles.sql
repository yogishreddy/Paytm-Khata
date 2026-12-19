-- Public directory profiles are opt-in and contain only owner-approved fields.
CREATE TABLE shop_profiles (
  shop_id       INTEGER PRIMARY KEY REFERENCES shops(id) ON DELETE CASCADE,
  slug          TEXT NOT NULL UNIQUE,
  display_name  TEXT NOT NULL,
  description   TEXT NOT NULL DEFAULT '',
  address       TEXT NOT NULL DEFAULT '',
  public_phone  TEXT,
  published     BOOLEAN NOT NULL DEFAULT false,
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX shop_profiles_published_idx ON shop_profiles(published, display_name);
