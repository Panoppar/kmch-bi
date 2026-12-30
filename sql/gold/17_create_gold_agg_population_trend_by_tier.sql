-- ============================================================================
-- GOLD LAYER — agg_population_trend_by_tier
--
-- Catchment-tier x year population trend (gold.fact_population_by_area,
-- DOPA, 2017-2025 as of this build), for the Executive Overview dashboard's
-- "is our catchment population growing, and where" panel.
--
-- Originally scoped as a combined "demand vs access trend" table, but
-- fact_hospital_access is a single OSRM routing snapshot, not a time
-- series (travel times don't vary by year in this warehouse) -- there is no
-- access trend to pair population against. Renamed to reflect what's
-- actually buildable; access context lives in agg_area_profile/
-- agg_segment_summary instead, as a point-in-time figure.
--
-- Rebuilt from scratch every pipeline run.
-- ============================================================================

-- INCREMENTAL (2026-12-30): CREATE TABLE IF NOT EXISTS, never dropped -- rows are
-- kept across runs and changed in place, see pipeline/incremental.py.

USE gold;


CREATE TABLE IF NOT EXISTS `agg_population_trend_by_tier` (
    `catchment_tier`   VARCHAR(20)  NOT NULL COMMENT 'dim_area.catchment_tier -- part of this table''s grain together with year_ce',
    `year_ce`          SMALLINT     NOT NULL COMMENT 'dim_date.year_ce this row''s population figures are as of -- part of this table''s grain together with catchment_tier',
    `n_units`          INT          NOT NULL COMMENT 'count of dim_area units in this tier that have a fact_population_by_area row for this year (not every unit has every year landed)',
    `pop_total`        BIGINT       COMMENT 'SUM(fact_population_by_area.pop_total) across this tier''s units, this year',
    `pop_yoy_pct`      DECIMAL(10,4) COMMENT '100 * (this row''s pop_total - the same tier''s pop_total the previous year_ce) / previous year''s pop_total -- NULL for each tier''s earliest year (no prior year to compare) and if the previous year''s pop_total was 0',
    `built_at`         TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'pipeline run timestamp this row was computed at -- this whole table is rebuilt from scratch every run',
    PRIMARY KEY (`catchment_tier`, `year_ce`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Catchment-tier x year population trend, for the Executive Overview dashboard. See this file''s header comment for why this does not also carry an access trend.';
