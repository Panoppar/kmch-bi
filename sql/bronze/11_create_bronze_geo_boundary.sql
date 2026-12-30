-- ============================================================================
-- BRONZE LAYER TABLE DESIGN — Thailand canonical administrative boundaries
-- Source: DevelopedbyWill/thailand-canonical-admin-names (GitHub, public,
-- CC BY 4.0), landed via SeaweedFS (see pipeline/ingest_api_geo_boundary.py).
-- Feeds gold.dim_area (sql/gold/04_create_gold_area_dimension.sql) --
-- the catchment-area dimension kmch-ml needs that clinical-dwh's existing
-- dim_geography (plain text names only) cannot support.
--
-- Three source files, three tables -- 1:1 fidelity, no transformation,
-- same convention as every other Bronze table.
-- ============================================================================

-- INCREMENTAL (2026-12-30): CREATE TABLE IF NOT EXISTS, never dropped -- rows are
-- kept across runs and changed in place, see pipeline/incremental.py.

USE bronze;


CREATE TABLE IF NOT EXISTS `geo_boundary_subdistrict` (
  `bronze_id`           BIGINT        AUTO_INCREMENT PRIMARY KEY,
  `source_file_name`    VARCHAR(500)  NOT NULL COMMENT 'Landing-zone object key',
  `source_folder`       VARCHAR(255)  NOT NULL COMMENT 'Landing-zone bucket/prefix',
  `source_row_number`   INT           NOT NULL,
  `file_hash`           VARCHAR(64)   NOT NULL,
  `ingestion_batch_id`  VARCHAR(100)  NOT NULL,
  `ingested_at`         TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `source_system`       VARCHAR(50)   NOT NULL DEFAULT 'GEO_BOUNDARY',

  `raw_tis1099_subdistrict_code`         VARCHAR(20),
  `raw_parent_district_tis1099_code`      VARCHAR(20),
  `raw_parent_province_tis1099_code`       VARCHAR(20),
  `raw_name_en`                              VARCHAR(255),
  `raw_name_th`                               VARCHAR(255),
  `raw_centroid_lat`                           VARCHAR(50) COMMENT 'Empty for 13 Bangkok post-2019 khwaeng splits with no polygon in this snapshot -- resolved via parent district fallback in Gold, not here.',
  `raw_centroid_lon`                            VARCHAR(50),
  `raw_postal_code`                              VARCHAR(20),

  KEY `ix_gbs_code` (`raw_tis1099_subdistrict_code`),
  KEY `ix_geo_boundary_subdistrict_src` (`source_file_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `geo_boundary_district` (
  `bronze_id`           BIGINT        AUTO_INCREMENT PRIMARY KEY,
  `source_file_name`    VARCHAR(500)  NOT NULL COMMENT 'Landing-zone object key',
  `source_folder`       VARCHAR(255)  NOT NULL COMMENT 'Landing-zone bucket/prefix',
  `source_row_number`   INT           NOT NULL,
  `file_hash`           VARCHAR(64)   NOT NULL,
  `ingestion_batch_id`  VARCHAR(100)  NOT NULL,
  `ingested_at`         TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `source_system`       VARCHAR(50)   NOT NULL DEFAULT 'GEO_BOUNDARY',

  `raw_tis1099_district_code`       VARCHAR(20),
  `raw_parent_province_tis1099_code` VARCHAR(20),
  `raw_name_en`                       VARCHAR(255),
  `raw_name_th`                        VARCHAR(255),
  `raw_centroid_lat`                    VARCHAR(50),
  `raw_centroid_lon`                     VARCHAR(50),
  `raw_area_km2`                          VARCHAR(50),
  `raw_num_tambon`                             VARCHAR(20),
  `raw_postal_code_prefixes`                    VARCHAR(255),

  KEY `ix_gbd_code` (`raw_tis1099_district_code`),
  KEY `ix_geo_boundary_district_src` (`source_file_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- One row per ADM3 (subdistrict) polygon feature. Geometry kept as raw
-- GeoJSON text -- this is the source-of-truth for full polygon shape;
-- gold.dim_area does not store geometry, only the numeric/text attributes
-- derived from it (centroid, distance, tier), matching how docs/maps/
-- GeoJSON is already kept out of the relational DB for the Metabase map.
CREATE TABLE IF NOT EXISTS `geo_boundary_polygon` (
  `bronze_id`           BIGINT        AUTO_INCREMENT PRIMARY KEY,
  `source_file_name`    VARCHAR(500)  NOT NULL COMMENT 'Landing-zone object key',
  `source_folder`       VARCHAR(255)  NOT NULL COMMENT 'Landing-zone bucket/prefix',
  `source_row_number`   INT           NOT NULL,
  `file_hash`           VARCHAR(64)   NOT NULL,
  `ingestion_batch_id`  VARCHAR(100)  NOT NULL,
  `ingested_at`         TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `source_system`       VARCHAR(50)   NOT NULL DEFAULT 'GEO_BOUNDARY',

  `raw_adm3_pcode`       VARCHAR(20)  COMMENT 'e.g. TH420803 -- strip leading TH for the bare TIS-1099 code',
  `raw_adm3_en`           VARCHAR(255) COMMENT 'needed because some post-2019 Bangkok split-merge anchor tambons (e.g. TH104701, TH105001) have no row at all in geo_boundary_subdistrict -- this is the only place their name is available',
  `raw_adm3_th`            VARCHAR(255),
  `raw_adm2_pcode`          VARCHAR(20),
  `raw_geometry_geojson`      LONGTEXT COMMENT 'Full Polygon/MultiPolygon geometry object, raw GeoJSON text',

  KEY `ix_gbp_pcode` (`raw_adm3_pcode`),
  KEY `ix_gbp_adm2` (`raw_adm2_pcode`),
  KEY `ix_geo_boundary_polygon_src` (`source_file_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
