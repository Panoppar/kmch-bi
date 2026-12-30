-- ============================================================================
-- BRONZE LAYER TABLE DESIGN — OSRM travel matrix (kmch-ml input-parity gap 3)
-- Entirely new source TYPE (OSRM, not a Thai government API) landed via
-- SeaweedFS, same pattern as every other live source.
--
-- OSM/Overpass hospital-facility discovery was dropped entirely (2026-11-19)
-- -- the public overpass-api.de instance (and its lz4 mirror) returned
-- HTTP 406 on every request tested since 2026-10-26, confirmed from both
-- the elt-runner container and the host machine directly (not a Docker
-- networking issue). A block on this network origin, unrelated to this
-- code, that never resolved across the life of this project -- removed
-- rather than left as permanent dead weight. dim_facility/fact_hospital_
-- access still work: they always carry the fixed KMCH coordinate
-- regardless (see sql/gold/06), which never depended on OSM succeeding.
-- ============================================================================

-- INCREMENTAL (2026-12-30): CREATE TABLE IF NOT EXISTS, never dropped -- rows are
-- kept across runs and changed in place, see pipeline/incremental.py.

USE bronze;


-- One row per (source unit, destination facility) OSRM table-API result
-- cell. Raw matrix only -- no accessibility scoring (Huff share, E2SFCA)
-- computed here or anywhere downstream in this project; that's explicitly
-- out of scope (analytical modeling, not input-data coverage).
CREATE TABLE IF NOT EXISTS `geo_travel_matrix` (
  `bronze_id`           BIGINT        AUTO_INCREMENT PRIMARY KEY,
  `source_file_name`    VARCHAR(500)  NOT NULL COMMENT 'Landing-zone object key',
  `source_folder`       VARCHAR(255)  NOT NULL COMMENT 'Landing-zone bucket/prefix',
  `source_row_number`   INT           NOT NULL,
  `file_hash`           VARCHAR(64)   NOT NULL,
  `ingestion_batch_id`  VARCHAR(100)  NOT NULL,
  `ingested_at`         TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `source_system`       VARCHAR(50)   NOT NULL DEFAULT 'OSRM',

  `raw_source_unit_code`    VARCHAR(20)  COMMENT 'dim_area.unit_code',
  `raw_destination_id`        VARCHAR(100) COMMENT 'the literal string KMCH -- the only destination now that OSM discovery is removed',
  `raw_duration_s`              VARCHAR(50),
  `raw_distance_m`                VARCHAR(50),
  `raw_source_snap_m`                VARCHAR(50) COMMENT 'OSRM''s own snap-to-road distance for the source point',
  `raw_destination_snap_m`              VARCHAR(50),

  KEY `ix_gtm_source` (`raw_source_unit_code`),
  KEY `ix_geo_travel_matrix_src` (`source_file_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
