-- Converted from csvdyn data_platform/pipeline/sql/gold/38_fact_revisit_48hr.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.fact_revisit_48hr (
    `no` INT,
    `last_visit_date` DATE,
    `last_discharge_date` DATE,
    `hn` CHAR(64),
    `vn` CHAR(64),
    `age` VARCHAR(10),
    `current_diag` VARCHAR(255),
    `last_diag` VARCHAR(255)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO gold.fact_revisit_48hr (`no`, `last_visit_date`, `last_discharge_date`, `hn`, `vn`, `age`, `current_diag`, `last_diag`)
SELECT `no`, `last_visit_date`, `last_discharge_date`, `hn`, `vn`, `age`, `current_diag`, `last_diag`
FROM silver.revisit_48hr;
