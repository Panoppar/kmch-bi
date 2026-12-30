-- ============================================================================
-- GOLD LAYER — dim_catchment_place
-- One row per place from the KMCH catchment places list (housing estates,
-- schools, industrial sites, markets, religious sites, etc.), each with a
-- market-potential label intended as an ML target for a future
-- catchment-targeting model. geo_key resolved via exact (province,
-- district, subdistrict) text match against dim_geography -- confirmed
-- live all 15 distinct location combinations in this source resolve
-- cleanly (same 3-catchment-province scope as every other source here).
--
-- Descriptive attributes (avg_distance_km, avg_travel_time_min,
-- market_tier/detail) live directly on this dimension, not a separate
-- fact table -- same convention dim_area already uses for its own
-- dist_to_kmch_km/catchment_tier columns, since these are static
-- properties of the place, not a time series.
--
-- lat/lon: the source CSV carries no coordinates for individual places
-- (only province/district/subdistrict text) -- these are the matched
-- subdistrict's own centroid (bronze.geo_boundary_subdistrict's
-- raw_centroid_lat/lon, already present in that source), NOT a real
-- per-place geocode. Multiple places in the same subdistrict will share
-- one point. Good enough for an overview pin map, not for routing/
-- distance work (avg_distance_km/avg_travel_time_min above already cover
-- that, computed upstream from the real address, not this centroid).
-- ============================================================================

-- INCREMENTAL (2026-12-30): CREATE TABLE IF NOT EXISTS, never dropped -- rows are
-- kept across runs and changed in place, see pipeline/incremental.py.

USE gold;

SET FOREIGN_KEY_CHECKS = 0;


CREATE TABLE IF NOT EXISTS `dim_catchment_place` (
    `place_key`             INT UNSIGNED AUTO_INCREMENT PRIMARY KEY COMMENT 'surrogate key',
    `category`              VARCHAR(100) NOT NULL COMMENT 'e.g. housing estate, school, industrial site, market, religious site -- source''s own free-text category, not a fixed enum',
    `place_name_th`         VARCHAR(500) NOT NULL COMMENT 'place name as given in the source list',
    `place_name_en`         VARCHAR(500) COMMENT 'English name, where the source provided one -- NULL otherwise, not translated',
    `address`               VARCHAR(500) COMMENT 'free-text address as given in the source list',
    `geo_key`               INT UNSIGNED NULL COMMENT 'NULL if (province,district,subdistrict) text match fails -- not expected given this source''s scope, but not force-matched either',
    `avg_distance_km`       DECIMAL(6,2) COMMENT 'straight-line distance from this place to KMCH, as computed upstream from the place''s real address (not the lat/lon columns below)',
    `avg_travel_time_min`   DECIMAL(6,1) COMMENT 'travel time from this place to KMCH in minutes, as computed upstream from the place''s real address',
    `market_tier`           VARCHAR(100) COMMENT 'source''s own market-potential label for this place -- intended as an ML target for a future catchment-targeting model, not yet consumed by any model in this warehouse',
    `market_detail`         VARCHAR(255) COMMENT 'free-text elaboration on market_tier, source''s own wording',
    `lat`                   DECIMAL(10,6) NULL COMMENT 'approximate -- matched subdistrict centroid, not a per-place geocode (see header note)',
    `lon`                   DECIMAL(10,6) NULL COMMENT 'approximate -- same caveat as lat',
    -- place_hash, not a direct (place_name_th, address) composite key:
    -- both are VARCHAR(500) utf8mb4 (2000 bytes each), so a direct
    -- composite unique key would exceed InnoDB's 3072-byte max index
    -- length -- confirmed live (ERROR 1071). Same hash-based-key pattern
    -- as gold.fact_income.business_key_hash.
    `place_hash`            VARCHAR(16) NOT NULL COMMENT 'hash of (place_name_th, address) -- this table''s real natural/unique key, see comment above for why it''s hashed rather than a direct composite key',
    UNIQUE KEY `ux_dcp_place_hash` (`place_hash`),
    KEY `ix_dcp_category` (`category`),
    KEY `ix_dcp_geo` (`geo_key`),
    KEY `ix_dcp_tier` (`market_tier`),
    CONSTRAINT `fk_dcp_geo` FOREIGN KEY (`geo_key`) REFERENCES `dim_geography` (`geo_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

SET FOREIGN_KEY_CHECKS = 1;
