-- Converted from csvdyn data_platform/pipeline/sql/gold/50_agg_opd_visit_daily.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.agg_opd_visit_daily (
    `date` DATE,
    `fiscal_year` SMALLINT,
    `visit_count` INT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO gold.agg_opd_visit_daily (`date`, `fiscal_year`, `visit_count`)
SELECT `date`, `fiscal_year`, COUNT(*) FROM gold.fact_opd_visit GROUP BY `date`, `fiscal_year`;
