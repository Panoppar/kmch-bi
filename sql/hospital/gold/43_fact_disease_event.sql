-- Converted from csvdyn data_platform/pipeline/sql/gold/43_fact_disease_event.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.fact_disease_event (
    `source` ENUM('OPD', 'IPD'),
    `visit_key` CHAR(64) COMMENT 'hashed VN (OPD) or AN (IPD)',
    `visit_date` DATE,
    `icd10` VARCHAR(16),
    `fiscal_year` SMALLINT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO gold.fact_disease_event (`source`, `visit_key`, `visit_date`, `icd10`, `fiscal_year`)
SELECT 'OPD', `vn`, `date`, `icd10`, `fiscal_year` FROM gold.fact_opd_visit WHERE `icd10` IS NOT NULL
UNION ALL
SELECT 'IPD', `an`, `date`, `icd10`, `fiscal_year` FROM gold.fact_ipd_admission WHERE `icd10` IS NOT NULL;
