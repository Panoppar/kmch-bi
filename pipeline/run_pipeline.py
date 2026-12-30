"""
Orchestrates the Bronze -> Silver -> Gold pipeline for this warehouse's
live-API sources: NSO income, BMA community, DIW factory registry, DDS
disease ranking, HDC health-status (incl. 4 PM2.5-linked weekly reports),
Thailand admin-boundary reference data (dim_area input), and OSM/OSRM
hospital-access data. Plus file-based exceptions: kmch-ml's own
tambon-to-unit crosswalk (see docs/clinical-dwh.html, Gap 4),
needed to group dim_area's 7 Bangkok post-2019 khwaeng-split groups
correctly, and the DDS health-region PDF archive (skr6/skr13, 2022-2026),
used as a stand-in for the live DDS API while its backend stays down.

Usage (normally invoked via docker compose, not directly):
    docker compose run --rm elt-runner                                          # both domains
    docker compose run --rm elt-runner python run_pipeline.py --domain public    # government data
    docker compose run --rm elt-runner python run_pipeline.py --domain hospital  # csvdyn exports

kmch-bi: two domains share this warehouse. "public" is everything below
(clinical-dwh's pipeline, unchanged). "hospital" is the csvdyn de-identified
hospital reports, see hospital_pipeline.py. Both are incremental.

INCREMENTAL ARCHITECTURE (migrated 2026-11-03): the 5 live-API sources
(NSO/BMA/DIW/DDS/HDC) plus the new DDS health-region file source are no
longer a full refresh every run. Their Silver/Gold DDL is CREATE TABLE IF
NOT EXISTS (not DROP+CREATE) and their Python transforms are row-hash
delta detection (Bronze->Silver, skips rows already seen) + high-water-
mark-filtered SQL MERGE (Silver->Gold, upserts instead of drop-and-
recreate). See pipeline/transform_silver_api_*_incremental.py and
pipeline/transform_gold_all_sources_incremental.py. A cold start (empty
tables) behaves like the old full-load; every run after that only touches
delta rows, bounding memory and avoiding the OOM risk a full in-memory
Python dedup pass had on HDC's 160K+ EAV rows.

Everything else in this pipeline (geo_boundary, geo_access, dopa_population,
doe_migrant_worker, bma_zone_districts, OSRM, Gold dimensions, Gold
aggregates) is unchanged and still a full refresh each run -- that's a
deliberate scope boundary, not an oversight: those sources/tables were
never the OOM/duplication problem this migration solves, and dimensions
with incoming facts now preserved across runs had their own population
logic made idempotent (INSERT IGNORE / preload-existing) so they don't need
a DROP+CREATE to stay correct -- see transform_gold_dimensions.py's
_build_dim_date/_build_dim_geography/_build_dim_area.

Pruned on 2026-10-25/26 to cover only the live-API sources -- the
file-based Bronze/Silver sources and the old Gold layer (DOPA, HDC manual
exports, Lat Krabang, KMCH, factory_list, DDS health region, the old
file-based NSO, HDC region6_13, other_health, and every Gold dimension/
fact table, all of which depended on those sources) were removed on
explicit instruction. A new Gold layer was then built from scratch,
designed bottom-up from the KPI tree + dashboard design in
Excel\\KPI_Tree_and_Dashboard_Design.xlsx, then extended toward kmch-ml
input parity (dim_area, weekly HDC, hospital-access) on 2026-10-26. DDS
health region was re-introduced 2026-11-03 (file-based PDF archive, not the
original CSV source) as a stand-in while the live DDS API stays down. See
docs/clinical-dwh.html for verification status.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

import pymysql

SQL_ROOT = Path(__file__).parent / "sql"

DWH_HOST = os.environ["DWH_DB_HOST"]
DWH_PORT = int(os.environ["DWH_DB_PORT"])
DWH_USER = os.environ["DWH_DB_USER"]
DWH_PASSWORD = os.environ["DWH_DB_PASSWORD"]

BRONZE_SCRIPTS: list[str] = [
    "bronze/09_create_bronze_load_log.sql",
    # gold.pipeline_metadata holds every step's input signature (incremental.gated),
    # read from the Silver phase on -- so it must exist before Silver, not just
    # with the rest of Gold. IF NOT EXISTS: safe to run again in GOLD_SCRIPTS.
    "gold/00_create_gold_pipeline_metadata.sql",
    "bronze/10_create_bronze_api_sources.sql",
    "bronze/11_create_bronze_geo_boundary.sql",
    "bronze/12_create_bronze_geo_access.sql",
    "bronze/14_create_bronze_dopa_population.sql",
    "bronze/15_create_bronze_dds_health_region.sql",
    "bronze/16_create_bronze_doe_migrant_worker.sql",
    "bronze/17_create_bronze_bma_zone_districts.sql",
    "bronze/24_create_bronze_kmch_catchment_places.sql",
]
SILVER_SCRIPTS: list[str] = [
    "silver/18_create_silver_api_sources.sql",
    "silver/19_create_silver_geo_boundary.sql",
    "silver/20_create_silver_geo_access.sql",
    "silver/21_create_silver_dopa_population.sql",
    "silver/22_create_silver_dds_health_region.sql",
    "silver/23_create_silver_doe_migrant_worker.sql",
    "silver/24_create_silver_kmch_catchment_places.sql",
]
GOLD_SCRIPTS: list[str] = [
    "gold/00_create_gold_pipeline_metadata.sql",
    "gold/01_create_gold_dimensions.sql",
    "gold/02_create_gold_facts.sql",
    "gold/04_create_gold_area_dimension.sql",
    "gold/05_create_gold_hdc_weekly_facts.sql",
    "gold/06_create_gold_facility_access.sql",
    "gold/07_create_gold_tambon_xwalk.sql",
    "gold/08_create_gold_population_facts.sql",
    "gold/09_create_gold_industry_division.sql",
    "gold/10_create_gold_industrial_concentration.sql",
    "gold/11_create_gold_bma_zone.sql",
    "gold/12_create_gold_catchment_place.sql",
    "gold/13_create_gold_area_adjacency.sql",
    "gold/14_create_gold_ml_outputs.sql",
    "gold/15_create_gold_agg_area_profile.sql",
    "gold/16_create_gold_agg_segment_summary.sql",
    "gold/17_create_gold_agg_population_trend_by_tier.sql",
    "gold/18_create_gold_agg_migrant_by_zone_month.sql",
    "gold/19_create_gold_ml4_area_priority.sql",
    "gold/20_grant_ml_writeback.sql",
]


def wait_for_mysql(host: str, port: int, user: str, password: str, label: str, timeout_s: int = 60) -> None:
    deadline = time.time() + timeout_s
    last_error = None
    while time.time() < deadline:
        try:
            conn = pymysql.connect(host=host, port=port, user=user, password=password, connect_timeout=5)
            conn.close()
            print(f"[wait] {label} is ready")
            return
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            time.sleep(2)
    raise RuntimeError(f"{label} did not become ready within {timeout_s}s: {last_error}")


def run_live_source(label: str, ingest_fn, load_fn) -> None:
    """Live government APIs (NSO/BMA/DIW/DDS/HDC) can go down transiently and
    independently of this pipeline (confirmed live: DDS's own backend was
    returning a server-side DB-driver error on 2026-10-25, unrelated to any
    request this pipeline sends). One external outage must not abort the
    whole run for every other source, so a failure here is logged and the
    run moves on. Despite the name, also used for file-based sources (see
    the tambon-unit crosswalk call below) -- the same resilience applies:
    a missing/unreadable local file shouldn't abort every other source
    either. Each call site's own label says "live API" or "file-based"."""
    print(f"\n=== BRONZE: ingest + load {label} ===")
    try:
        ingest_fn()
        load_fn()
    except Exception as exc:  # noqa: BLE001
        print(f"[pipeline] WARNING: {label} failed, skipping ({type(exc).__name__}: {exc})", file=sys.stderr)


def run_sql_file(relative_path: str) -> None:
    sql_path = SQL_ROOT / relative_path
    print(f"[sql] executing {relative_path}")
    env = os.environ.copy()
    env["MYSQL_PWD"] = DWH_PASSWORD  # avoids exposing the password in argv/process list
    with open(sql_path, "rb") as f:
        subprocess.run(
            # --default-character-set=utf8mb4 is explicit, not relied on as a
            # client default -- confirmed by direct testing that MySQL's own
            # server-image mysql client defaults to latin1, which silently
            # corrupts Thai string-literal comparisons in WHERE/JOIN clauses
            # (observed: a working 17-candidate match dropped to 7 under the
            # wrong charset, with no error raised). This image's
            # default-mysql-client (Debian mariadb-client) happened to
            # default correctly, but that was never guaranteed by anything
            # in this file.
            ["mysql", "--default-character-set=utf8mb4", "-h", DWH_HOST, "-P", str(DWH_PORT), "-u", DWH_USER],
            stdin=f,
            env=env,
            check=True,
        )


def print_row_counts(schema: str, tables: list[str]) -> None:
    conn = pymysql.connect(host=DWH_HOST, port=DWH_PORT, user=DWH_USER, password=DWH_PASSWORD, database=schema)
    print(f"\n[summary] {schema} layer row counts")
    with conn.cursor() as cur:
        for table in tables:
            cur.execute(f"SELECT COUNT(*) FROM `{table}`")
            (count,) = cur.fetchone()
            print(f"  {schema}.{table:<28} {count}")
    conn.close()


def print_bronze_summary() -> None:
    print_row_counts("bronze", [
        "api_nso_income", "api_bma_community", "api_diw_factory",
        "api_dds_disease_ranking", "api_hdc_report_catalog", "api_hdc_observations",
        "dds_health_region_disease_report",
    ])
    print_row_counts("bronze", ["geo_boundary_subdistrict", "geo_boundary_district", "geo_boundary_polygon"])
    print_row_counts("bronze", ["geo_travel_matrix"])
    print_row_counts("bronze", ["dopa_population_year", "dopa_population_supplement"])
    print_row_counts("bronze", ["doe_migrant_worker_monthly"])
    print_row_counts("bronze", ["bma_zone_districts"])
    print_row_counts("bronze", ["kmch_catchment_places"])


def print_silver_summary() -> None:
    print_row_counts("silver", [
        "api_nso_income", "api_bma_community", "api_diw_factory",
        "api_dds_disease_ranking", "api_hdc_observations", "dds_health_region_disease_report",
    ])
    print_row_counts("silver", ["geo_boundary_subdistrict", "geo_boundary_district"])
    print_row_counts("silver", ["geo_travel_matrix"])
    print_row_counts("silver", ["dopa_population_by_unit_year"])
    print_row_counts("silver", ["doe_migrant_worker_permit_monthly"])
    print_row_counts("silver", ["kmch_catchment_places"])


def print_gold_summary() -> None:
    print_row_counts("gold", [
        "dim_date", "dim_geography", "dim_industry", "dim_hdc_report", "dim_disease", "dim_area",
        "dim_tambon_unit_xwalk", "dim_facility", "dim_industry_division", "dim_bma_zone",
        "dim_catchment_place",
    ])
    print_row_counts("gold", [
        "fact_income", "fact_factory", "fact_community_population",
        "fact_disease_ranking", "fact_hdc_observation", "fact_hdc_weekly_observation", "fact_hospital_access",
        "fact_population_by_area", "fact_migrant_worker_permit", "bridge_bma_zone_district",
    ])
    print_row_counts("gold", [
        "agg_industrial_concentration_by_unit_division", "agg_industrial_concentration_by_unit",
    ])
    print_row_counts("gold", [
        "agg_area_profile", "agg_segment_summary", "agg_population_trend_by_tier", "agg_migrant_by_zone_month",
    ])


def print_high_water_marks() -> None:
    import pipeline_metadata
    status = pipeline_metadata.get_metadata_status()
    if not status:
        print("\n[summary] no high-water marks recorded yet (first run)")
        return
    print("\n[summary] incremental high-water marks")
    for table, info in sorted(status.items()):
        print(f"  {table:<35} {info['last_batch_id']}")


GEO = ["geo_boundary_subdistrict", "geo_boundary_district", "geo_boundary_polygon"]
ALL_BRONZE = [
    "api_nso_income", "api_bma_community", "api_diw_factory", "api_dds_disease_ranking", "api_hdc_report_catalog",
    "api_hdc_observations", "dds_health_region_disease_report", *GEO, "geo_travel_matrix", "dopa_population_year",
    "dopa_population_supplement", "doe_migrant_worker_monthly", "bma_zone_districts", "kmch_catchment_places",
    "industrial_concentration_snapshot",
]
# The segmentation aggregates also read kmch-ml's write-back tables, which
# change when the ML project runs, not when this pipeline loads anything.
ML_OUTPUT_SIGNATURE = [
    "SELECT CONCAT(COALESCE(MAX(run_date), ''), ':', COUNT(*)) FROM gold.ml_area_profile_cluster",
    "SELECT CONCAT(COALESCE(MAX(run_date), ''), ':', COUNT(*)) FROM gold.ml_area_community_type",
]


def _swap_run(schema: str, specs: dict, fn) -> None:
    import incremental
    with incremental.swapped(schema, specs):
        fn()


def _factory_rows() -> int:
    import incremental
    conn = incremental.connect("gold")
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM fact_factory")
            return cur.fetchone()[0]
    finally:
        conn.close()


def _prune_closed_factories() -> None:
    """fact_factory is upserted from Silver's new rows only, so a factory that
    left DIW's registry would stay counted forever. Silver mirrors the current
    registry (see incremental.prune_superseded), so drop Gold rows whose reg_no
    it no longer has. Skipped if Silver is empty (never wipe on a DIW outage)."""
    import incremental
    conn = incremental.connect("gold")
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM silver.api_diw_factory")
        if cur.fetchone()[0] == 0:
            print("[pipeline] silver.api_diw_factory is empty, fact_factory prune skipped")
        else:
            n = cur.execute("DELETE f FROM fact_factory f WHERE NOT EXISTS "
                            "(SELECT 1 FROM silver.api_diw_factory s WHERE s.reg_no = f.reg_no)")
            print(f"[incremental] gold.fact_factory: -{n} factories no longer in the DIW registry")
    conn.commit()
    conn.close()


def segmentation_step() -> None:
    """Gold segmentation aggregates (agg_area_profile etc.). They read the
    kmch-ml write-back tables too, so the step is also re-run on its own after
    an ML run (run_pipeline.segmentation_step()) -- it runs only if its inputs,
    including the latest ML run_date, changed."""
    import incremental as inc
    import transform_gold_segmentation
    inc.gated("agg_segmentation", lambda: _swap_run("gold", {
        "agg_area_profile": ["area_key"], "agg_segment_summary": ["ml_cluster_id"],
        "agg_population_trend_by_tier": ["catchment_tier", "year_ce"],
        "agg_migrant_by_zone_month": ["zone_key", "year_ce", "month_num"]}, transform_gold_segmentation.run),
        ALL_BRONZE, ML_OUTPUT_SIGNATURE + [
            "SELECT IF(COUNT(*) > 0, 'live', 'snapshot') FROM gold.fact_factory",
            # it also reads the industrial-concentration aggregates
            "SELECT CONCAT(COUNT(*), ':', COALESCE(SUM(industrial_concentration), 0), ':', "
            "COALESCE(SUM(factories_registered), 0)) FROM gold.agg_industrial_concentration_by_unit",
        ])


def run_hospital() -> None:
    """csvdyn hospital exports: landing zone -> Bronze -> Silver -> Gold (hospital_pipeline.py).
    Needs only bronze.load_log and gold.pipeline_metadata from the shared DDL."""
    print("\n=== HOSPITAL DOMAIN ===")
    run_sql_file("bronze/09_create_bronze_load_log.sql")
    run_sql_file("gold/00_create_gold_pipeline_metadata.sql")
    import hospital_pipeline
    hospital_pipeline.run()


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--domain", choices=["all", "public", "hospital"], default="all")
    domain = ap.parse_args().domain
    wait_for_mysql(DWH_HOST, DWH_PORT, DWH_USER, DWH_PASSWORD, "warehouse-db")
    if domain in ("all", "hospital"):
        run_hospital()
    if domain in ("all", "public"):
        run_public()
    print("\n[pipeline] completed successfully")


def run_public() -> None:
    print("\n=== BRONZE: create tables ===")
    for script in BRONZE_SCRIPTS:
        run_sql_file(script)

    import ingest_api_nso, extract_load_api_nso
    run_live_source("live NSO income API", ingest_api_nso.run, extract_load_api_nso.run)

    import ingest_api_bma, extract_load_api_bma
    run_live_source("live BMA community API", ingest_api_bma.run, extract_load_api_bma.run)

    import ingest_api_diw, extract_load_api_diw
    run_live_source("live DIW factory registry API", ingest_api_diw.run, extract_load_api_diw.run)

    import ingest_api_dds, extract_load_api_dds
    run_live_source("live DDS disease ranking API", ingest_api_dds.run, extract_load_api_dds.run)

    import ingest_file_dds_health_region, extract_load_file_dds_health_region
    run_live_source("file-based DDS health-region PDF archive (skr6/skr13, stand-in while the live API is down)",
                     ingest_file_dds_health_region.run, extract_load_file_dds_health_region.run)

    import ingest_api_hdc, extract_load_api_hdc
    run_live_source("live HDC health-status API", ingest_api_hdc.run, extract_load_api_hdc.run)

    import ingest_api_geo_boundary, extract_load_api_geo_boundary
    run_live_source("live Thailand admin-boundary reference (dim_area input)",
                     ingest_api_geo_boundary.run, extract_load_api_geo_boundary.run)

    # Must run after geo_boundary above -- resolves unit_codes directly from
    # bronze.geo_boundary_{subdistrict,polygon} (see
    # extract_load_api_dopa_population.py's docstring for why this reads
    # Bronze instead of Gold; derivation replaced an externally-supplied
    # xwalk_tambon_unit.csv 2026-11-03, see _build_dim_area's docstring).
    import ingest_api_dopa_population, extract_load_api_dopa_population
    run_live_source("live DOPA population (kmch-ml input-parity gap 1)",
                     ingest_api_dopa_population.run, extract_load_api_dopa_population.run)

    import ingest_file_dopa_population, extract_load_file_dopa_population
    run_live_source("file-based DOPA population supplement (2560-2564 backfill, kmch-ml input-parity gap 1)",
                     ingest_file_dopa_population.run, extract_load_file_dopa_population.run)

    import ingest_api_doe_migrant_worker, extract_load_api_doe_migrant_worker
    run_live_source("live DOE migrant worker permit monthly PDF (kmch-ml input-parity gap 2)",
                     ingest_api_doe_migrant_worker.run, extract_load_api_doe_migrant_worker.run)

    import ingest_file_bma_zone_districts, extract_load_file_bma_zone_districts
    run_live_source("file-based BMA zone-district mapping (static geography, dim_bma_zone input)",
                     ingest_file_bma_zone_districts.run, extract_load_file_bma_zone_districts.run)

    import ingest_file_kmch_catchment_places, extract_load_file_kmch_catchment_places
    run_live_source("file-based KMCH catchment places list (dim_catchment_place input)",
                     ingest_file_kmch_catchment_places.run, extract_load_file_kmch_catchment_places.run)

    print("\n=== SILVER: create tables + transform ===")
    for script in SILVER_SCRIPTS:
        run_sql_file(script)

    import load_file_industrial_snapshot
    run_live_source("file-based industrial-concentration snapshot (fallback while DIW is down)",
                    load_file_industrial_snapshot.ingest, lambda: None)

    print("\n=== SILVER: incremental -- each step runs only if its Bronze inputs changed ===")
    import incremental as inc
    import transform_silver_api_nso_incremental, transform_silver_api_bma_incremental
    import transform_silver_api_diw_incremental, transform_silver_api_dds_incremental
    import transform_silver_dds_health_region_incremental, transform_silver_api_hdc_incremental
    import transform_silver_geo_boundary, transform_silver_dopa_population
    import transform_silver_doe_migrant_worker, transform_silver_kmch_catchment_places
    # row-hash delta (+ pruning of superseded rows)
    inc.gated("silver_api_nso_income", transform_silver_api_nso_incremental.run, ["api_nso_income"])
    inc.gated("silver_api_bma_community", transform_silver_api_bma_incremental.run, ["api_bma_community"])
    inc.gated("silver_api_diw_factory", transform_silver_api_diw_incremental.run, ["api_diw_factory"])
    inc.gated("silver_api_dds_disease_ranking", transform_silver_api_dds_incremental.run, ["api_dds_disease_ranking"])
    inc.gated("silver_dds_health_region", transform_silver_dds_health_region_incremental.run,
              ["dds_health_region_disease_report"])
    inc.gated("silver_api_hdc_observations", transform_silver_api_hdc_incremental.run, ["api_hdc_observations"])
    # whole-table builders -> staging swap + natural-key sync
    inc.gated("silver_geo_boundary", lambda: _swap_run("silver", {
        "geo_boundary_subdistrict": ["subdistrict_code"], "geo_boundary_district": ["district_code"]},
        transform_silver_geo_boundary.run), GEO)
    # must run before transform_gold_dimensions.run() -- _build_dim_date reads its year_ce range
    inc.gated("silver_dopa_population", lambda: _swap_run("silver", {
        "dopa_population_by_unit_year": ["unit_code", "year_ce"]}, transform_silver_dopa_population.run),
        ["dopa_population_year", "dopa_population_supplement"] + GEO)
    inc.gated("silver_doe_migrant_worker", lambda: _swap_run("silver", {
        "doe_migrant_worker_permit_monthly": ["zone_id", "report_year_ce", "report_month_num", "permit_category",
                                              "nationality"]}, transform_silver_doe_migrant_worker.run),
        ["doe_migrant_worker_monthly"])
    inc.gated("silver_kmch_catchment_places", lambda: _swap_run("silver", {
        "kmch_catchment_places": ["category", "place_name_th", "address", "subdistrict", "district", "province"]},
        transform_silver_kmch_catchment_places.run), ["kmch_catchment_places"])

    print("\n=== GOLD: create tables ===")
    for script in GOLD_SCRIPTS:
        run_sql_file(script)

    print("\n=== GOLD: build dimensions ===")
    import transform_gold_dimensions
    transform_gold_dimensions.run()

    # OSRM needs gold.dim_area's unit centroids as its source points (a real
    # dependency, not an ordering convenience) -- ingest + Bronze shred +
    # Silver transform for the travel matrix specifically happen here,
    # between Gold dimensions and Gold facts, not in the earlier Bronze/
    # Silver phases alongside every other source.
    import ingest_api_osrm, extract_load_api_osrm, transform_silver_geo_access
    run_live_source("live OSRM hospital travel matrix", ingest_api_osrm.run, extract_load_api_osrm.run)
    inc.gated("silver_geo_travel_matrix", lambda: _swap_run("silver", {
        "geo_travel_matrix": ["source_unit_code", "destination_id"]}, transform_silver_geo_access.run_travel_matrix),
        ["geo_travel_matrix"])

    print("\n=== GOLD: build facts (incremental: high-water mark filter + SQL MERGE) ===")
    import transform_gold_all_sources_incremental
    transform_gold_all_sources_incremental.run()

    print("\n=== GOLD: prune factories no longer in DIW's registry ===")
    _prune_closed_factories()

    print("\n=== GOLD: extended facts (incremental: gated + staging swap + natural-key sync) ===")
    import transform_gold_facts_extended as fx
    s_conn, g_conn = fx._connect("silver"), fx._connect("gold")
    try:
        inc.gated("fact_hdc_weekly_observation", lambda: _swap_run("gold", {
            "fact_hdc_weekly_observation": ["report_key", "date_key", "zone", "record_index", "metric_variant",
                                            "week_number"]},
            lambda: fx._build_fact_hdc_weekly(s_conn, g_conn)), ["api_hdc_observations", "api_hdc_report_catalog"])
        inc.gated("fact_hospital_access", lambda: _swap_run("gold", {
            "fact_hospital_access": ["area_key", "facility_key"]},
            lambda: fx._build_fact_hospital_access(s_conn, g_conn)), ["geo_travel_matrix"] + GEO)
        inc.gated("fact_population_by_area", lambda: _swap_run("gold", {
            "fact_population_by_area": ["area_key", "date_key"]},
            lambda: fx._build_fact_population_by_area(s_conn, g_conn)),
            ["dopa_population_year", "dopa_population_supplement"] + GEO)
        inc.gated("fact_migrant_worker_permit", lambda: _swap_run("gold", {
            "fact_migrant_worker_permit": ["zone_key", "date_key", "report_month_num", "permit_category", "nationality"]},
            lambda: fx._build_fact_migrant_worker_permit(s_conn, g_conn)),
            ["doe_migrant_worker_monthly", "bma_zone_districts"] + GEO)
    finally:
        s_conn.close(); g_conn.close()

    print("\n=== GOLD: industrial concentration (kmch-ml feature input) ===")
    import transform_gold_industrial_concentration, load_file_industrial_snapshot
    # Live DIW when fact_factory has rows; otherwise the October 2026 snapshot
    # (see load_file_industrial_snapshot.py). Which one is part of the step's
    # signature, so the switch back to live DIW triggers a rebuild.
    inc.gated("agg_industrial_concentration", lambda: _swap_run("gold", {
        "agg_industrial_concentration_by_unit_division": ["area_key", "division_code"],
        "agg_industrial_concentration_by_unit": ["area_key"]},
        transform_gold_industrial_concentration.run if _factory_rows() else load_file_industrial_snapshot.build),
        ["api_diw_factory", "industrial_concentration_snapshot"] + GEO,
        ["SELECT IF(COUNT(*) > 0, 'live', 'snapshot') FROM gold.fact_factory"])

    print("\n=== GOLD: segmentation aggregates (Metabase dashboards) ===")
    segmentation_step()

    print_bronze_summary()
    print_silver_summary()
    print_gold_summary()
    print_high_water_marks()


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        print(f"[pipeline] FAILED running SQL script (exit {exc.returncode})", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:  # noqa: BLE001
        print(f"[pipeline] FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
