"""Dashboard 21: Core Catchment Area Profiles -- 2 tabs highlighting the
real imbalance in the ML segmentation within the 10km "core" catchment tier
(catchment_tier='core', ~3.3-8.9km from KMCH, 11 units as of the latest run).

Design note (per explicit user feedback): an earlier 4-tabs-by-cluster
design was rejected because it implied 4 clusters are equally represented
in the core catchment. They are not -- as of the latest kmch-ml run, one
cluster holds 8 of 11 core units (73%) and the other 3 clusters present
hold exactly 1 unit each. Presenting them as 4 parallel tabs would disguise
single-area noise as a "profile" on equal footing with an 8-area aggregate.

This dashboard instead has exactly 2 tabs that foreground the imbalance
itself as the finding:
  Tab 1 "Core Majority Profile": the dominant cluster (by live COUNT(*),
    never hardcoded), treated with full depth since n=8 is a real sample.
  Tab 2 "Outliers & Gaps": the minority singleton clusters side by side
    (explicitly labeled n=1, not disguised as a trend), plus a callout
    showing which clusters are completely ABSENT from the core tier --
    which, as of this run, includes the two clusters flagged in dashboards
    14/15 as the top industrial-growth and aging-care outreach targets.
    Their nearest core-adjacent unit is 21.5km / 23.6km away respectively,
    i.e. outside even the "primary" tier (<=19.9km).

Majority/singleton/absent cluster selection is all computed live via
subqueries on agg_area_profile -- no cluster_id is hardcoded as "the"
majority or "the" outlier, consistent with dashboards 14/15/16/17/19's
dynamic-role principle. (The *names* of clusters are necessarily fixed to
whatever is true at build time only in the tab titles and the 3 singleton
cards' filter predicates, since Metabase tab titles are static text and a
native-SQL card needs a concrete predicate -- if a future kmch-ml rerun
changes which cluster is majority or how many singleton clusters exist,
this dashboard's *titles* may stop matching reality and should be rebuilt,
but every number shown would still be computed correctly against whatever
is live, it would just be labeled by the wrong cluster count/name. Flagged
here rather than silently assumed.)

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_core_catchment_profiles.py
"""

import os

import requests

import _ids  # kmch-bi: Metabase ids by name, see _ids.py

MB_URL = os.environ.get("MB_URL", "http://localhost:3000")
MB_EMAIL = os.environ["MB_EMAIL"]
MB_PASSWORD = os.environ["MB_PASSWORD"]
DATABASE_ID = _ids.database_id()  # kmch-bi: looked up by name (was 2)
COLLECTION_ID = _ids.collection_id()  # kmch-bi: looked up by name (was 3)


def _headers(session_id):
    return {"X-Metabase-Session": session_id, "Content-Type": "application/json"}


def _session():
    r = requests.post(f"{MB_URL}/api/session", json={"username": MB_EMAIL, "password": MB_PASSWORD})
    r.raise_for_status()
    return r.json()["id"]


def _create_card(session_id, *, name, description, sql, display, viz_settings=None):
    payload = {
        "name": name, "description": description, "collection_id": COLLECTION_ID,
        "dataset_query": {"type": "native", "native": {"query": sql, "template-tags": {}}, "database": DATABASE_ID},
        "display": display, "visualization_settings": viz_settings or {},
    }
    r = requests.post(f"{MB_URL}/api/card", headers=_headers(session_id), json=payload)
    r.raise_for_status()
    return r.json()["id"]


def _create_dashboard(session_id, *, name, description):
    r = requests.post(f"{MB_URL}/api/dashboard", headers=_headers(session_id),
                       json={"name": name, "description": description, "collection_id": COLLECTION_ID})
    r.raise_for_status()
    return r.json()["id"]


def _set_dashboard_cards(session_id, dashboard_id, *, tabs, dashcards):
    payload = {"tabs": tabs, "cards": dashcards}
    r = requests.put(f"{MB_URL}/api/dashboard/{dashboard_id}/cards", headers=_headers(session_id), json=payload)
    r.raise_for_status()
    return r.json()


MAJORITY_SUBQ = (
    "(SELECT ml_cluster_id FROM agg_area_profile WHERE catchment_tier='core' "
    "GROUP BY ml_cluster_id ORDER BY COUNT(*) DESC LIMIT 1)"
)

LATEST_YEAR_SQL = (
    "(SELECT MAX(d.year_ce) FROM fact_population_by_area f JOIN dim_date d ON d.date_key=f.date_key WHERE f.data_source='full')"
)

AGE_BANDS = [
    ("0-4", "fine_male_0_4", "fine_female_0_4"),
    ("5-9", "fine_male_5_9", "fine_female_5_9"),
    ("10-14", "fine_male_10_14", "fine_female_10_14"),
    ("15-17", "fine_male_15_17", "fine_female_15_17"),
    ("18-22", "fine_male_18_22", "fine_female_18_22"),
    ("23-29", "fine_male_23_29", "fine_female_23_29"),
    ("30-39", "fine_male_30_39", "fine_female_30_39"),
    ("40-49", "fine_male_40_49", "fine_female_40_49"),
    ("50-59", "fine_male_50_59", "fine_female_50_59"),
    ("60+", "fine_male_60_plus", "fine_female_60_plus"),
]


def _pyramid_sql(area_filter_sql):
    """area_filter_sql: a SQL predicate (no WHERE keyword) selecting area_key from agg_area_profile."""
    ages_union = " UNION ALL ".join(
        f"SELECT '{band}' AS age_band, {i+1} AS ord, SUM({m}) AS m, SUM({f}) AS fem FROM pop"
        for i, (band, m, f) in enumerate(AGE_BANDS)
    )
    return (
        f"WITH target_areas AS (SELECT area_key FROM agg_area_profile WHERE {area_filter_sql}), "
        f"pop AS ("
        f"  SELECT f.* FROM fact_population_by_area f JOIN dim_date d ON d.date_key=f.date_key"
        f"  WHERE f.data_source='full' AND d.year_ce={LATEST_YEAR_SQL}"
        f"    AND f.area_key IN (SELECT area_key FROM target_areas)"
        f"), "
        f"ages AS ({ages_union}) "
        f"SELECT age_band AS ช่วงอายุ, -m AS ชาย, fem AS หญิง FROM ages ORDER BY ord"
    )


ROW_PYRAMID_SETTINGS = {
    "graph.dimensions": ["ช่วงอายุ"],
    "graph.metrics": ["ชาย", "หญิง"],
    # "stacked" per manual edit in Metabase's own UI after the initial build (2026-12-17) --
    # backfilled here, not an independent design choice. With one negative (male) and one
    # positive (female) series, stacked vs. unstacked renders the same left/right pyramid
    # split either way, since each side stacks separately from zero.
    "stackable.stack_type": "stacked",
}

# Manual edit, same UI session: card #3 (singleton pyramid #3) also had graph.show_values
# turned off. Applied only to that one card in Metabase, so it is not in the shared
# ROW_PYRAMID_SETTINGS above -- kept as a narrow per-card override to match exactly.
PYRAMID_3_EXTRA_SETTINGS = {"graph.show_values": False}


def main():
    session_id = _session()

    # ---- Tab 1: Core Majority Profile -----------------------------------
    majority_filter = (
        f"catchment_tier='core' AND ml_cluster_id={MAJORITY_SUBQ}"
    )

    c1_kpi = _create_card(
        session_id, display="scalar",
        name="[Core] สัดส่วนกลุ่มหลักใน core",
        description="Share of core-tier units belonging to the majority cluster.",
        sql=(
            "SELECT CONCAT(ROUND(100.0 * (SELECT COUNT(*) FROM agg_area_profile WHERE "
            f"{majority_filter}) / (SELECT COUNT(*) FROM agg_area_profile WHERE catchment_tier='core'), 1), '%') "
            "AS สัดส่วนกลุ่มหลัก"
        ),
    )

    c1_profile_label = _create_card(
        session_id, display="scalar",
        name="[Core] ชื่อโปรไฟล์หลัก",
        description="The majority cluster's profile name, resolved live.",
        sql=(
            "SELECT DISTINCT ml_profile_name AS โปรไฟล์ "
            f"FROM agg_area_profile WHERE {majority_filter} LIMIT 1"
        ),
    )

    c1_pop_kpi = _create_card(
        session_id, display="scalar",
        name="[Core] ประชากรรวมกลุ่มหลัก",
        description="Combined latest population across the majority cluster's core units.",
        sql=f"SELECT SUM(pop_total_latest) AS ประชากรรวม FROM agg_area_profile WHERE {majority_filter}",
    )

    c1_growth_kpi = _create_card(
        session_id, display="scalar",
        name="[Core] % การเติบโตเฉลี่ย (กลุ่มหลัก)",
        description="Average population growth % across the majority cluster's core units.",
        sql=f"SELECT ROUND(AVG(pop_growth_pct),1) AS การเติบโต_pct FROM agg_area_profile WHERE {majority_filter}",
    )

    c1_pyramid = _create_card(
        session_id, display="row",
        name="[Core] พีระมิดประชากร - กลุ่มหลัก (n=8 พื้นที่รวม)",
        description="Population pyramid aggregated across all core units in the majority cluster, latest year. Male shown as negative (left), female positive (right).",
        sql=_pyramid_sql(majority_filter),
        viz_settings=ROW_PYRAMID_SETTINGS,
    )

    c1_disease = _create_card(
        session_id, display="table",
        name="[Core] ภาระโรคตามจังหวัด (กลุ่มหลัก)",
        description="Disease burden rate is only available at province grain -- shown per distinct province among majority-cluster core units, not per sub-district.",
        sql=(
            f"SELECT DISTINCT province_th AS จังหวัด, disease_burden_rate_per_100k AS อัตราโรคต่อแสน, disease_burden_year AS ปี\n"
            f"FROM agg_area_profile WHERE {majority_filter} ORDER BY province_th"
        ),
    )

    c1_industrial = _create_card(
        session_id, display="table",
        name="[Core] บริบทอุตสาหกรรม (กลุ่มหลัก)",
        description="Per-unit factory and registered-worker counts for the majority cluster's core units.",
        sql=(
            "SELECT unit_th AS ตำบล, factories_registered AS โรงงาน, "
            "workers_registered AS แรงงานขึ้นทะเบียน, "
            "top_division_name_en AS หมวดอุตสาหกรรมหลัก "
            f"FROM agg_area_profile WHERE {majority_filter} ORDER BY workers_registered DESC"
        ),
    )

    c1_community = _create_card(
        session_id, display="table",
        name="[Core] ประชากรแฉง/ชุมชน (เฉพาะพื้นที่ BMA)",
        description="Informal-community population per sub-district (BMA-sourced data only -- Samut Prakan units in this cluster will show no rows, not zero, since the source doesn't cover them.",
        sql=(
            "SELECT a.unit_th AS ตำบล, COUNT(c.fact_id) AS จำนวนชุมชน, SUM(c.population) AS ประชากรในชุมชน\n"
            "FROM agg_area_profile a\n"
            "JOIN dim_geography g ON g.subdistrict_name = a.unit_th AND g.admin_level='subdistrict'\n"
            "JOIN fact_community_population c ON c.geo_key = g.geo_key\n"
            f"WHERE {majority_filter}\n"
            "GROUP BY a.unit_th"
        ),
    )

    # ---- Tab 2: Outliers & Gaps -------------------------------------------
    outlier_filter = (
        f"catchment_tier='core' AND ml_cluster_id<>{MAJORITY_SUBQ}"
    )

    c2_compare = _create_card(
        session_id, display="table",
        name="[Core] เปรียบเทียบพื้นที่ส่วนน้อย (n=1 ต่อกลุ่ม)",
        description="Every minority/singleton cluster currently in the core tier, side by side. Each row is exactly 1 area -- not a statistical aggregate.",
        sql=(
            "SELECT ml_cluster_id AS กลุ่ม, unit_th AS ตำบล, province_th AS จังหวัด, ml_profile_name AS โปรไฟล์,\n"
            "  pop_total_latest AS ประชากร, pop_growth_pct AS การเติบโต_pct,\n"
            "  ROUND(pop_elderly_share*100,1) AS สัดส่วนสูงอายุ_pct,\n"
            "  ROUND(pop_youth_share*100,1) AS สัดส่วนเด็ก_pct,\n"
            "  disease_burden_rate_per_100k AS อัตราโรคต่อแสน, workers_registered AS แรงงานขึ้นทะเบียน\n"
            f"FROM agg_area_profile WHERE {outlier_filter} ORDER BY ml_cluster_id"
        ),
    )

    c2_pyramid_1 = _create_card(
        session_id, display="row",
        name="[Core] พีระมิดประชากร - กลุ่มส่วนน้อย #1",
        description="n=1 area -- a single sub-district's own pyramid, not a trend.",
        sql=_pyramid_sql(f"{outlier_filter} AND area_key=(SELECT area_key FROM agg_area_profile WHERE {outlier_filter} ORDER BY ml_cluster_id LIMIT 1 OFFSET 0)"),
        viz_settings=ROW_PYRAMID_SETTINGS,
    )

    c2_pyramid_2 = _create_card(
        session_id, display="row",
        name="[Core] พีระมิดประชากร - กลุ่มส่วนน้อย #2",
        description="n=1 area -- a single sub-district's own pyramid, not a trend.",
        sql=_pyramid_sql(f"{outlier_filter} AND area_key=(SELECT area_key FROM agg_area_profile WHERE {outlier_filter} ORDER BY ml_cluster_id LIMIT 1 OFFSET 1)"),
        viz_settings=ROW_PYRAMID_SETTINGS,
    )

    c2_pyramid_3 = _create_card(
        session_id, display="row",
        name="[Core] พีระมิดประชากร - กลุ่มส่วนน้อย #3",
        description="n=1 area -- a single sub-district's own pyramid, not a trend.",
        sql=_pyramid_sql(f"{outlier_filter} AND area_key=(SELECT area_key FROM agg_area_profile WHERE {outlier_filter} ORDER BY ml_cluster_id LIMIT 1 OFFSET 2)"),
        viz_settings={**ROW_PYRAMID_SETTINGS, **PYRAMID_3_EXTRA_SETTINGS},
    )

    c2_gap = _create_card(
        session_id, display="table",
        name="[Core] ช่องว่าง: กลุ่มที่หายไปจาก core ทั้งหมด",
        description="Clusters with ZERO units inside the core tier, and how far their nearest unit actually is. Computed live -- not hardcoded to C2/C5.",
        sql=(
            "SELECT ml_cluster_id AS กลุ่ม, COUNT(*) AS จำนวนหน่วยทั้งหมด,\n"
            "  ROUND(MIN(dist_to_kmch_km),1) AS ระยะใกล้สุด_km,\n"
            "  ROUND(AVG(dist_to_kmch_km),1) AS ระยะเฉลี่ย_km\n"
            "FROM agg_area_profile\n"
            "WHERE ml_cluster_id NOT IN (SELECT DISTINCT ml_cluster_id FROM agg_area_profile WHERE catchment_tier='core')\n"
            "GROUP BY ml_cluster_id ORDER BY ระยะใกล้สุด_km"
        ),
    )

    print(
        "[metabase] tab1 cards:", c1_kpi, c1_profile_label, c1_pop_kpi, c1_growth_kpi,
        c1_pyramid, c1_disease, c1_industrial, c1_community,
    )
    print(
        "[metabase] tab2 cards:", c2_compare, c2_pyramid_1, c2_pyramid_2, c2_pyramid_3, c2_gap,
    )

    dash21 = _create_dashboard(
        session_id,
        name="โปรไฟล์พื้นที่ในรัศมี core (Core Catchment Profiles)",
        description=(
            "2 tabs highlighting the real ML-cluster imbalance within the 10km core catchment: "
            "a dominant majority profile (n=8, full depth) vs. minority singleton outliers (n=1 each) "
            "and the clusters entirely absent from the core radius."
        ),
    )

    tabs = [
        {"id": -1, "name": "โปรไฟล์หลัก (Core Majority Profile)"},
        {"id": -2, "name": "พื้นที่ต่างออก และช่องว่าง (Outliers & Gaps)"},
    ]

    dashcards = [
        {"id": -1, "card_id": c1_kpi, "dashboard_tab_id": -1, "col": 0, "row": 0, "size_x": 6, "size_y": 4, "parameter_mappings": [], "series": []},
        {"id": -2, "card_id": c1_profile_label, "dashboard_tab_id": -1, "col": 6, "row": 0, "size_x": 10, "size_y": 4, "parameter_mappings": [], "series": []},
        {"id": -3, "card_id": c1_pop_kpi, "dashboard_tab_id": -1, "col": 16, "row": 0, "size_x": 4, "size_y": 4, "parameter_mappings": [], "series": []},
        {"id": -4, "card_id": c1_growth_kpi, "dashboard_tab_id": -1, "col": 20, "row": 0, "size_x": 4, "size_y": 4, "parameter_mappings": [], "series": []},
        {"id": -5, "card_id": c1_pyramid, "dashboard_tab_id": -1, "col": 0, "row": 4, "size_x": 12, "size_y": 10, "parameter_mappings": [], "series": []},
        {"id": -6, "card_id": c1_disease, "dashboard_tab_id": -1, "col": 12, "row": 4, "size_x": 12, "size_y": 5, "parameter_mappings": [], "series": []},
        {"id": -7, "card_id": c1_industrial, "dashboard_tab_id": -1, "col": 12, "row": 9, "size_x": 12, "size_y": 5, "parameter_mappings": [], "series": []},
        {"id": -8, "card_id": c1_community, "dashboard_tab_id": -1, "col": 0, "row": 14, "size_x": 24, "size_y": 6, "parameter_mappings": [], "series": []},

        {"id": -9, "card_id": c2_compare, "dashboard_tab_id": -2, "col": 0, "row": 0, "size_x": 24, "size_y": 6, "parameter_mappings": [], "series": []},
        {"id": -10, "card_id": c2_pyramid_1, "dashboard_tab_id": -2, "col": 0, "row": 6, "size_x": 8, "size_y": 9, "parameter_mappings": [], "series": []},
        {"id": -11, "card_id": c2_pyramid_2, "dashboard_tab_id": -2, "col": 8, "row": 6, "size_x": 8, "size_y": 9, "parameter_mappings": [], "series": []},
        {"id": -12, "card_id": c2_pyramid_3, "dashboard_tab_id": -2, "col": 16, "row": 6, "size_x": 8, "size_y": 9, "parameter_mappings": [], "series": []},
        {"id": -13, "card_id": c2_gap, "dashboard_tab_id": -2, "col": 0, "row": 15, "size_x": 24, "size_y": 6, "parameter_mappings": [], "series": []},
    ]

    _set_dashboard_cards(session_id, dash21, tabs=tabs, dashcards=dashcards)
    print(f"[metabase] dashboard 21 (Core Catchment Profiles) id={dash21}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
