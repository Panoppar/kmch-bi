-- Converted from csvdyn data_platform/pipeline/sql/gold/30_fact_opd_visit.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.fact_opd_visit (
    `no` INT,
    `date` DATE,
    `hn` CHAR(64),
    `vn` CHAR(64),
    `age` VARCHAR(10),
    `icd10` VARCHAR(16),
    `payor` VARCHAR(64),
    `dc_date` DATE,
    `fiscal_year` SMALLINT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO gold.fact_opd_visit (`no`, `date`, `hn`, `vn`, `age`, `icd10`, `payor`, `dc_date`, `fiscal_year`)
SELECT `no`, `date`, `hn`, `vn`, `age`, `icd10`, `payor`, `dc_date`, CASE WHEN MONTH(`date`) >= 10 THEN YEAR(`date`) + 544 ELSE YEAR(`date`) + 543 END
FROM silver.outpatientstatistics;
