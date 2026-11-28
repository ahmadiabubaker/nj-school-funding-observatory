-- NJ School Funding Observatory -- initial schema
-- Grain and constraints are a frozen design decision; see docs/decisions.md.
-- District code format: CC-DDDD (county code 01-41, or 80 for charter pseudo-county;
-- district code 0001-9999), always zero-padded text. Never a district name.

-- ---------------------------------------------------------------------------
-- Provenance
-- ---------------------------------------------------------------------------

CREATE TABLE source_file (
    source_file_id   BIGSERIAL PRIMARY KEY,
    relative_path    TEXT NOT NULL,              -- path under data/raw/, e.g. 'state_aid/2024-25/files/FY25 GBM District Details Rev.xlsx'
    sha256            TEXT NOT NULL,
    source_label      TEXT NOT NULL CHECK (source_label IN
                        ('spr', 'enrollment', 'state_aid', 'tges', 'ear')),
    publication_label TEXT NOT NULL,             -- e.g. '2024-25', 'FY25 Rev', 'CSG 2018'
    school_year_end    SMALLINT,                  -- ending calendar year, e.g. 2025 for 2024-25; NULL if not year-scoped
    fiscal_year        SMALLINT,                  -- for aid/spending files; NULL otherwise
    edition_year       SMALLINT,                  -- for TGES guide editions; NULL otherwise
    notes              TEXT,
    recorded_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (sha256)
);

CREATE INDEX idx_source_file_label_year
    ON source_file (source_label, school_year_end, fiscal_year);

CREATE TABLE load_run (
    load_run_id      BIGSERIAL PRIMARY KEY,
    source_file_id   BIGINT NOT NULL REFERENCES source_file (source_file_id),
    script_name      TEXT NOT NULL,
    script_version   TEXT NOT NULL,              -- git short hash or semantic tag recorded at run time
    started_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at         TIMESTAMPTZ,
    status           TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'succeeded', 'failed')),
    rows_read        INTEGER,
    rows_selected    INTEGER,
    rows_rejected    INTEGER,
    rows_loaded      INTEGER,
    notes            TEXT
);

CREATE INDEX idx_load_run_source_file ON load_run (source_file_id);

-- ---------------------------------------------------------------------------
-- District identity
-- ---------------------------------------------------------------------------

CREATE TABLE district (
    district_code      TEXT PRIMARY KEY CHECK (district_code ~ '^(?:[0-3][0-9]|40|41|80)-[0-9]{4}$'),
    name                TEXT NOT NULL,
    county_code         TEXT NOT NULL,
    county_name         TEXT,
    district_type       TEXT CHECK (district_type IN
                           ('regular_operating', 'charter', 'special_services',
                            'educational_services', 'county_vocational', 'sending',
                            'state', 'other', 'unclassified')),
    type_verified       BOOLEAN NOT NULL DEFAULT FALSE,
    first_seen_source_file_id BIGINT REFERENCES source_file (source_file_id),
    notes               TEXT
);

CREATE INDEX idx_district_type ON district (district_type);

-- Documented code changes only -- no fuzzy name matching.
CREATE TABLE district_crosswalk (
    crosswalk_id     BIGSERIAL PRIMARY KEY,
    old_code         TEXT NOT NULL,
    new_code         TEXT NOT NULL REFERENCES district (district_code),
    effective_year   SMALLINT NOT NULL,          -- ending calendar year the change took effect
    source_file_id   BIGINT REFERENCES source_file (source_file_id),
    reason           TEXT NOT NULL,
    UNIQUE (old_code, new_code, effective_year)
);

-- ---------------------------------------------------------------------------
-- Enrollment (district x school year)
-- ---------------------------------------------------------------------------

CREATE TABLE enrollment (
    enrollment_id     BIGSERIAL PRIMARY KEY,
    district_code     TEXT NOT NULL REFERENCES district (district_code),
    school_year       SMALLINT NOT NULL,          -- ending calendar year
    total_enrollment  NUMERIC(10, 2) NOT NULL CHECK (total_enrollment >= 0),
    source_file_id    BIGINT NOT NULL REFERENCES source_file (source_file_id),
    load_run_id       BIGINT NOT NULL REFERENCES load_run (load_run_id),
    UNIQUE (district_code, school_year)
);

CREATE INDEX idx_enrollment_year ON enrollment (school_year);

-- ---------------------------------------------------------------------------
-- Demographics (district x school year), from SPR workbooks
-- ---------------------------------------------------------------------------

CREATE TABLE district_demographic (
    demographic_id       BIGSERIAL PRIMARY KEY,
    district_code        TEXT NOT NULL REFERENCES district (district_code),
    school_year           SMALLINT NOT NULL,
    low_income_raw        TEXT,                  -- preserve the published string ('39.8%' or '46.8')
    low_income_pct        NUMERIC(5, 2),          -- parsed, 0-100
    disability_raw        TEXT,
    disability_pct         NUMERIC(5, 2),
    english_learner_raw    TEXT,
    english_learner_pct    NUMERIC(5, 2),
    source_file_id         BIGINT NOT NULL REFERENCES source_file (source_file_id),
    load_run_id            BIGINT NOT NULL REFERENCES load_run (load_run_id),
    UNIQUE (district_code, school_year)
);

CREATE INDEX idx_demographic_year ON district_demographic (school_year);

-- ---------------------------------------------------------------------------
-- State aid (district x fiscal year x publication version x category)
-- ---------------------------------------------------------------------------

CREATE TABLE aid_category (
    category_id    SMALLSERIAL PRIMARY KEY,
    category_code  TEXT NOT NULL UNIQUE,         -- stable internal slug, e.g. 'equalization_aid'
    category_label TEXT NOT NULL                 -- published column header, kept verbatim
);

CREATE TABLE state_aid (
    state_aid_id        BIGSERIAL PRIMARY KEY,
    district_code        TEXT NOT NULL REFERENCES district (district_code),
    fiscal_year           SMALLINT NOT NULL,
    publication_version   TEXT NOT NULL,          -- e.g. 'FY25 GBM Rev', keeps distinct revisions separate
    category_id           SMALLINT NOT NULL REFERENCES aid_category (category_id),
    amount                 NUMERIC(14, 2) NOT NULL,
    is_reported_zero       BOOLEAN NOT NULL DEFAULT FALSE,  -- true when the source cell is a numeric 0, not blank
    source_file_id         BIGINT NOT NULL REFERENCES source_file (source_file_id),
    load_run_id            BIGINT NOT NULL REFERENCES load_run (load_run_id),
    UNIQUE (district_code, fiscal_year, publication_version, category_id)
);

CREATE INDEX idx_state_aid_year_version ON state_aid (fiscal_year, publication_version);
CREATE INDEX idx_state_aid_category ON state_aid (category_id);

-- ---------------------------------------------------------------------------
-- Spending (district x fiscal year), per-pupil denominator preserved
-- ---------------------------------------------------------------------------

CREATE TABLE spending (
    spending_id           BIGSERIAL PRIMARY KEY,
    district_code          TEXT NOT NULL REFERENCES district (district_code),
    fiscal_year             SMALLINT NOT NULL,
    source_edition          TEXT NOT NULL,         -- TGES guide edition or audited-detail label, e.g. 'CSG 2022', 'audited FY24'
    per_pupil_amount        NUMERIC(10, 2) NOT NULL CHECK (per_pupil_amount >= 0),
    denominator_definition   TEXT NOT NULL,         -- e.g. 'daily enrollment plus sent pupils'
    source_file_id           BIGINT NOT NULL REFERENCES source_file (source_file_id),
    load_run_id               BIGINT NOT NULL REFERENCES load_run (load_run_id),
    UNIQUE (district_code, fiscal_year, source_edition)
);

CREATE INDEX idx_spending_year ON spending (fiscal_year);

-- ---------------------------------------------------------------------------
-- Math assessment, grade-level grain (district x school year x grade x subgroup)
-- ---------------------------------------------------------------------------

CREATE TABLE assessment_math_grade (
    assessment_id        BIGSERIAL PRIMARY KEY,
    district_code         TEXT NOT NULL REFERENCES district (district_code),
    school_year            SMALLINT NOT NULL,
    grade                   SMALLINT NOT NULL CHECK (grade BETWEEN 3 AND 8),
    subgroup                 TEXT NOT NULL DEFAULT 'All Students',
    raw_rate_text             TEXT,                -- verbatim published cell, e.g. '47.1', '<10%', 'Fewer than 10 testers'
    raw_valid_scores_text      TEXT,
    parsed_rate                NUMERIC(5, 2),        -- NULL when suppressed/unparseable
    valid_scores                INTEGER,
    suppression_reason           TEXT,                -- NULL when the cell was observed and parsed
    source_file_id                BIGINT NOT NULL REFERENCES source_file (source_file_id),
    load_run_id                    BIGINT NOT NULL REFERENCES load_run (load_run_id),
    UNIQUE (district_code, school_year, grade, subgroup)
);

CREATE INDEX idx_assessment_year_grade ON assessment_math_grade (school_year, grade);
CREATE INDEX idx_assessment_suppression ON assessment_math_grade (suppression_reason);

-- ---------------------------------------------------------------------------
-- Modeling artifacts (phases D/E) -- created now, populated later
-- ---------------------------------------------------------------------------

CREATE TABLE model_run (
    model_run_id        BIGSERIAL PRIMARY KEY,
    model_name            TEXT NOT NULL,           -- 'training_mean', 'need_only', 'ridge', 'decision_tree', 'random_forest'
    cohort_rule            TEXT NOT NULL,           -- 'observed_grade_weighted' (primary) or a named sensitivity
    train_years             SMALLINT[] NOT NULL,
    eval_year                SMALLINT NOT NULL,
    hyperparameters           JSONB,
    random_seed               INTEGER NOT NULL,
    feature_list               TEXT[] NOT NULL,
    package_versions            JSONB NOT NULL,
    frozen_at                    TIMESTAMPTZ NOT NULL DEFAULT now(),
    notes                        TEXT
);

CREATE TABLE prediction (
    prediction_id      BIGSERIAL PRIMARY KEY,
    model_run_id          BIGINT NOT NULL REFERENCES model_run (model_run_id),
    district_code          TEXT NOT NULL REFERENCES district (district_code),
    school_year              SMALLINT NOT NULL,
    predicted_rate             NUMERIC(6, 3) NOT NULL,
    actual_rate                 NUMERIC(6, 3),
    UNIQUE (model_run_id, district_code, school_year)
);

CREATE INDEX idx_prediction_model_run ON prediction (model_run_id);

CREATE TABLE district_cluster (
    cluster_assignment_id   BIGSERIAL PRIMARY KEY,
    district_code             TEXT NOT NULL REFERENCES district (district_code),
    school_year                 SMALLINT NOT NULL,
    k                             SMALLINT NOT NULL,
    cluster_label                 SMALLINT NOT NULL,
    silhouette_score                NUMERIC(5, 4),
    feature_list                     TEXT[] NOT NULL,
    model_version                     TEXT NOT NULL,
    UNIQUE (district_code, school_year, model_version)
);

CREATE TABLE formula_parameter (
    formula_parameter_id   BIGSERIAL PRIMARY KEY,
    scenario_label           TEXT NOT NULL,         -- e.g. 'FY2026 EAR-recommended, illustrative'
    parameter_name            TEXT NOT NULL,
    parameter_value             NUMERIC,
    parameter_source             TEXT NOT NULL,       -- e.g. 'FY2026 EAR Appendix B, Table X'
    is_proxy                      BOOLEAN NOT NULL DEFAULT FALSE,
    notes                          TEXT,
    UNIQUE (scenario_label, parameter_name)
);
