-- Converted from csvdyn data_platform/pipeline/sql/silver/05_referoutstatistic.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped(): it writes the full result into an
-- empty staging copy, which is then synced into the real table by natural key.

CREATE TABLE IF NOT EXISTS silver.referoutstatistic (
    `no` INT,
    `visit_date` DATE,
    `hn` CHAR(64),
    `vn_an` CHAR(64),
    `refer_to` VARCHAR(255),
    `refer_from` VARCHAR(255),
    `refer_date` DATE,
    `refer_category` VARCHAR(32),
    `cause` VARCHAR(255)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO silver.referoutstatistic
    (`no`, `visit_date`, `hn`, `vn_an`, `refer_to`, `refer_from`, `refer_date`, `refer_category`, `cause`)
SELECT
    CAST(`no` AS UNSIGNED),
    STR_TO_DATE(`visit_date`, '%d/%m/%Y'),
    NULLIF(`hn`, ''),
    NULLIF(`vn_an`, ''),
    NULLIF(`refer_to`, ''),
    NULLIF(`refer_from`, ''),
    STR_TO_DATE(`refer_date`, '%d/%m/%Y'),
    NULLIF(`refer_category`, ''),
    NULLIF(`cause`, '')
FROM bronze.vw_hosp_current_referoutstatistic;
