-- ============================================================================
-- SILVER LAYER — geo_access (from bronze.geo_travel_matrix)
-- Typed, trimmed. No BE->CE concern -- no dates in this source.
-- OSM/Overpass hospital-facility discovery removed entirely 2026-11-19 --
-- see sql/bronze/12's header note.
-- ============================================================================

-- INCREMENTAL (2026-12-30): CREATE TABLE IF NOT EXISTS, never dropped -- rows are
-- kept across runs and changed in place, see pipeline/incremental.py.

USE silver;


CREATE TABLE IF NOT EXISTS `geo_travel_matrix` (
    `silver_id`         BIGINT AUTO_INCREMENT PRIMARY KEY,
    `source_unit_code`  VARCHAR(20)   NOT NULL,
    `destination_id`    VARCHAR(100)  NOT NULL COMMENT 'the literal string KMCH',
    `duration_s`        DECIMAL(12,2),
    `distance_m`        DECIMAL(14,2),
    `source_snap_m`     DECIMAL(10,2),
    `destination_snap_m` DECIMAL(10,2),
    KEY `ix_gtm_source` (`source_unit_code`),
    KEY `ix_gtm_dest` (`destination_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
