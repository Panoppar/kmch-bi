-- ============================================================================
-- GOLD LAYER — pipeline_metadata
--
-- High-water-mark tracking for the incremental Silver->Gold transforms
-- (pipeline/pipeline_metadata.py, transform_gold_all_sources_incremental.py).
-- Originally created by a one-time setup script (sql/00_incremental_setup.sql,
-- referenced in docs/clinical-dwh.html) that no longer exists in this
-- repo -- run_pipeline.py's regular DDL pass never recreated it, so a full
-- schema wipe (DROP DATABASE gold; CREATE DATABASE gold;) left every
-- incremental transform crashing on `(1146, "Table 'gold.pipeline_metadata'
-- doesn't exist")` the first time set_high_water_mark() tried to INSERT
-- (confirmed live 2026-11-11). CREATE TABLE IF NOT EXISTS here makes this
-- reproducible from a clean schema wipe like every other table.
-- ============================================================================

USE gold;

CREATE TABLE IF NOT EXISTS `pipeline_metadata` (
    `metadata_id`       BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    `target_table`      VARCHAR(100) NOT NULL COMMENT 'Gold fact table this high-water mark tracks, e.g. fact_hdc_observation',
    `last_batch_id`     VARCHAR(100),
    `last_processed_at` DATETIME,
    UNIQUE KEY `ux_pm_target_table` (`target_table`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
