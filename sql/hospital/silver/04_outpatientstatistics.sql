-- Converted from csvdyn data_platform/pipeline/sql/silver/04_outpatientstatistics.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped(): it writes the full result into an
-- empty staging copy, which is then synced into the real table by natural key.

CREATE TABLE IF NOT EXISTS silver.outpatientstatistics (
    `no` INT,
    `date` DATE,
    `hn` CHAR(64),
    `vn` CHAR(64),
    `age` VARCHAR(10),
    `icd10` VARCHAR(16),
    `payor` VARCHAR(64),
    `dc_date` DATE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO silver.outpatientstatistics (`no`, `date`, `hn`, `vn`, `age`, `icd10`, `payor`, `dc_date`)
SELECT
    CAST(`no` AS UNSIGNED),
    STR_TO_DATE(`date`, '%d/%m/%Y'),
    NULLIF(`hn`, ''),
    NULLIF(`vn`, ''),
    NULLIF(`age`, ''),
    NULLIF(`icd10`, ''),
    NULLIF(`payor`, ''),
    STR_TO_DATE(`dc_date`, '%d/%m/%Y')
FROM bronze.vw_hosp_current_outpatientstatistics;
