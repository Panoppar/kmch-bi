-- Converted from csvdyn data_platform/pipeline/sql/silver/03_drugdispense_by_benefits.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped(): it writes the full result into an
-- empty staging copy, which is then synced into the real table by natural key.

CREATE TABLE IF NOT EXISTS silver.drugdispense_by_benefits (
    `src_file` VARCHAR(255) COMMENT 'landing-zone stem of the file this row came from',
    `src_row` INT COMMENT 'row number within that file',
    `drug_name` VARCHAR(255),
    `drug_code` VARCHAR(32),
    `quantity` INT,
    `unit` VARCHAR(32),
    `value` DECIMAL(12,2),
    `cost` DECIMAL(12,2),
    `service_point` VARCHAR(64),
    `payor_plan` VARCHAR(64),
    `agreement_plan` VARCHAR(64)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO silver.drugdispense_by_benefits
    (`src_file`, `src_row`, `drug_name`, `drug_code`, `quantity`, `unit`, `value`, `cost`, `service_point`, `payor_plan`, `agreement_plan`)
SELECT
    SUBSTRING_INDEX(`_object_key`, '__', 1), `_row_num`,
    NULLIF(`drug_name`, ''),
    NULLIF(`drug_code`, ''),
    CAST(`quantity` AS UNSIGNED),
    NULLIF(`unit`, ''),
    CAST(`value` AS DECIMAL(12,2)),
    CAST(`cost` AS DECIMAL(12,2)),
    NULLIF(`service_point`, ''),
    NULLIF(`payor_plan`, ''),
    NULLIF(`agreement_plan`, '')
FROM bronze.vw_hosp_current_drugdispense_by_benefits;
