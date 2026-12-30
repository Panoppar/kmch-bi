-- Converted from csvdyn data_platform/pipeline/sql/gold/52_agg_revenue_monthly.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.agg_revenue_monthly (
    `care_type` ENUM('OPD', 'IPD'),
    `report_month` DATE,
    `patient_count` INT,
    `total_revenue` DECIMAL(14,2)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO gold.agg_revenue_monthly (`care_type`, `report_month`, `patient_count`, `total_revenue`)
SELECT `care_type`, `report_month`, SUM(`patient_count`), SUM(`total_revenue`)
FROM gold.fact_revenue_by_payor GROUP BY `care_type`, `report_month`;
