"""Hospital domain (csvdyn de-identified exports): landing zone -> Bronze ->
Silver -> Gold, incremental, on the same machinery as the public domain
(incremental.py: bronze.load_log, gated steps, staging swap + natural-key sync).

Where the files come from
    Staff de-identify a hospital report with the csvdyn desktop app, which
    writes <stem>.processed.csv + <stem>.manifest.json. Until the upload page
    is rebuilt (TODO.md), the pair is put into the landing zone with
    land_hospital_file.py, under
        hospital/incoming/<rule>/<stem>__<YYYYMMDD>_<sha8>.processed.csv
        hospital/incoming/<rule>/<stem>__<YYYYMMDD>_<sha8>.manifest.json
    The landing zone keeps every version; identical bytes are stored once.

Bronze (per landed file)
    Every pair is re-validated here, server-side, with the same five checks
    the old upload-web page made (pairing, known rule, sha256, exact header,
    hashed columns really hashed) -- using csvdyn's own code from the pinned
    vendor/csvdyn submodule. A file that fails is recorded in
    bronze.hospital_rejected_file and never loaded.
    A new version of a file replaces the rows of the older version:
      * monthly revenue reports: same rule + same report month;
      * every other report: same rule + same file stem.
    Files with different stems are kept side by side (union).

Silver (dedupe by key, newest file wins)
    bronze.vw_hosp_current_<rule> keeps one row per natural key (KEYS below),
    taken from the most recently loaded file, so overlapping exports neither
    double count nor lose rows that only one export has. Pre-summed reports
    with no event id (top diagnoses, drug dispensing) are identified by
    (file, row) instead.

Gold
    Same table names and columns as csvdyn's gold, except the daily
    calendar, which is gold.dim_day here (gold.dim_date is the public
    domain's yearly dimension). Reference seeds (ICD-10, 506 diseases,
    dangerous diseases) load from vendor/csvdyn and reload only when the
    seed file changes.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import sys
from pathlib import Path

import incremental as inc
import landing_store

VENDOR = Path(os.environ.get("CSVDYN_VENDOR_DIR", "/app/vendor/csvdyn"))
sys.path.insert(0, str(VENDOR))

from csvdyn.config import load_ruleset  # noqa: E402
from csvdyn.hashing import SHA256_HEX_LEN, is_valid_hex_string_or_empty  # noqa: E402

SQL_DIR = Path(__file__).parent / "sql" / "hospital"
# copied from csvdyn data_platform/pipeline/sql/gold (tag data-platform-final), byte for byte
SEED_DIR = SQL_DIR / "seeds"
SEED_FILES = ["03_dim_disease_506.sql", "04_dim_dangerous_disease.sql", "19_dim_icd10.sql"]
PREFIX = "hospital/incoming/"

# Natural key of each report, on its raw Bronze columns. None = pre-summed
# report without an event id: identified by (file, row), one version per stem.
KEYS: dict[str, list[str] | None] = {
    "appointment_list": ["hn", "date", "time"],
    "appointment_list_noshow": ["hn", "date", "time"],
    "appointment_not_arrive": ["hn", "appointment_date"],
    "outpatientstatistics": ["vn", "icd10"],
    "referoutstatistic": ["vn_an", "refer_date", "refer_to"],
    "revisit_48hr": ["vn"],
    "revisit_72hr": ["revisit_vn"],
    "readmit_28day": ["an"],
    "readmit_24hr": ["vn"],
    "discharged_patient_list": ["an"],
    "patient_on_wards": ["date", "an"],
    "patient_waiting_time_statistics_op": ["hn", "visit_date", "regis"],
    "revenuebypayoropd": ["_report_month", "payor_name"],
    "revenuebypayoripd": ["_report_month", "payor_name"],
    "topdiagnosisreport": None,
    "top10_diagnosis_ipd": None,
    "drugdispense_by_benefits": None,
}
SNAPSHOT = ("src_file", "src_row")

# (sql file, table, natural key in that table, upstream bronze tables)
SILVER_STEPS = [
    ("01_appointment_list.sql", "appointment_list", ["hn", "date", "time"], ["appointment_list"]),
    ("02_appointment_list_noshow.sql", "appointment_list_noshow", ["hn", "date", "time"], ["appointment_list_noshow"]),
    ("03_drugdispense_by_benefits.sql", "drugdispense_by_benefits", list(SNAPSHOT), ["drugdispense_by_benefits"]),
    ("04_outpatientstatistics.sql", "outpatientstatistics", ["vn", "icd10"], ["outpatientstatistics"]),
    ("05_referoutstatistic.sql", "referoutstatistic", ["vn_an", "refer_date", "refer_to"], ["referoutstatistic"]),
    ("06_topdiagnosisreport.sql", "topdiagnosisreport", list(SNAPSHOT), ["topdiagnosisreport"]),
    ("07_top10_diagnosis_ipd.sql", "top10_diagnosis_ipd", list(SNAPSHOT), ["top10_diagnosis_ipd"]),
    ("08_revisit_48hr.sql", "revisit_48hr", ["vn"], ["revisit_48hr"]),
    ("09_revisit_72hr.sql", "revisit_72hr", ["revisit_vn"], ["revisit_72hr"]),
    ("10_appointment_not_arrive.sql", "appointment_not_arrive", ["hn", "appointment_date"], ["appointment_not_arrive"]),
    ("11_patient_on_wards.sql", "patient_on_wards", ["date", "an"], ["patient_on_wards"]),
    ("12_readmit_28day.sql", "readmit_28day", ["an"], ["readmit_28day"]),
    ("13_readmit_24hr.sql", "readmit_24hr", ["vn"], ["readmit_24hr"]),
    ("14_discharged_patient_list.sql", "discharged_patient_list", ["an"], ["discharged_patient_list"]),
    ("15_patient_waiting_time_statistics_op.sql", "patient_waiting_time_statistics_op", ["hn", "visit_date", "regis"],
     ["patient_waiting_time_statistics_op"]),
    ("16_revenue_by_payor_opd.sql", "revenue_by_payor_opd", ["report_month", "payor_name"], ["revenuebypayoropd"]),
    ("17_revenue_by_payor_ipd.sql", "revenue_by_payor_ipd", ["report_month", "payor_name"], ["revenuebypayoripd"]),
]

OPD, IPD, DIS = ["outpatientstatistics"], ["patient_on_wards"], ["discharged_patient_list"]
REV = ["revenuebypayoropd", "revenuebypayoripd"]
SEEDS = [f"seed:{f}" for f in SEED_FILES]  # seed signatures, see _seed_signature_sql
GOLD_STEPS = [
    ("01_dim_day.sql", "dim_day", ["date"], []),
    ("02_dim_hour.sql", "dim_hour", ["hour_of_day"], []),
    ("20_dim_diagnosis.sql", "dim_diagnosis", ["icd10"], OPD + IPD + ["topdiagnosisreport", "top10_diagnosis_ipd"] + SEEDS),
    ("21_dim_patient.sql", "dim_patient", ["hn"], OPD + IPD + DIS),
    ("30_fact_opd_visit.sql", "fact_opd_visit", ["vn", "icd10"], OPD),
    ("31_fact_ipd_admission.sql", "fact_ipd_admission", ["date", "an"], IPD),
    ("32_fact_ipd_discharge.sql", "fact_ipd_discharge", ["an"], DIS),
    ("33_fact_appointment.sql", "fact_appointment", ["hn", "date", "time"], ["appointment_list"]),
    ("34_fact_appointment_noshow.sql", "fact_appointment_noshow", ["hn", "date", "time"], ["appointment_list_noshow"]),
    ("35_fact_appointment_not_arrive.sql", "fact_appointment_not_arrive", ["hn", "appointment_date"],
     ["appointment_not_arrive"]),
    ("36_fact_drug_dispense.sql", "fact_drug_dispense", list(SNAPSHOT), ["drugdispense_by_benefits"]),
    ("37_fact_referral.sql", "fact_referral", ["vn_an", "refer_date", "refer_to"], ["referoutstatistic"]),
    ("38_fact_revisit_48hr.sql", "fact_revisit_48hr", ["vn"], ["revisit_48hr"]),
    ("39_fact_revisit_72hr.sql", "fact_revisit_72hr", ["revisit_vn"], ["revisit_72hr"]),
    ("40_fact_readmit_24hr.sql", "fact_readmit_24hr", ["vn"], ["readmit_24hr"]),
    ("41_fact_readmit_28day.sql", "fact_readmit_28day", ["an"], ["readmit_28day"]),
    ("42_fact_opd_waiting_time.sql", "fact_opd_waiting_time", ["hn", "visit_date", "regis"],
     ["patient_waiting_time_statistics_op"]),
    ("43_fact_disease_event.sql", "fact_disease_event", ["source", "visit_key", "visit_date", "icd10"], OPD + IPD),
    ("44_fact_revenue_by_payor.sql", "fact_revenue_by_payor", ["care_type", "report_month", "payor_name"], REV),
    ("50_agg_opd_visit_daily.sql", "agg_opd_visit_daily", ["date", "fiscal_year"], OPD),
    ("51_agg_ipd_census_daily.sql", "agg_ipd_census_daily", ["date"], IPD + DIS),
    ("52_agg_revenue_monthly.sql", "agg_revenue_monthly", ["care_type", "report_month"], REV),
    ("53_agg_top_diagnosis_opd.sql", "agg_top_diagnosis_opd", list(SNAPSHOT), ["topdiagnosisreport"]),
    ("54_agg_top_diagnosis_ipd.sql", "agg_top_diagnosis_ipd", list(SNAPSHOT), ["top10_diagnosis_ipd"]),
]

_MONTH_RE = re.compile(r"(?<!\d)(20\d{2})-(0[1-9]|1[0-2])(?!\d)")


def log(msg: str) -> None:
    print(f"[hospital] {msg}", flush=True)


# ------------------------------------------------------------------ SQL ---

def _split(path: Path) -> tuple[str, str]:
    text = path.read_text(encoding="utf-8")
    ddl, _, build = text.partition("-- @build")
    return ddl, build


def _statements(sql: str) -> list[str]:
    """Same splitting as csvdyn's db.run_sql_file (the seed files were written
    for it): drop '--' comments, then split on ';'."""
    lines = [ln[: ln.find("--")] if "--" in ln else ln for ln in sql.splitlines()]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]


def _execute(conn, sql: str) -> None:
    with conn.cursor() as cur:
        for stmt in _statements(sql):
            cur.execute(stmt)
    conn.commit()


# --------------------------------------------------------------- Bronze ---

def _bronze_ddl(ruleset) -> list[str]:
    """One VARCHAR table per csvdyn rule, generated from rules.yaml (same
    layout as csvdyn's bronze_schema.py), plus the rejection register."""
    meta = """
    _bronze_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    _object_key VARCHAR(512) NOT NULL,
    _source_filename VARCHAR(255) NOT NULL,
    _source_sha256 CHAR(64) NOT NULL,
    _output_sha256 CHAR(64) NOT NULL,
    _config_version VARCHAR(32) NOT NULL,
    _hash_scheme_version VARCHAR(64) NOT NULL,
    _program_version VARCHAR(32) NOT NULL,
    _rows_in INT NOT NULL,
    _rows_out INT NOT NULL,
    _rows_rejected INT NOT NULL,
    _manifest_timestamp VARCHAR(32) NOT NULL,
    _ingested_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _row_num INT NOT NULL,
    _report_month DATE NULL"""
    out = []
    for rule in ruleset.rules:
        cols = ",\n    ".join(f"`{c}` VARCHAR(512)" for c in rule.output_columns())
        out.append(f"""CREATE TABLE IF NOT EXISTS bronze.`{rule.name}` (
    {cols},{meta},
    KEY ix_object_key (_object_key(255))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""")
    out.append("""CREATE TABLE IF NOT EXISTS bronze.hospital_rejected_file (
    source_key   VARCHAR(255) PRIMARY KEY,
    rule_name    VARCHAR(128),
    reason       VARCHAR(500) NOT NULL,
    rejected_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""")
    return out


def _current_views() -> list[str]:
    """bronze.vw_hosp_current_<rule>: one row per natural key, from the most
    recently loaded file (highest _bronze_id). Snapshot reports pass through."""
    out = []
    for rule, keys in KEYS.items():
        if keys is None:
            body = f"SELECT * FROM bronze.`{rule}`"
        else:
            part = ", ".join(f"`{k}`" for k in keys)
            body = (f"SELECT * FROM (SELECT b.*, ROW_NUMBER() OVER (PARTITION BY {part} ORDER BY b._bronze_id DESC) "
                    f"AS _rn FROM bronze.`{rule}` b) x WHERE x._rn = 1")
        out.append(f"CREATE OR REPLACE VIEW bronze.`vw_hosp_current_{rule}` AS {body}")
    return out


def _version_group(rule, manifest: dict, key: str) -> str:
    """Which earlier files a newly landed file replaces in Bronze."""
    if rule.requires_report_month:
        return f"{rule.name}@{manifest['report_month']}"
    return inc.stem_of(key)


def report_month_for(rule, manifest: dict) -> str | None:
    """'YYYY-MM' for rules whose CSV has no date column. Taken from the
    manifest (land_hospital_file.py --month), else from the original file
    name, e.g. revenuebypayoropd_2026-01.csv."""
    if manifest.get("report_month"):
        return manifest["report_month"]
    m = _MONTH_RE.search(manifest.get("source_filename", ""))
    return f"{m.group(1)}-{m.group(2)}" if m else None


def validate(ruleset, csv_bytes: bytes, manifest: dict):
    """The five checks upload-web made, now run by the pipeline. -> (rule, rows) or raises ValueError."""
    rule = next((r for r in ruleset.rules if r.name == manifest.get("rule")), None)
    if rule is None:
        raise ValueError(f"unknown rule {manifest.get('rule')!r} in manifest")
    if hashlib.sha256(csv_bytes).hexdigest() != manifest.get("output_sha256"):
        raise ValueError("csv sha256 does not match the manifest's output_sha256")
    reader = csv.DictReader(io.StringIO(csv_bytes.decode("utf-8")))
    expected = rule.output_columns()
    if set(reader.fieldnames or []) != set(expected):
        raise ValueError(f"header {reader.fieldnames} is not the rule's output columns {expected}")
    rows = list(reader)
    argon2_hex_len = ruleset.argon2.hash_len * 2
    for i, row in enumerate(rows, start=1):
        for col in rule.must_hash:
            hex_len = SHA256_HEX_LEN if rule.mode_for_target(col) == "sha256" else argon2_hex_len
            if not is_valid_hex_string_or_empty(row.get(col, ""), hex_len):
                raise ValueError(f"row {i}: column {col!r} is not hashed")
    if rule.requires_report_month:
        month = report_month_for(rule, manifest)
        if not month:
            raise ValueError("report needs a month: land it with --month YYYY-MM")
        manifest["report_month"] = month
    return rule, rows


def _pairs(keys: list[str]) -> list[tuple[str, str]]:
    csvs = {k[: -len(".processed.csv")]: k for k in keys if k.endswith(".processed.csv")}
    out = []
    for k in sorted(keys):
        if k.endswith(".manifest.json"):
            base = k[: -len(".manifest.json")]
            if base in csvs:
                out.append((csvs[base], k))
            else:
                log(f"waiting for the csv of {k}")
    return out


def _rejected(conn) -> set[str]:
    with conn.cursor() as cur:
        cur.execute("SELECT source_key FROM bronze.hospital_rejected_file")
        return {k for (k,) in cur.fetchall()}


def load_bronze(ruleset) -> int:
    """Load every landed pair not yet in bronze.load_log. -> files loaded."""
    landing_store.ensure_bucket()
    s3, bucket = landing_store._client(), landing_store._bucket()
    keys = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=PREFIX):
        keys += [o["Key"] for o in page.get("Contents", [])]
    conn = inc.connect("bronze")
    loaded = 0
    try:
        rejected = _rejected(conn)
        pairs = [(c, m) for c, m in _pairs(keys) if c not in rejected]
        by_rule: dict[str, list[tuple[str, str]]] = {}
        for c, m in pairs:
            by_rule.setdefault(c[len(PREFIX):].split("/", 1)[0], []).append((c, m))
        for rule_dir, rule_pairs in sorted(by_rule.items()):
            pending = set(inc.pending_keys(conn, rule_dir, [c for c, _ in rule_pairs]))
            for csv_key, manifest_key in rule_pairs:
                if csv_key not in pending:
                    continue
                csv_bytes = s3.get_object(Bucket=bucket, Key=csv_key)["Body"].read()
                manifest = json.loads(s3.get_object(Bucket=bucket, Key=manifest_key)["Body"].read().decode("utf-8"))
                try:
                    rule, rows = validate(ruleset, csv_bytes, manifest)
                    if rule.name != rule_dir:
                        raise ValueError(f"landed under {rule_dir}/ but the manifest says rule {rule.name!r}")
                except ValueError as exc:
                    with conn.cursor() as cur:
                        cur.execute("INSERT IGNORE INTO bronze.hospital_rejected_file (source_key, rule_name, reason) "
                                    "VALUES (%s,%s,%s)", (csv_key, manifest.get("rule"), str(exc)[:500]))
                    conn.commit()
                    log(f"REJECTED {csv_key}: {exc}")
                    continue
                _insert_file(conn, rule, csv_key, manifest, rows)
                loaded += 1
    finally:
        conn.close()
    return loaded


def _insert_file(conn, rule, csv_key: str, manifest: dict, rows: list[dict]) -> None:
    table = rule.name
    group = _version_group(rule, manifest, csv_key)
    report_month = f"{manifest['report_month']}-01" if manifest.get("report_month") else None
    cols = rule.output_columns()
    meta = ["_object_key", "_source_filename", "_source_sha256", "_output_sha256", "_config_version",
            "_hash_scheme_version", "_program_version", "_rows_in", "_rows_out", "_rows_rejected",
            "_manifest_timestamp", "_row_num", "_report_month"]
    sql = (f"INSERT INTO bronze.`{table}` ({', '.join(f'`{c}`' for c in cols + meta)}) "
           f"VALUES ({', '.join(['%s'] * (len(cols) + len(meta)))})")
    values = [[row.get(c, "") for c in cols] + [
        csv_key, manifest.get("source_filename", ""), manifest.get("source_sha256", ""), manifest["output_sha256"],
        manifest.get("config_version", ""), manifest.get("hash_scheme_version", ""),
        manifest.get("program_version", ""), manifest.get("rows_in", 0), manifest.get("rows_out", 0),
        manifest.get("rows_rejected", 0), manifest.get("timestamp", ""), i, report_month,
    ] for i, row in enumerate(rows, start=1)]
    with conn.cursor() as cur:
        # replace the rows an older version of this file loaded
        if rule.requires_report_month:
            replaced = cur.execute(f"DELETE FROM bronze.`{table}` WHERE `_report_month` <=> %s", (report_month,))
        else:
            cur.execute(f"SELECT DISTINCT `_object_key` FROM bronze.`{table}`")
            old = [k for (k,) in cur.fetchall() if k != csv_key and inc.stem_of(k) == group]
            replaced = sum(cur.execute(f"DELETE FROM bronze.`{table}` WHERE `_object_key` = %s", (k,)) for k in old)
        for i in range(0, len(values), 1000):
            cur.executemany(sql, values[i:i + 1000])
        inc.log_load(cur, table, csv_key, manifest["output_sha256"], len(values))
    conn.commit()
    log(f"loaded {csv_key}: {len(values)} rows -> bronze.{table}" + (f" (replaced {replaced} older rows)" if replaced else ""))


# ---------------------------------------------------------- Silver/Gold ---

def _seed_signature_sql(seed: str) -> str:
    return f"SELECT COALESCE(MAX(last_batch_id), '') FROM gold.pipeline_metadata WHERE target_table = 'step:{seed}'"


def _load_seeds() -> None:
    """ICD-10 / 506 / dangerous-disease reference tables, from
    sql/hospital/seeds. Reloaded (TRUNCATE + INSERT, as written) only when the
    file's sha256 changes; the hash is also the signature dim_diagnosis reads."""
    conn = inc.connect("gold")
    try:
        for name in SEED_FILES:
            path = SEED_DIR / name
            sha = hashlib.sha256(path.read_bytes()).hexdigest()[:24]
            step = f"seed:{name}"
            if not inc.should_run(conn, step, sha):
                continue
            _execute(conn, path.read_text(encoding="utf-8"))
            inc.mark_done(conn, step, sha)
            log(f"seed {name} loaded")
    finally:
        conn.close()


def _ensure_key_index(conn, schema: str, table: str, keys: list[str]) -> None:
    """Index the natural key, so the sync's join is not a full scan per row.
    The staging copy (CREATE TABLE ... LIKE) inherits it."""
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM information_schema.statistics WHERE table_schema = %s "
                    "AND table_name = %s AND index_name = 'ix_natural_key'", (schema, table))
        if cur.fetchone()[0] == 0:
            cur.execute(f"ALTER TABLE `{schema}`.`{table}` ADD INDEX ix_natural_key "
                        f"({', '.join(f'`{k}`' for k in keys)})")
    conn.commit()


def _build_step(layer: str, sql_file: str, table: str, keys: list[str]) -> None:
    _, build = _split(SQL_DIR / layer / sql_file)

    def fn():
        conn = inc.connect(layer)
        try:
            _execute(conn, build)
        finally:
            conn.close()
    with inc.swapped(layer, {table: keys}, label="hospital"):
        fn()


def _signature_inputs(inputs: list[str]) -> tuple[list[str], list[str]]:
    bronze = [t for t in inputs if not t.startswith("seed:")]
    extra = [_seed_signature_sql(t) for t in inputs if t.startswith("seed:")]
    return bronze, extra


def run() -> None:
    ruleset = load_ruleset(VENDOR / "config" / "rules.yaml")
    missing = set(KEYS) ^ {r.name for r in ruleset.rules}
    if missing:
        raise RuntimeError(f"rules.yaml and hospital_pipeline.KEYS disagree on: {sorted(missing)}")

    log("=== BRONZE: tables + views ===")
    conn = inc.connect("bronze")
    try:
        _execute(conn, ";\n".join(_bronze_ddl(ruleset)))
        _execute(conn, ";\n".join(_current_views()))
    finally:
        conn.close()
    log(f"{load_bronze(ruleset)} new file(s) loaded")

    log("=== SILVER ===")
    conn = inc.connect("silver")
    try:
        for f, table, keys, _ in SILVER_STEPS:
            _execute(conn, _split(SQL_DIR / "silver" / f)[0])
            _ensure_key_index(conn, "silver", table, keys)
    finally:
        conn.close()
    for f, table, keys, inputs in SILVER_STEPS:
        inc.gated(f"hospital_silver_{table}", lambda f=f, t=table, k=keys: _build_step("silver", f, t, k), inputs)

    log("=== GOLD ===")
    _load_seeds()
    conn = inc.connect("gold")
    try:
        for f, table, keys, _ in GOLD_STEPS:
            _execute(conn, _split(SQL_DIR / "gold" / f)[0])
            _ensure_key_index(conn, "gold", table, keys)
    finally:
        conn.close()
    for f, table, keys, inputs in GOLD_STEPS:
        bronze, extra = _signature_inputs(inputs)
        inc.gated(f"hospital_gold_{table}", lambda f=f, t=table, k=keys: _build_step("gold", f, t, k), bronze, extra)
    log("done")
