-- ============================================================================
-- GOLD LAYER — ml4_area_priority
--
-- Write-back table for kmch-ml's AUCC-R1 priority score (github.com/Panoppar/ML,
-- src/priority_aucc.py) -- a second, parallel
-- clustering + priority methodology alongside the existing production ML4
-- (ml_area_profile_cluster), ported from an external AUCC-paper patch.
-- AUCC-R1 is NOT the same thing as this repo's own historical "ML4-R3" tag
-- (see docs/clinical-dwh.html -- that one is k=5, bootstrap-
-- stability-selected; AUCC-R1 is k auto-selected via the gap statistic,
-- a different feature set, and paper-matched cluster identities). Renamed
-- to AUCC-R1 specifically so the two never collide under the same tag.
--
-- Same append-only-by-run_date philosophy as ml_area_profile_cluster
-- (sql/gold/14_create_gold_ml_outputs.sql): one full row set per kmch-ml
-- run, not upserted, so priority-rank drift over time can be analyzed.
-- Grain: one row per (area_key, run_date). unit_code's in_service=0 rows
-- (outside the core/primary/extended catchment tiers) still get a row,
-- with priority_score/priority_rank NULL, matching priority_aucc.py's own
-- output shape rather than omitting them.
-- ============================================================================

USE gold;

CREATE TABLE IF NOT EXISTS `ml4_area_priority` (
    `fact_id`           BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    `area_key`          INT UNSIGNED NOT NULL,
    `cluster_id`        VARCHAR(10) NOT NULL,
    `profile_name`      VARCHAR(255),
    `dist_km`           DECIMAL(10,3),
    `catchment_tier`    VARCHAR(20),
    `in_service`        TINYINT(1) NOT NULL,
    `access_w`          DECIMAL(8,4),
    `pop_total`         DECIMAL(14,2),
    `pop_60p`           DECIMAL(14,1),
    `pop_0_14`          DECIMAL(14,1),
    `workers`           DECIMAL(14,1),
    `pop_change_5y`     DECIMAL(10,4),
    `mp_elderly`        DECIMAL(14,1),
    `mp_child`          DECIMAL(14,1),
    `mp_occupational`   DECIMAL(14,1),
    `mp_general`        DECIMAL(14,1),
    `priority_score`    DECIMAL(6,1),
    `priority_rank`     INT,
    `stability`         DECIMAL(6,4),
    `unstable`          TINYINT(1) NOT NULL,
    `driver`            VARCHAR(50),
    `package`           VARCHAR(500),
    `action`            VARCHAR(255),
    `ml4_rule`          VARCHAR(20) NOT NULL COMMENT 'AUCC-R1 -- distinct from this warehouse''s own ML4-R2/R3/R4 tags on ml_area_profile_cluster, a different methodology entirely',
    `run_date`          DATE NOT NULL,
    UNIQUE KEY `ux_map_area_date` (`area_key`, `run_date`),
    KEY `ix_map_run_date` (`run_date`),
    CONSTRAINT `fk_map_area` FOREIGN KEY (`area_key`) REFERENCES `dim_area` (`area_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
