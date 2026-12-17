CREATE TABLE IF NOT EXISTS ingest_records (
    record_id TEXT PRIMARY KEY,
    schema_version TEXT NOT NULL,
    record_type TEXT NOT NULL CHECK (record_type IN ('water', 'heart')),
    run_id TEXT NOT NULL,
    tank_id TEXT NOT NULL,
    device_id TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    received_at TEXT NOT NULL,
    sequence_number INTEGER,
    content_sha256 TEXT NOT NULL,
    normalized_json TEXT NOT NULL,
    raw_payload_json TEXT NOT NULL,
    ingested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS water_observations (
    record_id TEXT PRIMARY KEY,
    temperature_c REAL,
    salinity_ppt REAL,
    ph REAL,
    dissolved_oxygen_mg_l REAL,
    dissolved_oxygen_saturation_pct REAL,
    do_probe_temperature_c REAL,
    conductivity_ms_cm REAL,
    tds_mg_l REAL,
    quality_flags_json TEXT NOT NULL,
    FOREIGN KEY (record_id) REFERENCES ingest_records(record_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS heart_observations (
    record_id TEXT NOT NULL,
    oyster_id TEXT NOT NULL CHECK (oyster_id IN ('O01', 'O02', 'O03', 'O04', 'O05', 'O06', 'O07', 'O08')),
    sensor_channel INTEGER NOT NULL CHECK (sensor_channel BETWEEN 0 AND 7),
    bpm REAL,
    signal_quality REAL,
    status TEXT NOT NULL CHECK (status IN ('valid', 'low_quality', 'missing')),
    flags_json TEXT NOT NULL,
    PRIMARY KEY (record_id, oyster_id),
    UNIQUE (record_id, sensor_channel),
    FOREIGN KEY (record_id) REFERENCES ingest_records(record_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_ingest_observed_at
    ON ingest_records(observed_at);

CREATE INDEX IF NOT EXISTS idx_ingest_run_type_observed
    ON ingest_records(run_id, record_type, observed_at);

CREATE INDEX IF NOT EXISTS idx_heart_oyster_observed
    ON heart_observations(oyster_id, record_id);
