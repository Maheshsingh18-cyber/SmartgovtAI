-- ============================================================
--  SmartGov AI  –  Production Database Schema  (v2)
--  Run once:  psql -U postgres -f database.sql
-- ============================================================

CREATE DATABASE smartgov_ai;
\c smartgov_ai;

-- ── Complaints ────────────────────────────────────────────────
CREATE TABLE complaints (
    id                 SERIAL PRIMARY KEY,
    citizen_id         VARCHAR(50)  NOT NULL,
    text               TEXT         NOT NULL,
    language           VARCHAR(10)  DEFAULT 'en',
    predicted_category VARCHAR(50),
    department         VARCHAR(50),
    priority_level     VARCHAR(20)  DEFAULT 'low',
    urgency_score      FLOAT        DEFAULT 0.0,
    status             VARCHAR(20)  DEFAULT 'pending',
    -- Store timestamps; compute duration in queries (more flexible than INTEGER hours)
    resolved_at        TIMESTAMP,
    created_at         TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    updated_at         TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

-- Trigger: keep updated_at current automatically
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER complaints_updated_at
BEFORE UPDATE ON complaints
FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- Indexes (analytics query filters/groups on all of these)
CREATE INDEX idx_complaints_dept       ON complaints(department);
CREATE INDEX idx_complaints_status     ON complaints(status);
CREATE INDEX idx_complaints_created    ON complaints(created_at);       -- ← was missing
CREATE INDEX idx_complaints_priority   ON complaints(priority_level);
CREATE INDEX idx_complaints_citizen    ON complaints(citizen_id);

-- ── Documents ─────────────────────────────────────────────────
CREATE TABLE documents (
    id                SERIAL PRIMARY KEY,
    complaint_id      INTEGER REFERENCES complaints(id) ON DELETE CASCADE,
    file_path         VARCHAR(512),
    extracted_text    TEXT,
    is_authentic      BOOLEAN,
    confidence_score  FLOAT,
    verification_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_documents_complaint ON documents(complaint_id);

-- ── Queue Data ────────────────────────────────────────────────
CREATE TABLE queue_data (
    id                  SERIAL PRIMARY KEY,
    location_id         VARCHAR(50),
    location_name       VARCHAR(100),
    people_count        INTEGER,
    crowd_level         VARCHAR(20),          -- stored consistently now
    estimated_wait_time INTEGER,              -- minutes
    recorded_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_queue_location    ON queue_data(location_id);
CREATE INDEX idx_queue_recorded_at ON queue_data(recorded_at);  -- ← was missing

-- ── Seed: 5 baseline complaints (real data goes in via seed_data.py) ──
INSERT INTO complaints (citizen_id, text, language, department, priority_level) VALUES
('C001', 'पानी की सप्लाई 3 दिन से बंद है, बच्चे बीमार हो रहे हैं', 'hi', 'water_supply', 'high'),
('C002', 'बिजली 12 घंटे से चली हुई है, ट्रांसफॉर्मर खराब',          'hi', 'electricity',  'high'),
('C003', 'गली में कचरा फैला हुआ है, बदबू आ रही है',                  'hi', 'sanitation',   'medium'),
('C004', 'सड़क पर गड्ढे हैं, एक्सीडेंट हो गया',                     'hi', 'roads',        'high'),
('C005', 'Street light not working since 2 days',                     'en', 'electricity',  'low');
