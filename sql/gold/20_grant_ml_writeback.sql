-- kmch-ml write-back grants (moved here from 00_init_schemas_and_grants.sql).
-- Table-level grants need the table to exist, so they run after
-- 14_create_gold_ml_outputs.sql / 19_create_gold_ml4_area_priority.sql.
-- GRANT is idempotent, so re-running every pipeline run is harmless.
-- INSERT-only on exactly these three tables: write-back is append-only.
GRANT INSERT, SELECT ON gold.ml_area_community_type TO 'kmch_ml_rw'@'%';
GRANT INSERT, SELECT ON gold.ml_area_profile_cluster TO 'kmch_ml_rw'@'%';
GRANT INSERT, SELECT ON gold.ml4_area_priority TO 'kmch_ml_rw'@'%';
