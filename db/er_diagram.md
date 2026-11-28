# Entity-relationship diagram

Reflects `db/migrations/001_init.sql`, applied and verified against a live
Postgres instance on 2026-11-27 (see `docs/decisions.md`).

```mermaid
erDiagram
    SOURCE_FILE ||--o{ LOAD_RUN : produces
    SOURCE_FILE ||--o{ ENROLLMENT : provenance
    SOURCE_FILE ||--o{ DISTRICT_DEMOGRAPHIC : provenance
    SOURCE_FILE ||--o{ STATE_AID : provenance
    SOURCE_FILE ||--o{ SPENDING : provenance
    SOURCE_FILE ||--o{ ASSESSMENT_MATH_GRADE : provenance
    SOURCE_FILE ||--o{ DISTRICT : first_seen_in

    LOAD_RUN ||--o{ ENROLLMENT : loaded_by
    LOAD_RUN ||--o{ DISTRICT_DEMOGRAPHIC : loaded_by
    LOAD_RUN ||--o{ STATE_AID : loaded_by
    LOAD_RUN ||--o{ SPENDING : loaded_by
    LOAD_RUN ||--o{ ASSESSMENT_MATH_GRADE : loaded_by

    DISTRICT ||--o{ ENROLLMENT : has
    DISTRICT ||--o{ DISTRICT_DEMOGRAPHIC : has
    DISTRICT ||--o{ STATE_AID : has
    DISTRICT ||--o{ SPENDING : has
    DISTRICT ||--o{ ASSESSMENT_MATH_GRADE : has
    DISTRICT ||--o{ DISTRICT_CROSSWALK : renamed_as
    DISTRICT ||--o{ PREDICTION : predicted_for
    DISTRICT ||--o{ DISTRICT_CLUSTER : assigned_to

    AID_CATEGORY ||--o{ STATE_AID : categorizes

    MODEL_RUN ||--o{ PREDICTION : produces

    SOURCE_FILE {
        bigint source_file_id PK
        text sha256 UK
        text source_label
        text publication_label
        smallint school_year_end
        smallint fiscal_year
    }
    LOAD_RUN {
        bigint load_run_id PK
        bigint source_file_id FK
        text status
        int rows_loaded
    }
    DISTRICT {
        text district_code PK "CC-DDDD, 01-41 or 80"
        text name
        text county_code
        text district_type
        boolean type_verified
    }
    DISTRICT_CROSSWALK {
        bigint crosswalk_id PK
        text old_code
        text new_code FK
        smallint effective_year
    }
    ENROLLMENT {
        bigint enrollment_id PK
        text district_code FK
        smallint school_year
        numeric total_enrollment
    }
    DISTRICT_DEMOGRAPHIC {
        bigint demographic_id PK
        text district_code FK
        smallint school_year
        numeric low_income_pct
        numeric disability_pct
        numeric english_learner_pct
    }
    AID_CATEGORY {
        smallint category_id PK
        text category_code UK
        text category_label
    }
    STATE_AID {
        bigint state_aid_id PK
        text district_code FK
        smallint fiscal_year
        text publication_version
        smallint category_id FK
        numeric amount
        boolean is_reported_zero
    }
    SPENDING {
        bigint spending_id PK
        text district_code FK
        smallint fiscal_year
        text source_edition
        numeric per_pupil_amount
        text denominator_definition
    }
    ASSESSMENT_MATH_GRADE {
        bigint assessment_id PK
        text district_code FK
        smallint school_year
        smallint grade "3-8"
        text subgroup
        numeric parsed_rate
        integer valid_scores
        text suppression_reason
    }
    MODEL_RUN {
        bigint model_run_id PK
        text model_name
        text cohort_rule
        smallint eval_year
    }
    PREDICTION {
        bigint prediction_id PK
        bigint model_run_id FK
        text district_code FK
        numeric predicted_rate
    }
    DISTRICT_CLUSTER {
        bigint cluster_assignment_id PK
        text district_code FK
        smallint k
        smallint cluster_label
    }
    FORMULA_PARAMETER {
        bigint formula_parameter_id PK
        text scenario_label
        text parameter_name
        boolean is_proxy
    }
```

## Grain, by table

| Table | Grain |
| --- | --- |
| `source_file` | one row per distinct source byte content (SHA-256) |
| `load_run` | one row per execution of a loader script against one source file |
| `district` | one row per district code, ever seen |
| `district_crosswalk` | one row per documented old-code to new-code change |
| `enrollment` | district x school year |
| `district_demographic` | district x school year |
| `state_aid` | district x fiscal year x publication version x category |
| `spending` | district x fiscal year x source edition |
| `assessment_math_grade` | district x school year x grade x subgroup |
| `model_run` | one row per frozen model configuration |
| `prediction` | model_run x district x school year |
| `district_cluster` | district x school year x model_version |
| `formula_parameter` | scenario_label x parameter_name |
