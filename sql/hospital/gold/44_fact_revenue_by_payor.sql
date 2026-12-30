-- Converted from csvdyn data_platform/pipeline/sql/gold/44_fact_revenue_by_payor.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.fact_revenue_by_payor (
    `care_type` ENUM('OPD', 'IPD'),
    `report_month` DATE,
    `payor_name` VARCHAR(255),
    `patient_count` INT,
    `total_revenue` DECIMAL(14,2)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO gold.fact_revenue_by_payor (`care_type`, `report_month`, `payor_name`, `patient_count`, `total_revenue`)
SELECT 'OPD', `report_month`, `payor_name`, `patient_count`, `total_revenue` FROM silver.revenue_by_payor_opd
UNION ALL
SELECT 'IPD', `report_month`, `payor_name`, `patient_count`, `total_revenue` FROM silver.revenue_by_payor_ipd;
