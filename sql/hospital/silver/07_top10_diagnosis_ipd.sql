-- Converted from csvdyn data_platform/pipeline/sql/silver/07_top10_diagnosis_ipd.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped(): it writes the full result into an
-- empty staging copy, which is then synced into the real table by natural key.

CREATE TABLE IF NOT EXISTS silver.top10_diagnosis_ipd (
    `src_file` VARCHAR(255) COMMENT 'landing-zone stem of the file this row came from',
    `src_row` INT COMMENT 'row number within that file',
    `no` INT,
    `code` VARCHAR(16),
    `problem` VARCHAR(255),
    `total` INT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO silver.top10_diagnosis_ipd (`src_file`, `src_row`, `no`, `code`, `problem`, `total`)
SELECT
    SUBSTRING_INDEX(`_object_key`, '__', 1), `_row_num`,
    CAST(`no` AS UNSIGNED),
    NULLIF(`code`, ''),
    NULLIF(`problem`, ''),
    CAST(`total` AS UNSIGNED)
FROM bronze.vw_hosp_current_top10_diagnosis_ipd;
