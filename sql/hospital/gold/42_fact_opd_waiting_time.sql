-- Converted from csvdyn data_platform/pipeline/sql/gold/42_fact_opd_waiting_time.sql (csvdyn e96113f).
-- DDL above the @build marker runs every time (IF NOT EXISTS, never drops data).
-- The INSERT below it runs inside incremental.swapped() (see pipeline/hospital_pipeline.py).

CREATE TABLE IF NOT EXISTS gold.fact_opd_waiting_time (
    `no` INT,
    `visit_date` DATE,
    `hn` CHAR(64),
    `regis` TIME,
    `arrived` TIME,
    `sent_to_doctor` TIME,
    `consult_start` TIME,
    `consult_end` TIME,
    `medical_discharge` TIME,
    `financial_discharge` TIME,
    `medicine_dispense` TIME,
    `screening_wait_min` INT,
    `history_taking_wait_min` INT,
    `doctor_wait_min` INT,
    `consultation_min` INT,
    `billing_wait_min` INT,
    `pharmacy_wait_min` INT,
    `total_wait_min` INT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- @build
INSERT INTO gold.fact_opd_waiting_time
    (`no`, `visit_date`, `hn`, `regis`, `arrived`, `sent_to_doctor`, `consult_start`, `consult_end`,
     `medical_discharge`, `financial_discharge`, `medicine_dispense`,
     `screening_wait_min`, `history_taking_wait_min`, `doctor_wait_min`,
     `consultation_min`, `billing_wait_min`, `pharmacy_wait_min`, `total_wait_min`)
SELECT
    `no`, `visit_date`, `hn`, `regis`, `arrived`, `sent_to_doctor`, `consult_start`, `consult_end`,
    `medical_discharge`, `financial_discharge`, `medicine_dispense`,
    TIMESTAMPDIFF(MINUTE, `regis`, `arrived`),
    TIMESTAMPDIFF(MINUTE, `arrived`, `sent_to_doctor`),
    `wait_for_doctor`,
    TIMESTAMPDIFF(MINUTE, `consult_start`, `consult_end`),
    `wait_for_billing_mins`,
    `wait_for_pharmacy`,
    TIMESTAMPDIFF(MINUTE, `regis`, `medicine_dispense`)
FROM silver.patient_waiting_time_statistics_op;
