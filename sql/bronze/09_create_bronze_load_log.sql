-- ============================================================================
-- BRONZE LAYER — load_log
--
-- One row per (Bronze table, landing-zone object) ever loaded. Drives
-- file-level incremental Bronze loading (pipeline/incremental.py):
-- a loader only parses landing-zone objects not listed here, so a rerun
-- with no new files does no Bronze work at all. load_id is also the input
-- fingerprint downstream Silver/Gold steps use to decide whether to run.
-- ============================================================================

USE bronze;

CREATE TABLE IF NOT EXISTS `load_log` (
    `load_id`     BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    `table_name`  VARCHAR(64)  NOT NULL,
    `source_key`  VARCHAR(255) NOT NULL COMMENT 'landing-zone object key, e.g. hdc/data_x_2570_06__20261218_ab12cd34.json',
    `file_hash`   CHAR(64),
    `row_count`   INT UNSIGNED NOT NULL,
    `loaded_at`   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY `ux_ll_table_key` (`table_name`, `source_key`),
    KEY `ix_ll_table_id` (`table_name`, `load_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
