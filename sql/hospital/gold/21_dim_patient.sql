-- Converted from csvdyn data_platform/pipeline/sql/gold/21_dim_patient.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.dim_patient (
    `hn` CHAR(64) PRIMARY KEY,
    `sex` CHAR(1),
    `first_opd_visit_date` DATE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO gold.dim_patient (`hn`, `sex`, `first_opd_visit_date`)
SELECT h.hn, s.sex, f.first_date
FROM (
    SELECT `hn` FROM silver.outpatientstatistics WHERE `hn` IS NOT NULL
    UNION SELECT `hn` FROM silver.patient_on_wards WHERE `hn` IS NOT NULL
    UNION SELECT `hn` FROM silver.discharged_patient_list WHERE `hn` IS NOT NULL
) h
LEFT JOIN (SELECT `hn`, MAX(`sex`) AS sex FROM silver.discharged_patient_list GROUP BY `hn`) s ON s.`hn` = h.hn
LEFT JOIN (SELECT `hn`, MIN(`date`) AS first_date FROM silver.outpatientstatistics GROUP BY `hn`) f ON f.`hn` = h.hn;
