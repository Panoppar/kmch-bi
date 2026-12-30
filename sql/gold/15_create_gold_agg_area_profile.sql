-- ============================================================================
-- GOLD LAYER — agg_area_profile
--
-- The segmentation backbone: one row per gold.dim_area catchment unit (312
-- rows), joining every source that resolves cleanly to area_key --
-- population (DOPA), hospital access (OSRM), industrial concentration
-- (DIW), and both ML outputs (rule-based community-type labels + the
-- unsupervised cluster profile) -- into one wide table for Metabase's
-- segmentation dashboard and map.
--
-- Still deliberately does NOT include NSO income: that source only resolves
-- to dim_geography (province grain), and gold.dim_area is a *separate*
-- dimension built independently from Thailand admin-boundary polygon data
-- (kmch-ml input-parity gap 1) -- there is no existing area_key<->geo_key
-- crosswalk. disease_burden_rate_per_100k below IS joined this same
-- province-grain way (dim_area.province_th text-matched against
-- dim_geography.province_name, confirmed live: all 3 catchment provinces
-- match exactly) -- added once a real decision (need_score weighting)
-- needed it; every unit in a province shares that province's one figure,
-- this is NOT unit-level precision. See docs/clinical-dwh.html for
-- the full grain note per source.
--
-- Rebuilt from scratch every pipeline run (DROP+CREATE, not incremental) --
-- a derived snapshot recomputed from already-current Gold tables, same
-- convention as bridge_area_adjacency (sql/gold/13).
-- ============================================================================

-- INCREMENTAL (2026-12-30): CREATE TABLE IF NOT EXISTS, never dropped -- rows are
-- kept across runs and changed in place, see pipeline/incremental.py.

USE gold;

SET FOREIGN_KEY_CHECKS = 0;


CREATE TABLE IF NOT EXISTS `agg_area_profile` (
    `area_key`                  INT UNSIGNED PRIMARY KEY COMMENT 'FK to dim_area -- this table''s grain, one row per catchment unit',
    `unit_code`                 VARCHAR(20)  NOT NULL COMMENT 'denormalized from dim_area so this table is self-contained for dashboard filters/exports without a join',
    `unit_th`                   VARCHAR(255) NOT NULL COMMENT 'denormalized from dim_area',
    `province_th`               VARCHAR(150) NOT NULL COMMENT 'denormalized from dim_area',
    `amphoe_th`                 VARCHAR(150) NOT NULL COMMENT 'denormalized from dim_area',
    `catchment_tier`            VARCHAR(20)  NOT NULL COMMENT 'denormalized from dim_area: core (<=10km) | primary (<=20km) | extended (<=30km) | bkk_other | province_other',
    `dist_to_kmch_km`           DECIMAL(10,3) NOT NULL COMMENT 'denormalized from dim_area: straight-line distance from this unit''s centroid to KMCH',
    `is_catchment`              TINYINT(1)   NOT NULL COMMENT 'denormalized from dim_area: 1 for core/primary/extended tiers',

    `pop_total_latest`          INT          COMMENT 'fact_population_by_area.pop_total for this unit''s most recent available year (see pop_year_latest) -- NULL if the unit has no population row at all',
    `pop_year_latest`           SMALLINT     COMMENT 'the year pop_total_latest/pop_youth_share/pop_elderly_share are as of',
    `pop_total_earliest`        INT          COMMENT 'pop_total for this unit''s earliest available year (see pop_year_earliest) -- the baseline pop_growth_pct is computed against',
    `pop_year_earliest`         SMALLINT     COMMENT 'the year pop_total_earliest is as of',
    `pop_growth_pct`            DECIMAL(10,4) COMMENT '100 * (pop_total_latest - pop_total_earliest) / pop_total_earliest, over whatever span of years DOPA has landed for this unit (not a fixed period -- see pop_year_earliest/pop_year_latest) -- NULL if either endpoint is missing or pop_total_earliest is 0',
    `pop_youth_share`           DECIMAL(10,4) COMMENT '(coarse_male_0_14 + coarse_female_0_14) / pop_total, pop_year_latest -- NULL if coarse age bands are unavailable for that year (data_source=''total_only'' rows)',
    `pop_elderly_share`         DECIMAL(10,4) COMMENT '(coarse_male_60_plus + coarse_female_60_plus) / pop_total, pop_year_latest -- same NULL caveat as pop_youth_share',

    `nearest_facility_name`     VARCHAR(500) COMMENT 'dim_facility.name for the facility with the shortest fact_hospital_access.duration_s from this unit (always resolves to KMCH itself while dim_facility has no other rows -- see dim_facility''s own comment)',
    `nearest_duration_s`        DECIMAL(12,2) COMMENT 'shortest OSRM drive duration from this unit to any dim_facility row, in seconds',
    `nearest_distance_m`        DECIMAL(14,2) COMMENT 'OSRM road distance to that same nearest facility, in metres (NOT straight-line -- compare against dist_to_kmch_km deliberately to see the road-vs-straight-line gap)',

    `factories_registered`      INT          COMMENT 'from agg_industrial_concentration_by_unit -- ALL DIW-registered factories in this unit, regardless of TSIC classification',
    `workers_registered`        INT          COMMENT 'from agg_industrial_concentration_by_unit, same ALL-factories scope as factories_registered',
    `top_division_code`         CHAR(2)      COMMENT 'this unit''s highest-worker-count TSIC-2009 2-digit division, from agg_industrial_concentration_by_unit -- NULL if the unit has no TSIC-5-digit-classified factories',
    `top_division_name_en`      VARCHAR(255) COMMENT 'dim_industry_division.division_name_en for top_division_code',
    `industrial_concentration`  TINYINT(1)   COMMENT 'from agg_industrial_concentration_by_unit: 1 if this unit has at least one division flagged as locally concentrated (location quotient >= 2.0 with n>=3 factories)',

    `cl_g1`                     VARCHAR(50)  COMMENT 'ml_area_community_type rule-based label, geography axis rule CL-G1 (urban/cluster/rural, DEGURBA-style), latest run_date -- NULL if kmch-ml has not yet labeled this unit',
    `cl_g2`                     VARCHAR(50)  COMMENT 'ml_area_community_type rule-based label, geography axis rule CL-G2 (industrial), latest run_date',
    `cl_g3`                     VARCHAR(50)  COMMENT 'ml_area_community_type rule-based label, geography axis rule CL-G3, latest run_date',
    `cl_d1`                     VARCHAR(50)  COMMENT 'ml_area_community_type rule-based label, demography axis rule CL-D1, latest run_date',
    `cl_d2`                     VARCHAR(50)  COMMENT 'ml_area_community_type rule-based label, demography axis rule CL-D2, latest run_date',
    `cl_d3`                     VARCHAR(50)  COMMENT 'ml_area_community_type rule-based label, demography axis rule CL-D3, latest run_date',

    `ml_cluster_id`             VARCHAR(10)  COMMENT 'ml_area_profile_cluster.cluster_id, latest run_date -- the unsupervised ML segment this unit was assigned to. See agg_segment_summary for what each cluster looks like in aggregate',
    `ml_profile_name`           VARCHAR(255) COMMENT 'ml_area_profile_cluster.profile_name for ml_cluster_id, latest run_date',
    `ml_stability`              DECIMAL(6,4) COMMENT 'ml_area_profile_cluster.stability, latest run_date -- how confidently this unit belongs to ml_cluster_id vs the next-nearest cluster (lower = less confident). ALWAYS show this next to ml_cluster_id/ml_profile_name on any dashboard panel -- a cluster label alone hides whether it''s a confident or borderline assignment',
    `ml_unstable`               TINYINT(1)   COMMENT 'ml_area_profile_cluster.unstable, latest run_date -- 1 flags units whose cluster assignment the producing pipeline itself considers unreliable. Treat ml_cluster_id with extra caution wherever this is 1',
    `ml_run_date`               DATE         COMMENT 'which kmch-ml run ml_cluster_id/cl_g1../cl_d3 are from -- both ML write-back tables keep full history, this is always the MAX(run_date) as of this pipeline run',

    `disease_burden_rate_per_100k` DECIMAL(14,4) COMMENT 'SUM(fact_disease_ranking.rate_per_100k) across every ranked disease, for this unit''s province (dim_area.province_th text-matched to dim_geography.province_name) at that province''s own latest available year (see disease_burden_year) -- PROVINCE-LEVEL, not unit-level: every unit in the same province carries the identical value. NULL if DDS has no ranking data for that province at all. Higher = more total disease incidence per 100k population, summed across diseases (not any one disease''s own severity)',
    `disease_burden_year`       SMALLINT     COMMENT 'which year disease_burden_rate_per_100k is from -- provinces do not all have the same latest year landed (confirmed live: catchment provinces range 2025-2026), so this is tracked per row, not assumed uniform',

    `built_at`                  TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'when this row was computed -- this whole table is rebuilt from scratch every pipeline run, so this is effectively the pipeline run timestamp, not a per-row event time',

    CONSTRAINT `fk_aap_area` FOREIGN KEY (`area_key`) REFERENCES `dim_area` (`area_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='One row per catchment unit (dim_area), combining population/access/industrial/disease-burden/ML-segmentation context for the Segmentation & ML and Executive Overview Metabase dashboards. disease_burden_rate_per_100k is province-grain, not unit-grain -- see this file''s header comment and that column''s own comment.';

SET FOREIGN_KEY_CHECKS = 1;
