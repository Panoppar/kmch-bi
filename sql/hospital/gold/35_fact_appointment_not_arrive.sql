-- Converted from csvdyn data_platform/pipeline/sql/gold/35_fact_appointment_not_arrive.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.fact_appointment_not_arrive (
    `no` INT,
    `appointment_date` DATE,
    `hn` CHAR(64),
    `status` VARCHAR(32)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO gold.fact_appointment_not_arrive (`no`, `appointment_date`, `hn`, `status`)
SELECT `no`, `appointment_date`, `hn`, `status`
FROM silver.appointment_not_arrive;
