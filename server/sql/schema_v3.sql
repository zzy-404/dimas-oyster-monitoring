CREATE TABLE IF NOT EXISTS baseline_snapshots (
    window_id TEXT PRIMARY KEY,
    schema_version TEXT NOT NULL CHECK (schema_version = 'dimas.baseline.v1'),
    policy_version TEXT NOT NULL,
    run_id TEXT NOT NULL,
    tank_id TEXT NOT NULL,
    as_of TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    snapshot_json TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    FOREIGN KEY (window_id) REFERENCES ten_minute_windows(window_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS model_inputs (
    window_id TEXT PRIMARY KEY,
    schema_version TEXT NOT NULL CHECK (schema_version = 'dimas.window.v2'),
    run_id TEXT NOT NULL,
    tank_id TEXT NOT NULL,
    window_start TEXT NOT NULL,
    window_end TEXT NOT NULL,
    data_source TEXT NOT NULL CHECK (data_source IN ('live', 'replay')),
    force_full_analysis INTEGER NOT NULL CHECK (force_full_analysis IN (0, 1)),
    baseline_policy_version TEXT NOT NULL,
    history_ready INTEGER NOT NULL CHECK (history_ready IN (0, 1)),
    baseline_ready INTEGER NOT NULL CHECK (baseline_ready IN (0, 1)),
    content_sha256 TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    FOREIGN KEY (window_id) REFERENCES ten_minute_windows(window_id) ON DELETE CASCADE,
    FOREIGN KEY (window_id) REFERENCES baseline_snapshots(window_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_baseline_run_asof
    ON baseline_snapshots(run_id, tank_id, as_of);

CREATE INDEX IF NOT EXISTS idx_model_input_run_start
    ON model_inputs(run_id, tank_id, window_start);

PRAGMA user_version = 3;
