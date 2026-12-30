-- ============================================================================
-- GOLD LAYER — agg_migrant_by_zone_month
--
-- BMA zone x month migrant-worker-permit summary (gold.fact_migrant_worker_
-- permit, DOE -- genuinely monthly as of this build: 2025-12, 2026-08,
-- 2026-09, 2026-10), for the Operational / Outreach dashboard's industrial
-- & migrant-worker context panel.
--
-- Kept at BMA-zone grain deliberately, NOT joined down to dim_area units --
-- bridge_bma_zone_district only resolves zone_key to dim_geography.geo_key
-- (district), and dim_area is a separate dimension built independently from
-- admin-boundary polygon data (same grain-mismatch reasoning as
-- agg_area_profile's header comment). A zone covers several districts and
-- several catchment units; forcing a per-unit figure here would be a
-- fabricated precision, not a real one.
--
-- Originally scoped as a "trend" crossed with industrial concentration, but
-- agg_industrial_concentration_by_unit is unit-grain and has no zone-level
-- join either, for the same reason -- dropped from this table rather than
-- faked.
--
-- Rebuilt from scratch every pipeline run.
-- ============================================================================

-- INCREMENTAL (2026-12-30): CREATE TABLE IF NOT EXISTS, never dropped -- rows are
-- kept across runs and changed in place, see pipeline/incremental.py.

USE gold;

SET FOREIGN_KEY_CHECKS = 0;


CREATE TABLE IF NOT EXISTS `agg_migrant_by_zone_month` (
    `zone_key`              INT UNSIGNED NOT NULL COMMENT 'FK to dim_bma_zone -- part of this table''s grain together with year_ce/month_num',
    `zone_name_th`          VARCHAR(50)  NOT NULL COMMENT 'denormalized from dim_bma_zone so this table is self-contained for dashboard filters/exports without a join',
    `year_ce`               SMALLINT     NOT NULL COMMENT 'dim_date.year_ce -- part of this table''s grain',
    `month_num`             TINYINT UNSIGNED NOT NULL COMMENT 'fact_migrant_worker_permit.report_month_num, 1-12 -- part of this table''s grain',
    `total_permits`         INT          NOT NULL COMMENT 'SUM(fact_migrant_worker_permit.total) WHERE nationality IS NULL for this zone/month -- summing only the category-level total rows avoids double-counting the 3 categories that also carry a per-nationality breakdown (see fact_migrant_worker_permit''s own comment)',
    `top_permit_category`   VARCHAR(300) COMMENT 'the permit_category with the highest total this zone/month (from the same nationality IS NULL rows total_permits is summed from) -- NULL if this zone/month has no rows at all',
    `top_category_total`    INT          COMMENT 'that category''s own total, for context next to top_permit_category',
    `built_at`              TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'pipeline run timestamp this row was computed at -- this whole table is rebuilt from scratch every run',
    PRIMARY KEY (`zone_key`, `year_ce`, `month_num`),
    CONSTRAINT `fk_ambzm_zone` FOREIGN KEY (`zone_key`) REFERENCES `dim_bma_zone` (`zone_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='BMA zone x month migrant-worker-permit summary, for the Operational / Outreach dashboard. See this file''s header comment for why this stays at zone grain rather than joining to dim_area units.';

SET FOREIGN_KEY_CHECKS = 1;
