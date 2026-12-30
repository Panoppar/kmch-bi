-- Converted from csvdyn data_platform/pipeline/sql/silver/12_readmit_28day.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped(): it writes the full result into an
-- empty staging copy, which is then synced into the real table by natural key.

CREATE TABLE IF NOT EXISTS silver.readmit_28day (
    `no` INT,
    `last_visit_date` DATE,
    `last_discharge_date` DATE,
    `current_visit_date` DATE,
    `hn` CHAR(64),
    `an` CHAR(64),
    `age` VARCHAR(10),
    `diagnosis` VARCHAR(255)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO silver.readmit_28day
    (`no`, `last_visit_date`, `last_discharge_date`, `current_visit_date`, `hn`, `an`, `age`, `diagnosis`)
SELECT
    CAST(`no` AS UNSIGNED),
    STR_TO_DATE(`last_visit_date`, '%d/%m/%Y'),
    STR_TO_DATE(`last_discharge_date`, '%d/%m/%Y'),
    STR_TO_DATE(`current_visit_date`, '%d/%m/%Y'),
    NULLIF(`hn`, ''),
    NULLIF(`an`, ''),
    NULLIF(`age`, ''),
    NULLIF(`diagnosis`, '')
FROM bronze.vw_hosp_current_readmit_28day;
