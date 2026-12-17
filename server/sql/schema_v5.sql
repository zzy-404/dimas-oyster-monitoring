CREATE TABLE IF NOT EXISTS experiment_events (
    event_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    tank_id TEXT NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN (
        'feeding', 'partial_water_change', 'freshwater_addition',
        'aerator_state_change', 'chiller_state_change', 'filter_maintenance',
        'sensor_maintenance', 'oyster_handling', 'other'
    )),
    phase TEXT NOT NULL CHECK (phase IN ('pre', 'during', 'recovery')),
    visible_to_agents INTEGER NOT NULL CHECK (visible_to_agents IN (0, 1)),
    event_start TEXT NOT NULL,
    event_end TEXT,
    note TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_run_start
    ON experiment_events(run_id, tank_id, event_start);

CREATE TABLE IF NOT EXISTS analysis_runs (
    analysis_id TEXT PRIMARY KEY,
    window_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    tank_id TEXT NOT NULL,
    data_source TEXT NOT NULL CHECK (data_source IN ('live', 'replay')),
    workflow_version TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN (
        'running', 'succeeded', 'failed', 'invalid'
    )),
    started_at TEXT NOT NULL,
    finished_at TEXT,
    latency_ms INTEGER CHECK (latency_ms IS NULL OR latency_ms >= 0),
    request_sha256 TEXT NOT NULL,
    result_json TEXT,
    error_category TEXT
);

CREATE INDEX IF NOT EXISTS idx_analysis_run_started
    ON analysis_runs(run_id, tank_id, started_at);

CREATE INDEX IF NOT EXISTS idx_analysis_window_workflow
    ON analysis_runs(window_id, workflow_version, status);

CREATE TABLE IF NOT EXISTS alerts (
    alert_id TEXT PRIMARY KEY,
    analysis_id TEXT NOT NULL REFERENCES analysis_runs(analysis_id) ON DELETE CASCADE,
    window_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    tank_id TEXT NOT NULL,
    risk_type TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('open', 'acknowledged')),
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL,
    acknowledged_at TEXT,
    UNIQUE (analysis_id, risk_type)
);

CREATE INDEX IF NOT EXISTS idx_alerts_run_status
    ON alerts(run_id, tank_id, status, created_at);

CREATE TABLE IF NOT EXISTS review_tasks (
    task_id TEXT PRIMARY KEY,
    analysis_id TEXT NOT NULL REFERENCES analysis_runs(analysis_id) ON DELETE CASCADE,
    window_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    tank_id TEXT NOT NULL,
    task_type TEXT NOT NULL CHECK (task_type IN ('human_review', 'memory_candidate')),
    status TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'rejected')),
    title TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    resolved_at TEXT,
    resolution_note TEXT,
    UNIQUE (analysis_id, task_type)
);

CREATE INDEX IF NOT EXISTS idx_review_tasks_run_status
    ON review_tasks(run_id, tank_id, status, created_at);

PRAGMA user_version = 5;
