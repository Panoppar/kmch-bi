-- Converted from csvdyn data_platform/pipeline/sql/gold/32_fact_ipd_discharge.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.fact_ipd_discharge (
    `no` INT,
    `admitted_date` DATE,
    `bed` VARCHAR(32),
    `hn` CHAR(64),
    `an` CHAR(64),
    `age` VARCHAR(10),
    `sex` CHAR(1),
    `medical_dc` VARCHAR(64),
    `discharged_date` DATE,
    `los` INT,
    `diagnosis` VARCHAR(255)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO gold.fact_ipd_discharge (`no`, `admitted_date`, `bed`, `hn`, `an`, `age`, `sex`, `medical_dc`, `discharged_date`, `los`, `diagnosis`)
SELECT `no`, `admitted_date`, `bed`, `hn`, `an`, `age`, `sex`, `medical_dc`, `discharged_date`, `los`, `diagnosis`
FROM silver.discharged_patient_list;
