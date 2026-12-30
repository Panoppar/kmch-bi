-- Converted from csvdyn data_platform/pipeline/sql/silver/17_revenue_by_payor_ipd.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped(): it writes the full result into an
-- empty staging copy, which is then synced into the real table by natural key.

CREATE TABLE IF NOT EXISTS silver.revenue_by_payor_ipd (
    `report_month` DATE,
    `seq_no` INT,
    `payor_name` VARCHAR(255),
    `patient_count` INT,
    `total_revenue` DECIMAL(14,2)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO silver.revenue_by_payor_ipd
    (`report_month`, `seq_no`, `payor_name`, `patient_count`, `total_revenue`)
SELECT
    `_report_month`,
    CAST(`seq_no` AS UNSIGNED),
    NULLIF(`payor_name`, ''),
    CAST(`patient_count` AS UNSIGNED),
    CAST(`total_revenue` AS DECIMAL(14,2))
FROM bronze.vw_hosp_current_revenuebypayoripd
WHERE `_report_month` IS NOT NULL;
