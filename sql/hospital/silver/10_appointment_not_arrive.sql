-- Converted from csvdyn data_platform/pipeline/sql/silver/10_appointment_not_arrive.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped(): it writes the full result into an
-- empty staging copy, which is then synced into the real table by natural key.

CREATE TABLE IF NOT EXISTS silver.appointment_not_arrive (
    `no` INT,
    `appointment_date` DATE,
    `hn` CHAR(64),
    `status` VARCHAR(32)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO silver.appointment_not_arrive (`no`, `appointment_date`, `hn`, `status`)
SELECT
    CAST(`no` AS UNSIGNED),
    STR_TO_DATE(`appointment_date`, '%d/%m/%Y'),
    NULLIF(`hn`, ''),
    NULLIF(`status`, '')
FROM bronze.vw_hosp_current_appointment_not_arrive;
