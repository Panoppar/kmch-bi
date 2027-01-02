-- ============================================================================
-- GOLD LAYER — agg_segment_summary
--
-- One row per ML cluster (gold.ml_area_profile_cluster.cluster_id, latest
-- run_date -- k is chosen each run by kmch-ml's AUCC-R1, usually 6 rows), rolling up agg_area_profile
-- (sql/gold/15, must run before this file) by cluster. Answers the
-- executive question "what does Cluster 3 actually look like, in aggregate,
-- vs Cluster 1" without needing to eyeball 312 individual units.
--
-- Rebuilt from scratch every pipeline run, same convention as
-- agg_area_profile.
-- ============================================================================

-- INCREMENTAL (2026-12-30): CREATE TABLE IF NOT EXISTS, never dropped -- rows are
-- kept across runs and changed in place, see pipeline/incremental.py.

USE gold;

SET FOREIGN_KEY_CHECKS = 0;


CREATE TABLE IF NOT EXISTS `agg_segment_summary` (
    `ml_cluster_id`             VARCHAR(10)  PRIMARY KEY COMMENT 'this table''s grain -- ml_area_profile_cluster.cluster_id, latest run_date. A unit with no ML cluster assignment at all is excluded from every row here (see agg_area_profile.ml_cluster_id IS NULL for those)',
    `ml_profile_name`           VARCHAR(255) COMMENT 'ml_area_profile_cluster.profile_name for this cluster_id (assumed stable per cluster_id within one run_date -- not enforced by a constraint, just true of how kmch-ml names clusters)',
    `n_units`                   INT          NOT NULL COMMENT 'count of agg_area_profile rows with this ml_cluster_id',

    `pop_total_sum`             BIGINT       COMMENT 'SUM(agg_area_profile.pop_total_latest) across this cluster''s units -- NULL-population units contribute 0, not NULL, to this sum',
    `pop_total_avg`             DECIMAL(14,2) COMMENT 'AVG(agg_area_profile.pop_total_latest), NULL-population units excluded from both the sum and the count behind this average',
    `pop_growth_pct_avg`        DECIMAL(10,4) COMMENT 'AVG(agg_area_profile.pop_growth_pct) across units where it''s non-NULL',

    `avg_dist_to_kmch_km`       DECIMAL(10,3) COMMENT 'AVG(agg_area_profile.dist_to_kmch_km) across this cluster''s units',
    `avg_nearest_duration_s`    DECIMAL(12,2) COMMENT 'AVG(agg_area_profile.nearest_duration_s) across this cluster''s units',

    `factories_registered_sum`  BIGINT       COMMENT 'SUM(agg_area_profile.factories_registered), NULL treated as 0',
    `workers_registered_sum`    BIGINT       COMMENT 'SUM(agg_area_profile.workers_registered), NULL treated as 0',
    `pct_units_industrial`      DECIMAL(10,4) COMMENT '100 * (count of units with industrial_concentration=1) / n_units',

    `avg_stability`             DECIMAL(6,4) COMMENT 'AVG(agg_area_profile.ml_stability) across this cluster''s units -- a cluster with a low average here is a cluster whose membership is, on the whole, less confident; read alongside pct_unstable',
    `pct_unstable`              DECIMAL(10,4) COMMENT '100 * (count of units with ml_unstable=1) / n_units -- surface this directly next to ml_profile_name on any dashboard panel that shows this cluster, same reasoning as agg_area_profile.ml_stability''s comment',

    `built_at`                  TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'pipeline run timestamp this row was computed at -- this whole table is rebuilt from scratch every run'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='One row per ML cluster, rolling up agg_area_profile -- the executive segment-comparison table for the Segmentation & ML dashboard.';

SET FOREIGN_KEY_CHECKS = 1;
