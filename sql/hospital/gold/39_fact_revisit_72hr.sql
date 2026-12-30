-- Converted from csvdyn data_platform/pipeline/sql/gold/39_fact_revisit_72hr.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.fact_revisit_72hr (
    `no` INT,
    `revisit_vn` CHAR(64),
    `revisit_date` DATE,
    `last_visit_date` DATE,
    `last_discharge_date` DATE,
    `hn` CHAR(64),
    `revisit_department` VARCHAR(64),
    `age` VARCHAR(10),
    `ward` VARCHAR(64),
    `bed` VARCHAR(32)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO gold.fact_revisit_72hr (`no`, `revisit_vn`, `revisit_date`, `last_visit_date`, `last_discharge_date`, `hn`, `revisit_department`, `age`, `ward`, `bed`)
SELECT `no`, `revisit_vn`, `revisit_date`, `last_visit_date`, `last_discharge_date`, `hn`, `revisit_department`, `age`, `ward`, `bed`
FROM silver.revisit_72hr;
