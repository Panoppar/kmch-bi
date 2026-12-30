-- Converted from csvdyn data_platform/pipeline/sql/gold/33_fact_appointment.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.fact_appointment (
    `no` INT,
    `date` DATE,
    `time` TIME,
    `hn` CHAR(64),
    `gender` CHAR(1),
    `age` VARCHAR(10),
    `status` VARCHAR(32)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO gold.fact_appointment (`no`, `date`, `time`, `hn`, `gender`, `age`, `status`)
SELECT `no`, `date`, `time`, `hn`, `gender`, `age`, `status`
FROM silver.appointment_list;
