-- Converted from csvdyn data_platform/pipeline/sql/silver/02_appointment_list_noshow.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped(): it writes the full result into an
-- empty staging copy, which is then synced into the real table by natural key.

CREATE TABLE IF NOT EXISTS silver.appointment_list_noshow (
    `no` INT,
    `date` DATE,
    `time` TIME,
    `hn` CHAR(64),
    `gender` CHAR(1),
    `age` VARCHAR(10),
    `status` VARCHAR(32)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO silver.appointment_list_noshow (`no`, `date`, `time`, `hn`, `gender`, `age`, `status`)
SELECT
    CAST(`no` AS UNSIGNED),
    STR_TO_DATE(`date`, '%d/%m/%Y'),
    STR_TO_DATE(`time`, '%H:%i'),
    NULLIF(`hn`, ''),
    NULLIF(`gender`, ''),
    NULLIF(`age`, ''),
    NULLIF(`status`, '')
FROM bronze.vw_hosp_current_appointment_list_noshow;
