-- ============================================================================
-- 00_init_schemas_and_grants.sql
-- Runs ONCE automatically when the warehouse-db container first boots
-- (via sql/00_init_schemas_and_grants.sh). Creates the three Medallion
-- schemas and locks down access so Metabase can PHYSICALLY only read gold.
--
-- kmch-bi: the account passwords are not in this file. Each '@DWH_..._PASSWORD@'
-- below is filled in from the .env variable of that name by 00_init_schemas_and_grants.sh, so
-- this file can sit in a public repository. Changing a password in .env later
-- does not change an existing database: use ALTER USER for that.
-- ============================================================================

CREATE DATABASE IF NOT EXISTS bronze CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS silver CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS gold   CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- metabase_app: Metabase's OWN application metadata (dashboards, questions,
-- users, permissions) -- a completely different thing from the gold schema
-- it queries for data. Separate from bronze/silver/gold on purpose: this is
-- infrastructure for the BI tool itself, not warehouse data, and must never
-- be touched by the ELT pipeline's DROP+CREATE DDL.
CREATE DATABASE IF NOT EXISTS metabase_app CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- ELT service account: full DML/DDL rights across all three layers.
-- Used only by the elt-runner container, never by Metabase.
-- ----------------------------------------------------------------------------
CREATE USER IF NOT EXISTS 'dwh_elt'@'%' IDENTIFIED BY '@DWH_DB_PASSWORD@';
GRANT ALL PRIVILEGES ON bronze.* TO 'dwh_elt'@'%';
GRANT ALL PRIVILEGES ON silver.* TO 'dwh_elt'@'%';
GRANT ALL PRIVILEGES ON gold.*   TO 'dwh_elt'@'%';

-- ----------------------------------------------------------------------------
-- Metabase service account: SELECT-only, GOLD-only. This is the enforcement
-- point for "BI tool connects strictly to the Gold tier" — Metabase's
-- credentials cannot see bronze/silver even if someone adds a second
-- connection by mistake.
-- ----------------------------------------------------------------------------
CREATE USER IF NOT EXISTS 'metabase_ro'@'%' IDENTIFIED BY '@DWH_METABASE_RO_PASSWORD@';
GRANT SELECT ON gold.* TO 'metabase_ro'@'%';

-- ----------------------------------------------------------------------------
-- Metabase's OWN app-database account: full DML/DDL, but ONLY on
-- metabase_app -- deliberately separate from metabase_ro above (which
-- stays read-only/gold-only for Metabase's *data* connection). Production
-- deployments should not run Metabase on its default embedded H2 database
-- (not supported for production use, no real backup/restore story beyond
-- snapshotting a Docker volume) -- this account lets Metabase run its
-- dashboards/questions/users on the same durable, backup-able MySQL server
-- the warehouse already uses, instead of a separate dedicated Postgres
-- instance.
-- ----------------------------------------------------------------------------
CREATE USER IF NOT EXISTS 'metabase_app'@'%' IDENTIFIED BY '@DWH_METABASE_APP_PASSWORD@';
GRANT ALL PRIVILEGES ON metabase_app.* TO 'metabase_app'@'%';

-- ----------------------------------------------------------------------------
-- kmch-ml service account: SELECT-only, GOLD-only -- same enforcement model
-- as metabase_ro. This is the account kmch-ml's training pipeline uses to
-- pull features directly from the warehouse instead of flat-file exports
-- (the whole point of this project's kmch-ml input-parity work, see
-- docs/clinical-dwh.html).
-- ----------------------------------------------------------------------------
CREATE USER IF NOT EXISTS 'kmch_ml_ro'@'%' IDENTIFIED BY '@DWH_KMCH_ML_RO_PASSWORD@';
GRANT SELECT ON gold.* TO 'kmch_ml_ro'@'%';

-- ----------------------------------------------------------------------------
-- kmch-ml community-labels write-back account: SELECT across all of gold
-- (reads the same input tables kmch_ml_ro does) plus INSERT on exactly the
-- two tables the scheduled ML project (github.com/Panoppar/ML) writes its
-- daily results into -- deliberately a SEPARATE
-- account from kmch_ml_ro above, not a grant added to it, so a leaked
-- write-capable credential has a known, narrow blast radius (two tables,
-- insert-only, no update/delete) independent of whatever else might use
-- the read-only account. No UPDATE/DELETE -- write-back keeps full
-- history per run_date (append-only), it never needs to modify a past row.
-- ----------------------------------------------------------------------------
CREATE USER IF NOT EXISTS 'kmch_ml_rw'@'%' IDENTIFIED BY '@DWH_KMCH_ML_RW_PASSWORD@';
GRANT SELECT ON gold.* TO 'kmch_ml_rw'@'%';
-- kmch-bi: the three table-level INSERT grants moved to
-- sql/gold/20_grant_ml_writeback.sql, run by the pipeline after it creates
-- those tables. Here they failed on a brand-new volume (ERROR 1146: the
-- tables don't exist yet at first boot), which aborted this init script.

FLUSH PRIVILEGES;
