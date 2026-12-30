-- Converted from csvdyn data_platform/pipeline/sql/gold/51_agg_ipd_census_daily.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.agg_ipd_census_daily (
    `date` DATE PRIMARY KEY,
    `fiscal_year` SMALLINT,
    `occupied_beds` INT,
    `admissions` INT,
    `discharges` INT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO gold.agg_ipd_census_daily (`date`, `fiscal_year`, `occupied_beds`, `admissions`, `discharges`)
SELECT c.`date`, c.`fiscal_year`,
    (SELECT COUNT(*) FROM gold.fact_ipd_admission w
      LEFT JOIN gold.fact_ipd_discharge x ON x.an = w.an
      WHERE w.`date` <= c.`date` AND (x.discharged_date IS NULL OR x.discharged_date > c.`date`)),
    (SELECT COUNT(*) FROM gold.fact_ipd_admission w
      LEFT JOIN gold.fact_ipd_discharge x ON x.an = w.an
      WHERE w.`date` = c.`date`),
    (SELECT COUNT(*) FROM gold.fact_ipd_discharge x WHERE x.discharged_date = c.`date`)
FROM gold.dim_day c
WHERE c.`date` >= (SELECT MIN(`date`) FROM gold.fact_ipd_admission)
  AND c.`date` <= (SELECT GREATEST(MAX(admitted_date), MAX(discharged_date)) FROM gold.fact_ipd_discharge);
