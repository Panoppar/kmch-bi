-- Converted from csvdyn data_platform/pipeline/sql/gold/54_agg_top_diagnosis_ipd.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.agg_top_diagnosis_ipd (
    `src_file` VARCHAR(255) COMMENT 'landing-zone stem of the file this row came from',
    `src_row` INT COMMENT 'row number within that file',
    `no` INT,
    `code` VARCHAR(16),
    `problem` VARCHAR(255),
    `total` INT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO gold.agg_top_diagnosis_ipd (`src_file`, `src_row`, `no`, `code`, `problem`, `total`)
SELECT `src_file`, `src_row`, `no`, `code`, `problem`, `total`
FROM silver.top10_diagnosis_ipd;
