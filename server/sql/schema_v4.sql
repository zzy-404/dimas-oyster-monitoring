CREATE TABLE IF NOT EXISTS source_sync_attempts (
    attempt_id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL,
    endpoint TEXT NOT NULL CHECK (endpoint IN ('history', 'realtime', 'hosts')),
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN (
        'success', 'partial', 'failed', 'rate_limited', 'auth_failed', 'offline'
    )),
    http_status INTEGER,
    business_code INTEGER,
    fetched_count INTEGER NOT NULL CHECK (fetched_count >= 0),
    inserted_count INTEGER NOT NULL CHECK (inserted_count >= 0),
    duplicate_count INTEGER NOT NULL CHECK (duplicate_count >= 0),
    rejected_count INTEGER NOT NULL CHECK (rejected_count >= 0),
    error_category TEXT
);

CREATE TABLE IF NOT EXISTS source_status (
    source_id TEXT PRIMARY KEY,
    host_id INTEGER NOT NULL,
    device_name TEXT,
    platform_status TEXT,
    sync_status TEXT NOT NULL CHECK (sync_status IN (
        'unknown', 'ok', 'failed', 'rate_limited', 'auth_failed'
    )),
    last_error_category TEXT,
    last_attempt_at TEXT NOT NULL,
    last_success_at TEXT,
    last_observed_at TEXT,
    consecutive_failures INTEGER NOT NULL CHECK (consecutive_failures >= 0),
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sync_attempt_source_started
    ON source_sync_attempts(source_id, started_at);

PRAGMA user_version = 4;
