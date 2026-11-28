-- Additive migration for Task 1 (district-type verification). Does not
-- alter any existing table or column; `district.district_type`/
-- `type_verified` remain the single current/latest verified value used by
-- existing views and queries. This table is the evidence trail behind that
-- value: one row per (district_code, edition_year) actually observed in an
-- authoritative NJDOE source, so a type change (or confirmed stability)
-- across years is a queryable fact, not an assumption.

CREATE TABLE district_type_history (
    history_id       BIGSERIAL PRIMARY KEY,
    district_code    TEXT NOT NULL REFERENCES district (district_code),
    edition_year      SMALLINT NOT NULL,         -- the TGES edition year the observation comes from (2018/2020/2022/2024/2025)
    district_type      TEXT NOT NULL CHECK (district_type IN
                          ('regular_operating', 'charter', 'special_services',
                           'educational_services', 'county_vocational', 'sending',
                           'state', 'other', 'unclassified')),
    source_file_id      BIGINT NOT NULL REFERENCES source_file (source_file_id),
    was_redirected        BOOLEAN NOT NULL DEFAULT FALSE,  -- TRUE if the raw (county,district#) key needed the charter host-county redirect
    UNIQUE (district_code, edition_year)
);

CREATE INDEX idx_district_type_history_code ON district_type_history (district_code);
