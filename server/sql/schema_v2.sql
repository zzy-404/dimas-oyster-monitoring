CREATE TABLE IF NOT EXISTS minute_frames (
    minute_id TEXT PRIMARY KEY,
    schema_version TEXT NOT NULL CHECK (schema_version = 'dimas.minute.v1'),
    run_id TEXT NOT NULL,
    tank_id TEXT NOT NULL,
    minute_start TEXT NOT NULL,
    minute_end TEXT NOT NULL,
    finalized_at TEXT NOT NULL,
    allowed_lateness_seconds INTEGER NOT NULL CHECK (allowed_lateness_seconds >= 0),
    water_source_record_ids_json TEXT NOT NULL,
    water_source_count INTEGER NOT NULL CHECK (water_source_count >= 0),
    heart_source_record_ids_json TEXT NOT NULL,
    heart_source_count INTEGER NOT NULL CHECK (heart_source_count >= 0),
    selected_heart_record_id TEXT,
    temperature_c REAL,
    salinity_ppt REAL,
    ph REAL,
    dissolved_oxygen_mg_l REAL,
    dissolved_oxygen_saturation_pct REAL,
    do_probe_temperature_c REAL,
    conductivity_ms_cm REAL,
    tds_mg_l REAL,
    valid_heart_channel_count INTEGER NOT NULL CHECK (valid_heart_channel_count BETWEEN 0 AND 8),
    late_record_count INTEGER NOT NULL CHECK (late_record_count >= 0),
    duplicate_record_count INTEGER NOT NULL CHECK (duplicate_record_count >= 0),
    max_clock_skew_seconds REAL NOT NULL CHECK (max_clock_skew_seconds >= 0),
    flags_json TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    normalized_json TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    UNIQUE (run_id, tank_id, minute_start),
    FOREIGN KEY (selected_heart_record_id) REFERENCES ingest_records(record_id)
);

CREATE TABLE IF NOT EXISTS minute_heart_observations (
    minute_id TEXT NOT NULL,
    oyster_id TEXT NOT NULL CHECK (oyster_id IN ('O01', 'O02', 'O03', 'O04', 'O05', 'O06', 'O07', 'O08')),
    sensor_channel INTEGER NOT NULL CHECK (sensor_channel BETWEEN 0 AND 7),
    bpm REAL,
    signal_quality REAL,
    status TEXT NOT NULL CHECK (status IN ('valid', 'low_quality', 'missing')),
    flags_json TEXT NOT NULL,
    PRIMARY KEY (minute_id, oyster_id),
    UNIQUE (minute_id, sensor_channel),
    FOREIGN KEY (minute_id) REFERENCES minute_frames(minute_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ten_minute_windows (
    window_id TEXT PRIMARY KEY,
    schema_version TEXT NOT NULL CHECK (schema_version = 'dimas.aggregate.v1'),
    aggregation_version TEXT NOT NULL,
    run_id TEXT NOT NULL,
    tank_id TEXT NOT NULL,
    window_start TEXT NOT NULL,
    window_end TEXT NOT NULL,
    minute_ids_json TEXT NOT NULL,
    window_valid INTEGER NOT NULL CHECK (window_valid IN (0, 1)),
    content_sha256 TEXT NOT NULL,
    aggregate_json TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    UNIQUE (run_id, tank_id, window_start)
);

CREATE INDEX IF NOT EXISTS idx_minute_run_start
    ON minute_frames(run_id, tank_id, minute_start);

CREATE INDEX IF NOT EXISTS idx_minute_heart_oyster
    ON minute_heart_observations(oyster_id, minute_id);

CREATE INDEX IF NOT EXISTS idx_window_run_start
    ON ten_minute_windows(run_id, tank_id, window_start);

PRAGMA user_version = 2;
