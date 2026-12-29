-- First schema for the claude-clock Worker (design section 5.3 and 6.4).
-- Applied with: npx wrangler d1 migrations apply claude-clock --remote (at deploy, not before).

-- The latest snapshot each Mac sent. One row per Mac; each ingest replaces it.
-- ts is Unix seconds from the Mac; body is the snapshot JSON as sent.
CREATE TABLE IF NOT EXISTS snapshots (
  host TEXT PRIMARY KEY,
  ts INTEGER,
  body TEXT
);

-- The one config document (frames, thresholds, icons, stale timeout). Only row id 1 exists.
CREATE TABLE IF NOT EXISTS config (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  body TEXT
);

-- One-off messages shown as the first frame of each poll until expires_at (Unix seconds).
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY,
  text TEXT,
  icon TEXT,
  expires_at INTEGER
);
