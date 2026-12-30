-- Converted from csvdyn data_platform/pipeline/sql/silver/14_discharged_patient_list.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped(): it writes the full result into an
-- empty staging copy, which is then synced into the real table by natural key.

CREATE TABLE IF NOT EXISTS silver.discharged_patient_list (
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
INSERT INTO silver.discharged_patient_list
    (`no`, `admitted_date`, `bed`, `hn`, `an`, `age`, `sex`, `medical_dc`, `discharged_date`, `los`, `diagnosis`)
SELECT
    CAST(`no` AS UNSIGNED),
    STR_TO_DATE(`admitted_date`, '%d/%m/%Y'),
    NULLIF(`bed`, ''),
    NULLIF(`hn`, ''),
    NULLIF(`an`, ''),
    NULLIF(`age`, ''),
    NULLIF(`sex`, ''),
    NULLIF(`medical_dc`, ''),
    STR_TO_DATE(`discharged_date`, '%d/%m/%Y'),
    CAST(`los` AS UNSIGNED),
    NULLIF(`diagnosis`, '')
FROM bronze.vw_hosp_current_discharged_patient_list;
