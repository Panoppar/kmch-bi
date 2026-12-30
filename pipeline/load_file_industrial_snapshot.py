"""Fallback source for the industrial-concentration tables: an October 2026
snapshot of them, used only while gold.fact_factory is empty.

Why it exists: on 2026-12-30 DIW's factory download (results3.asp) returned
HTTP 500 for every district -- the same request the site's own "download all
factories in this district" link sends -- and no DIW file survived in the
landing zone to rebuild from. Without factory data the industrial-concentration
tables (a kmch-ml feature input) would be empty, so the ML clusters would
shift for the wrong reason.

The snapshot is two files exported on 2026-10-27 from the same DIW registry
(three provinces), already aggregated to the warehouse's grain:
  track_c_lq.csv            -> agg_industrial_concentration_by_unit_division
  track_c_unit_summary.csv  -> agg_industrial_concentration_by_unit
Both are derived counts per subdistrict unit -- no factory names, owners or
phone numbers.

  ingest()  lands both files in the landing zone (prefix industrial_snapshot)
            and records them in bronze.load_log, so the Gold step's input
            signature changes when a new snapshot version lands.
  build()   writes them into the two Gold tables. run_pipeline.py calls it
            instead of transform_gold_industrial_concentration.run() only
            when fact_factory has no rows; once live DIW loads again the real
            builder takes over and the snapshot is ignored.
"""

import csv
import hashlib
import io
import os

import incremental
import landing_store

DIR = "/app/external-inputs/industrial_concentration_snapshot"
PREFIX = "industrial_snapshot"
LOG_TABLE = "industrial_concentration_snapshot"
# same thresholds as transform_gold_industrial_concentration.py
LQ_CONCENTRATED = 2.0
SMALL_N_FACTORIES = 3

FILES = {"track_c_lq": "track_c_lq.csv", "track_c_unit_summary": "track_c_unit_summary.csv"}


def ingest() -> None:
    conn = incremental.connect("bronze")
    try:
        for stem, name in FILES.items():
            with open(os.path.join(DIR, name), "rb") as f:
                content = f.read()
            key, is_new = landing_store.save_version(PREFIX, stem, "csv", content)
            if incremental.pending_keys(conn, LOG_TABLE, [key]):
                with conn.cursor() as cur:
                    incremental.log_load(cur, LOG_TABLE, key, hashlib.sha256(content).hexdigest(),
                                         content.count(b"\n") - 1)
                conn.commit()
            print(f"[industrial_snapshot] {name}: {'landed new version' if is_new else 'unchanged'}: {key}")
    finally:
        conn.close()


def _rows(stem: str) -> list[dict]:
    key = landing_store.latest_version(PREFIX, stem, "csv")
    if key is None:
        raise RuntimeError(f"industrial_snapshot: no landed '{stem}' file (run ingest first)")
    return list(csv.DictReader(io.StringIO(landing_store.read_bytes(key).decode("utf-8-sig"))))


def _num(v, cast=float, default=None):
    v = (v or "").strip()
    return cast(float(v)) if v not in ("", "nan", "None") else default



def _div(v):
    v = (v or "").strip()
    return v.split(".")[0].zfill(2) if v else None


def build() -> None:
    conn = incremental.connect("gold")
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT unit_code, area_key FROM dim_area")
            area = dict(cur.fetchall())
            cur.execute("SELECT division_code FROM dim_industry_division")
            divisions = {r[0] for r in cur.fetchall()}

        # The export's own small_n / industrial_concentration flags came from
        # kmch-ml's older, stricter rule (114 concentrated units vs 178 under
        # the warehouse builder). Recompute both with the builder's rule
        # (transform_gold_industrial_concentration.py) so dashboards mean the
        # same thing whichever source is in use; only the counts and LQ values
        # are taken from the export.
        div_rows, unmatched = [], 0
        conc_by_area: dict[int, int] = {}
        for r in _rows("track_c_lq"):
            ak, dc = area.get(r["unit_code"]), _div(r["division"])
            if ak is None or dc not in divisions:
                unmatched += 1
                continue
            n_fact, lq_w = _num(r["n_factories"], int, 0), _num(r["lq_workers"])
            small_n = n_fact < SMALL_N_FACTORIES
            conc = lq_w is not None and lq_w >= LQ_CONCENTRATED and not small_n
            conc_by_area[ak] = conc_by_area.get(ak, 0) + int(conc)
            div_rows.append((ak, dc, n_fact, _num(r["workers"], int, 0),
                             _num(r["unit_factories"], int, 0), _num(r["unit_workers"], int, 0),
                             _num(r["share_of_unit_workers"]), _num(r["region_share_workers"]),
                             lq_w, _num(r["lq_factories"]), int(small_n), int(conc)))

        unit_rows = []
        for r in _rows("track_c_unit_summary"):
            ak = area.get(r["unit_code"])
            if ak is None:
                unmatched += 1
                continue
            if _num(r["factories_registered"], int, 0) == 0:
                continue  # the live builder writes units with factories only
            top = _div(r["top_division"])
            unit_rows.append((ak, _num(r["factories_registered"], int, 0), _num(r["workers_registered"], int, 0),
                              _num(r["factories_tsic2009_5digit"], int, 0), _num(r["share_workers_not_classified"]),
                              top if top in divisions else None, _num(r["top_division_workers"], int),
                              _num(r["top_division_lq"]), conc_by_area.get(ak, 0),
                              int(conc_by_area.get(ak, 0) > 0)))

        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO agg_industrial_concentration_by_unit_division (area_key, division_code, n_factories, "
                "workers, unit_factories, unit_workers, share_of_unit_workers, region_share_workers, lq_workers, "
                "lq_factories, small_n, industrial_concentration) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                div_rows)
            cur.executemany(
                "INSERT INTO agg_industrial_concentration_by_unit (area_key, factories_registered, workers_registered, "
                "factories_tsic2009_5digit, share_workers_not_classified, top_division_code, top_division_workers, "
                "top_division_lq, n_concentrated_divisions, industrial_concentration) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                unit_rows)
        conn.commit()
        print(f"[industrial_snapshot] FALLBACK (fact_factory empty): loaded October 2026 snapshot -- "
              f"{len(div_rows)} unit-division rows, {len(unit_rows)} unit rows ({unmatched} unmatched skipped)")
    finally:
        conn.close()
