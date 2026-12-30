-- Converted from csvdyn data_platform/pipeline/sql/gold/31_fact_ipd_admission.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.fact_ipd_admission (
    `no` INT,
    `date` DATE,
    `hn` CHAR(64),
    `an` CHAR(64),
    `age` VARCHAR(10),
    `icd10` VARCHAR(16),
    `payor` VARCHAR(64),
    `nationality` VARCHAR(32),
    `bed` VARCHAR(32),
    `los` INT,
    `total` DECIMAL(12,2),
    `deposit` DECIMAL(12,2),
    `balance` DECIMAL(12,2),
    `fiscal_year` SMALLINT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO gold.fact_ipd_admission (`no`, `date`, `hn`, `an`, `age`, `icd10`, `payor`, `nationality`, `bed`, `los`, `total`, `deposit`, `balance`, `fiscal_year`)
SELECT `no`, `date`, `hn`, `an`, `age`, `icd10`, `payor`, `nationality`, `bed`, `los`, `total`, `deposit`, `balance`, CASE WHEN MONTH(`date`) >= 10 THEN YEAR(`date`) + 544 ELSE YEAR(`date`) + 543 END
FROM silver.patient_on_wards;
