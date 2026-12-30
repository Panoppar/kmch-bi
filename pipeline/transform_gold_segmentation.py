"""Builds the 4 segmentation-dashboard aggregate tables (sql/gold/15-18):
agg_area_profile, agg_segment_summary, agg_population_trend_by_tier,
agg_migrant_by_zone_month. Must run after transform_gold_dimensions.py
(dim_area), transform_gold_all_sources_incremental.py (fact_population_by_
area, fact_migrant_worker_permit), transform_gold_facts_extended.py
(fact_hospital_access), transform_gold_industrial_concentration.py
(agg_industrial_concentration_by_unit), and kmch-ml's own scheduled run
(ml_area_community_type/ml_area_profile_cluster) -- if kmch-ml hasn't run
yet against this warehouse, agg_area_profile's cl_*/ml_* columns are simply
NULL for every row (not an error), and agg_segment_summary ends up empty.
"""

import os

import pymysql


def _connect(database):
    return pymysql.connect(
        host=os.environ["DWH_DB_HOST"], port=int(os.environ["DWH_DB_PORT"]),
        user=os.environ["DWH_DB_USER"], password=os.environ["DWH_DB_PASSWORD"],
        database=database, charset="utf8mb4", cursorclass=pymysql.cursors.Cursor,
        connect_timeout=10,
    )


def _build_area_profile(gold_conn):
    with gold_conn.cursor() as cur:
        cur.execute(
            "SELECT area_key, unit_code, unit_th, province_th, amphoe_th, "
            "catchment_tier, dist_to_kmch_km, is_catchment FROM dim_area"
        )
        areas = {row[0]: row[1:] for row in cur.fetchall()}

        cur.execute(
            "SELECT f.area_key, d.year_ce, f.pop_total, "
            "f.coarse_male_0_14, f.coarse_female_0_14, f.coarse_male_60_plus, f.coarse_female_60_plus "
            "FROM fact_population_by_area f JOIN dim_date d ON d.date_key = f.date_key "
            "ORDER BY f.area_key, d.year_ce"
        )
        pop_by_area: dict[int, list] = {}
        for row in cur.fetchall():
            pop_by_area.setdefault(row[0], []).append(row[1:])

        cur.execute(
            "SELECT a.area_key, f.name, a.duration_s, a.distance_m "
            "FROM fact_hospital_access a JOIN dim_facility f ON f.facility_key = a.facility_key "
            "ORDER BY a.area_key, a.duration_s"
        )
        nearest_by_area: dict[int, tuple] = {}
        for area_key, name, duration_s, distance_m in cur.fetchall():
            nearest_by_area.setdefault(area_key, (name, duration_s, distance_m))

        cur.execute(
            "SELECT iu.area_key, iu.factories_registered, iu.workers_registered, "
            "iu.top_division_code, d.division_name_en, iu.industrial_concentration "
            "FROM agg_industrial_concentration_by_unit iu "
            "LEFT JOIN dim_industry_division d ON d.division_code = iu.top_division_code"
        )
        industrial_by_area = {row[0]: row[1:] for row in cur.fetchall()}

        cur.execute(
            "SELECT a.area_key, w.`CL-G1`, w.`CL-G2`, w.`CL-G3`, w.`CL-D1`, w.`CL-D2`, w.`CL-D3`, w.run_date "
            "FROM vw_ml_area_community_type_wide w JOIN dim_area a ON a.unit_code = w.unit_code"
        )
        community_type_by_area = {row[0]: row[1:] for row in cur.fetchall()}

        cur.execute("SELECT MAX(run_date) FROM ml_area_profile_cluster")
        (cluster_run_date,) = cur.fetchone()
        cluster_by_area = {}
        if cluster_run_date is not None:
            cur.execute(
                "SELECT area_key, cluster_id, profile_name, stability, unstable "
                "FROM ml_area_profile_cluster WHERE run_date = %s",
                (cluster_run_date,),
            )
            cluster_by_area = {row[0]: row[1:] for row in cur.fetchall()}

        # Province-grain disease burden: dim_area.province_th text-matched
        # to dim_geography.province_name (confirmed live: all 3 catchment
        # provinces match exactly, same technique fact_factory/fact_
        # community_population already use for their own sources). Each
        # province uses its OWN latest landed year, not a shared one --
        # confirmed live these differ (Bangkok 2026, the other 2 only 2025).
        cur.execute(
            "SELECT g.province_name, MAX(d.year_ce) AS latest_year "
            "FROM fact_disease_ranking f "
            "JOIN dim_geography g ON g.geo_key = f.geo_key "
            "JOIN dim_date d ON d.date_key = f.date_key "
            "WHERE g.admin_level = 'province' "
            "GROUP BY g.province_name"
        )
        latest_year_by_province = dict(cur.fetchall())
        disease_burden_by_province: dict[str, tuple] = {}
        if latest_year_by_province:
            cur.execute(
                "SELECT g.province_name, d.year_ce, SUM(f.rate_per_100k) AS total_rate "
                "FROM fact_disease_ranking f "
                "JOIN dim_geography g ON g.geo_key = f.geo_key "
                "JOIN dim_date d ON d.date_key = f.date_key "
                "WHERE g.admin_level = 'province' "
                "GROUP BY g.province_name, d.year_ce"
            )
            for province_name, year_ce, total_rate in cur.fetchall():
                if year_ce == latest_year_by_province.get(province_name):
                    disease_burden_by_province[province_name] = (total_rate, year_ce)

    rows = []
    for area_key, (unit_code, unit_th, province_th, amphoe_th, catchment_tier, dist_to_kmch_km, is_catchment) in areas.items():
        pop_rows = pop_by_area.get(area_key, [])
        pop_total_latest = pop_year_latest = pop_total_earliest = pop_year_earliest = None
        pop_growth_pct = pop_youth_share = pop_elderly_share = None
        if pop_rows:
            pop_year_earliest, pop_total_earliest = pop_rows[0][0], pop_rows[0][1]
            latest = pop_rows[-1]
            pop_year_latest, pop_total_latest = latest[0], latest[1]
            y0, y14, m60, f60 = latest[2], latest[3], latest[4], latest[5]
            if pop_total_latest:
                if y0 is not None and y14 is not None:
                    pop_youth_share = round((y0 + y14) / pop_total_latest, 4)
                if m60 is not None and f60 is not None:
                    pop_elderly_share = round((m60 + f60) / pop_total_latest, 4)
            if pop_total_earliest:
                pop_growth_pct = round(100 * (pop_total_latest - pop_total_earliest) / pop_total_earliest, 4)

        nearest = nearest_by_area.get(area_key, (None, None, None))
        industrial = industrial_by_area.get(area_key, (None, None, None, None, None))
        community = community_type_by_area.get(area_key, (None, None, None, None, None, None, None))
        cluster = cluster_by_area.get(area_key, (None, None, None, None))
        disease_burden = disease_burden_by_province.get(province_th, (None, None))

        rows.append((
            area_key, unit_code, unit_th, province_th, amphoe_th, catchment_tier, dist_to_kmch_km, int(is_catchment),
            pop_total_latest, pop_year_latest, pop_total_earliest, pop_year_earliest, pop_growth_pct,
            pop_youth_share, pop_elderly_share,
            nearest[0], nearest[1], nearest[2],
            industrial[0], industrial[1], industrial[2], industrial[3], industrial[4],
            community[0], community[1], community[2], community[3], community[4], community[5],
            cluster[0], cluster[1], cluster[2], cluster[3], community[6],
            disease_burden[0], disease_burden[1],
        ))

    insert_sql = (
        "INSERT INTO agg_area_profile "
        "(area_key, unit_code, unit_th, province_th, amphoe_th, catchment_tier, dist_to_kmch_km, is_catchment, "
        "pop_total_latest, pop_year_latest, pop_total_earliest, pop_year_earliest, pop_growth_pct, "
        "pop_youth_share, pop_elderly_share, "
        "nearest_facility_name, nearest_duration_s, nearest_distance_m, "
        "factories_registered, workers_registered, top_division_code, top_division_name_en, industrial_concentration, "
        "cl_g1, cl_g2, cl_g3, cl_d1, cl_d2, cl_d3, "
        "ml_cluster_id, ml_profile_name, ml_stability, ml_unstable, ml_run_date, "
        "disease_burden_rate_per_100k, disease_burden_year) "
        "VALUES (" + ",".join(["%s"] * 36) + ")"
    )
    with gold_conn.cursor() as cur:
        cur.executemany(insert_sql, rows)
    gold_conn.commit()
    print(f"[gold_segmentation] agg_area_profile: {len(rows)} rows")


def _build_segment_summary(gold_conn):
    with gold_conn.cursor() as cur:
        cur.execute(
            "SELECT ml_cluster_id, ml_profile_name, pop_total_latest, pop_growth_pct, "
            "dist_to_kmch_km, nearest_duration_s, factories_registered, workers_registered, "
            "industrial_concentration, ml_stability, ml_unstable "
            "FROM agg_area_profile WHERE ml_cluster_id IS NOT NULL"
        )
        by_cluster: dict[str, dict] = {}
        for (cluster_id, profile_name, pop_total, pop_growth, dist_km, duration_s,
             factories, workers, industrial, stability, unstable) in cur.fetchall():
            c = by_cluster.setdefault(cluster_id, {
                "profile_name": profile_name, "n": 0, "pop_sum": 0, "pop_vals": [], "growth_vals": [],
                "dist_vals": [], "duration_vals": [], "factories_sum": 0, "workers_sum": 0,
                "n_industrial": 0, "stability_vals": [], "n_unstable": 0,
            })
            c["n"] += 1
            if pop_total is not None:
                c["pop_sum"] += pop_total
                c["pop_vals"].append(pop_total)
            if pop_growth is not None:
                c["growth_vals"].append(float(pop_growth))
            if dist_km is not None:
                c["dist_vals"].append(float(dist_km))
            if duration_s is not None:
                c["duration_vals"].append(float(duration_s))
            c["factories_sum"] += factories or 0
            c["workers_sum"] += workers or 0
            if industrial:
                c["n_industrial"] += 1
            if stability is not None:
                c["stability_vals"].append(float(stability))
            if unstable:
                c["n_unstable"] += 1

    def _avg(vals):
        return round(sum(vals) / len(vals), 4) if vals else None

    rows = []
    for cluster_id, c in by_cluster.items():
        rows.append((
            cluster_id, c["profile_name"], c["n"],
            c["pop_sum"] if c["pop_vals"] else None, _avg(c["pop_vals"]), _avg(c["growth_vals"]),
            _avg(c["dist_vals"]), _avg(c["duration_vals"]),
            c["factories_sum"], c["workers_sum"],
            round(100 * c["n_industrial"] / c["n"], 4) if c["n"] else None,
            _avg(c["stability_vals"]),
            round(100 * c["n_unstable"] / c["n"], 4) if c["n"] else None,
        ))

    insert_sql = (
        "INSERT INTO agg_segment_summary "
        "(ml_cluster_id, ml_profile_name, n_units, pop_total_sum, pop_total_avg, pop_growth_pct_avg, "
        "avg_dist_to_kmch_km, avg_nearest_duration_s, factories_registered_sum, workers_registered_sum, "
        "pct_units_industrial, avg_stability, pct_unstable) "
        "VALUES (" + ",".join(["%s"] * 13) + ")"
    )
    with gold_conn.cursor() as cur:
        cur.executemany(insert_sql, rows)
    gold_conn.commit()
    print(f"[gold_segmentation] agg_segment_summary: {len(rows)} rows")


def _build_population_trend_by_tier(gold_conn):
    with gold_conn.cursor() as cur:
        cur.execute(
            "SELECT a.catchment_tier, d.year_ce, COUNT(*) AS n_units, SUM(f.pop_total) AS pop_total "
            "FROM fact_population_by_area f "
            "JOIN dim_area a ON a.area_key = f.area_key "
            "JOIN dim_date d ON d.date_key = f.date_key "
            "GROUP BY a.catchment_tier, d.year_ce ORDER BY a.catchment_tier, d.year_ce"
        )
        tier_year_rows = cur.fetchall()

    rows = []
    prev_by_tier: dict[str, tuple] = {}
    for tier, year_ce, n_units, pop_total in tier_year_rows:
        prev = prev_by_tier.get(tier)
        pop_yoy_pct = None
        if prev is not None and prev[1]:
            pop_yoy_pct = round(100 * (pop_total - prev[1]) / prev[1], 4)
        rows.append((tier, year_ce, n_units, pop_total, pop_yoy_pct))
        prev_by_tier[tier] = (year_ce, pop_total)

    insert_sql = (
        "INSERT INTO agg_population_trend_by_tier "
        "(catchment_tier, year_ce, n_units, pop_total, pop_yoy_pct) VALUES (%s,%s,%s,%s,%s)"
    )
    with gold_conn.cursor() as cur:
        cur.executemany(insert_sql, rows)
    gold_conn.commit()
    print(f"[gold_segmentation] agg_population_trend_by_tier: {len(rows)} rows")


def _build_migrant_by_zone_month(gold_conn):
    with gold_conn.cursor() as cur:
        cur.execute(
            "SELECT m.zone_key, z.zone_name_th, d.year_ce, m.report_month_num, m.permit_category, m.total "
            "FROM fact_migrant_worker_permit m "
            "JOIN dim_bma_zone z ON z.zone_key = m.zone_key "
            "JOIN dim_date d ON d.date_key = m.date_key "
            "WHERE m.nationality IS NULL"
        )
        by_key: dict[tuple, dict] = {}
        for zone_key, zone_name_th, year_ce, month_num, category, total in cur.fetchall():
            key = (zone_key, year_ce, month_num)
            g = by_key.setdefault(key, {"zone_name_th": zone_name_th, "total": 0, "by_category": {}})
            g["total"] += total or 0
            g["by_category"][category] = g["by_category"].get(category, 0) + (total or 0)

    rows = []
    for (zone_key, year_ce, month_num), g in by_key.items():
        top_category, top_total = max(g["by_category"].items(), key=lambda kv: kv[1])
        rows.append((zone_key, g["zone_name_th"], year_ce, month_num, g["total"], top_category, top_total))

    insert_sql = (
        "INSERT INTO agg_migrant_by_zone_month "
        "(zone_key, zone_name_th, year_ce, month_num, total_permits, top_permit_category, top_category_total) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s)"
    )
    with gold_conn.cursor() as cur:
        cur.executemany(insert_sql, rows)
    gold_conn.commit()
    print(f"[gold_segmentation] agg_migrant_by_zone_month: {len(rows)} rows")


def run() -> None:
    gold_conn = _connect("gold")
    _build_area_profile(gold_conn)
    _build_segment_summary(gold_conn)
    _build_population_trend_by_tier(gold_conn)
    _build_migrant_by_zone_month(gold_conn)
    gold_conn.close()


if __name__ == "__main__":
    run()
