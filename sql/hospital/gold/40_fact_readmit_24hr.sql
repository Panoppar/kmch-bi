-- Converted from csvdyn data_platform/pipeline/sql/gold/40_fact_readmit_24hr.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.fact_readmit_24hr (
    `no` INT,
    `last_visit_date` DATE,
    `last_discharge_date` DATE,
    `hn` CHAR(64),
    `vn` CHAR(64),
    `age` VARCHAR(10),
    `ward` VARCHAR(64),
    `bed` VARCHAR(32)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO gold.fact_readmit_24hr (`no`, `last_visit_date`, `last_discharge_date`, `hn`, `vn`, `age`, `ward`, `bed`)
SELECT `no`, `last_visit_date`, `last_discharge_date`, `hn`, `vn`, `age`, `ward`, `bed`
FROM silver.readmit_24hr;
