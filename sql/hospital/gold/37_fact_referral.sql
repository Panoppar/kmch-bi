-- Converted from csvdyn data_platform/pipeline/sql/gold/37_fact_referral.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.fact_referral (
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
INSERT INTO gold.fact_referral (`no`, `visit_date`, `hn`, `vn_an`, `refer_to`, `refer_from`, `refer_date`, `refer_category`, `cause`)
SELECT `no`, `visit_date`, `hn`, `vn_an`, `refer_to`, `refer_from`, `refer_date`, `refer_category`, `cause`
FROM silver.referoutstatistic;
