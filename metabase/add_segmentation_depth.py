"""Adds 4 cards to Dashboard 2 (Segmentation & ML) that answer the core
segmentation question the existing cards don't: WHAT actually
differentiates one ML cluster from another. Run after build_dashboards.py
and add_enhancements.py (appends to dashboard 2, after its existing cards).

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_segmentation_depth.py
"""

import os

import requests

import _ids  # kmch-bi: Metabase ids by name, see _ids.py

MB_URL = os.environ.get("MB_URL", "http://localhost:3000")
MB_EMAIL = os.environ["MB_EMAIL"]
MB_PASSWORD = os.environ["MB_PASSWORD"]
DATABASE_ID = _ids.database_id()  # kmch-bi: looked up by name (was 2)
COLLECTION_ID = _ids.collection_id()  # kmch-bi: looked up by name (was 3)
DASH_SEG = _ids.dashboard_id(_ids.DASH_SEG_NAME)  # kmch-bi: looked up by name (was 2)


def _headers(session_id):
    return {"X-Metabase-Session": session_id, "Content-Type": "application/json"}


def _session():
    r = requests.post(f"{MB_URL}/api/session", json={"username": MB_EMAIL, "password": MB_PASSWORD})
    r.raise_for_status()
    return r.json()["id"]


def _create_card(session_id, *, name, description, sql, display, viz_settings=None):
    payload = {
        "name": name, "description": description, "collection_id": COLLECTION_ID,
        "display": display, "visualization_settings": viz_settings or {},
        "dataset_query": {"type": "native", "native": {"query": sql, "template-tags": {}}, "database": DATABASE_ID},
    }
    r = requests.post(f"{MB_URL}/api/card", headers=_headers(session_id), json=payload)
    r.raise_for_status()
    return r.json()["id"]


def _get_dashboard(session_id, dashboard_id):
    r = requests.get(f"{MB_URL}/api/dashboard/{dashboard_id}", headers=_headers(session_id))
    r.raise_for_status()
    return r.json()


def _set_dashboard_cards(session_id, dashboard_id, dashcards):
    r = requests.put(f"{MB_URL}/api/dashboard/{dashboard_id}/cards", headers=_headers(session_id),
                      json={"cards": dashcards})
    r.raise_for_status()


def main():
    session_id = _session()

    # -------------------------------------------------------------------
    # What differentiates each cluster -- 4 key metrics, min-max normalized
    # 0-100 ACROSS THE 5 CLUSTERS (not against any absolute scale -- a 0
    # means "lowest among these 5 clusters", not "zero"). Same normalization
    # convention this project already used for the old composite-index
    # tables, just applied here instead.
    # -------------------------------------------------------------------
    compare_sql = (
        "SELECT 'ประชากรเฉลี่ย' AS `มิติ`, 1 AS ord, ml_cluster_id AS `กลุ่ม`, ml_profile_name AS `ลักษณะกลุ่ม`, "
        "ROUND(100*(pop_total_avg-MIN(pop_total_avg) OVER())/NULLIF(MAX(pop_total_avg) OVER()-MIN(pop_total_avg) OVER(),0),1) AS `คะแนน (0-100, เทียบ 5 กลุ่ม)` "
        "FROM agg_segment_summary "
        "UNION ALL "
        "SELECT 'ระยะทางถึง KMCH', 2, ml_cluster_id, ml_profile_name, "
        "ROUND(100*(avg_dist_to_kmch_km-MIN(avg_dist_to_kmch_km) OVER())/NULLIF(MAX(avg_dist_to_kmch_km) OVER()-MIN(avg_dist_to_kmch_km) OVER(),0),1) "
        "FROM agg_segment_summary "
        "UNION ALL "
        "SELECT 'สัดส่วนหน่วยที่มีนิคมอุตสาหกรรม', 3, ml_cluster_id, ml_profile_name, "
        "ROUND(100*(pct_units_industrial-MIN(pct_units_industrial) OVER())/NULLIF(MAX(pct_units_industrial) OVER()-MIN(pct_units_industrial) OVER(),0),1) "
        "FROM agg_segment_summary "
        "UNION ALL "
        "SELECT 'อัตราเติบโตประชากรเฉลี่ย', 4, ml_cluster_id, ml_profile_name, "
        "ROUND(100*(pop_growth_pct_avg-MIN(pop_growth_pct_avg) OVER())/NULLIF(MAX(pop_growth_pct_avg) OVER()-MIN(pop_growth_pct_avg) OVER(),0),1) "
        "FROM agg_segment_summary "
        "ORDER BY ord, `กลุ่ม`"
    )
    c_compare = _create_card(
        session_id, display="bar",
        name="เปรียบเทียบลักษณะเด่นของแต่ละกลุ่ม ML (Cluster Comparison)",
        description=(
            "คะแนนปรับช่วง 0-100 ของ 4 ตัวชี้วัดหลัก เทียบกันระหว่าง 5 กลุ่มเท่านั้น (ไม่ใช่ค่าสัมบูรณ์) -- "
            "0 หมายถึง \"ต่ำสุดในบรรดา 5 กลุ่มนี้\" ไม่ใช่ \"เท่ากับศูนย์\" ใช้ดูว่ากลุ่มไหนโดดเด่นด้านใด"
        ),
        sql=compare_sql,
        viz_settings={"graph.dimensions": ["มิติ", "กลุ่ม"], "graph.metrics": ["คะแนน (0-100, เทียบ 5 กลุ่ม)"]},
    )

    # -------------------------------------------------------------------
    # Rule-label composition inside each ML cluster -- geography (CL-G1)
    # and demography (CL-D1) axes, as stacked bars. Different from the
    # existing cross-tab table (c6): this is the same data as a visual
    # proportion instead of raw counts in a table.
    # -------------------------------------------------------------------
    geo_sql = (
        "SELECT ml_cluster_id AS `กลุ่ม ML`, cl_g1 AS `ป้ายกำกับภูมิศาสตร์ (CL-G1)`, COUNT(*) AS `จำนวนหน่วย` "
        "FROM agg_area_profile WHERE ml_cluster_id IS NOT NULL AND cl_g1 IS NOT NULL "
        "GROUP BY 1, 2 ORDER BY 1, 2"
    )
    c_geo = _create_card(
        session_id, display="bar",
        name="องค์ประกอบป้ายกำกับภูมิศาสตร์ในแต่ละกลุ่ม ML (CL-G1 by Cluster)",
        description="สัดส่วนป้ายกำกับภูมิศาสตร์ตามกฎ (urban_centre/urban_cluster/rural) ภายในแต่ละกลุ่ม ML -- ช่วยดูว่ากลุ่ม ML แต่ละกลุ่มสอดคล้องกับลักษณะภูมิศาสตร์แบบใดเป็นหลัก",
        sql=geo_sql,
        viz_settings={"graph.dimensions": ["กลุ่ม ML", "ป้ายกำกับภูมิศาสตร์ (CL-G1)"], "graph.metrics": ["จำนวนหน่วย"], "stackable.stack_type": "stacked"},
    )

    demo_sql = (
        "SELECT ml_cluster_id AS `กลุ่ม ML`, cl_d1 AS `ป้ายกำกับประชากร (CL-D1)`, COUNT(*) AS `จำนวนหน่วย` "
        "FROM agg_area_profile WHERE ml_cluster_id IS NOT NULL AND cl_d1 IS NOT NULL "
        "GROUP BY 1, 2 ORDER BY 1, 2"
    )
    c_demo = _create_card(
        session_id, display="bar",
        name="องค์ประกอบป้ายกำกับประชากรในแต่ละกลุ่ม ML (CL-D1 by Cluster)",
        description="สัดส่วนป้ายกำกับโครงสร้างอายุประชากรตามกฎ ภายในแต่ละกลุ่ม ML",
        sql=demo_sql,
        viz_settings={"graph.dimensions": ["กลุ่ม ML", "ป้ายกำกับประชากร (CL-D1)"], "graph.metrics": ["จำนวนหน่วย"], "stackable.stack_type": "stacked"},
    )

    # -------------------------------------------------------------------
    # Scatter: does population vs. distance actually separate the clusters
    # visually, or do they overlap heavily? Bubble size = workers.
    # -------------------------------------------------------------------
    scatter_sql = (
        "SELECT dist_to_kmch_km AS `ระยะทางถึง KMCH (กม.)`, pop_total_latest AS `ประชากรล่าสุด`, "
        "COALESCE(workers_registered, 0) AS `แรงงานในโรงงาน`, ml_cluster_id AS `กลุ่ม ML` "
        "FROM agg_area_profile WHERE ml_cluster_id IS NOT NULL AND pop_total_latest IS NOT NULL"
    )
    c_scatter = _create_card(
        session_id, display="scatter",
        name="กระจายตัวของหน่วยพื้นที่: ระยะทาง vs ประชากร ตามกลุ่ม ML (Cluster Scatter)",
        description="แต่ละจุดคือหนึ่งหน่วยพื้นที่ -- ขนาดจุดแปรผันตามจำนวนแรงงานในโรงงาน สีแยกตามกลุ่ม ML ใช้ดูว่ากลุ่มที่ได้แยกตัวชัดเจนตามสองมิตินี้หรือไม่",
        sql=scatter_sql,
        viz_settings={
            "graph.dimensions": ["ระยะทางถึง KMCH (กม.)", "กลุ่ม ML"],
            "graph.metrics": ["ประชากรล่าสุด"],
            "scatter.bubble": "แรงงานในโรงงาน",
        },
    )

    print(f"[metabase] created cards: compare={c_compare} geo={c_geo} demo={c_demo} scatter={c_scatter}")

    d2 = _get_dashboard(session_id, DASH_SEG)
    existing = [
        {"id": dc["id"], "card_id": dc["card_id"], "col": dc["col"], "row": dc["row"],
         "size_x": dc["size_x"], "size_y": dc["size_y"],
         "parameter_mappings": dc.get("parameter_mappings", []), "series": dc.get("series", [])}
        for dc in d2["dashcards"]
    ]
    max_row = max((dc["row"] + dc["size_y"] for dc in existing), default=0)
    new_cards = [
        {"id": -1, "card_id": c_compare, "col": 0, "row": max_row, "size_x": 24, "size_y": 9,
         "parameter_mappings": [], "series": []},
        {"id": -2, "card_id": c_geo, "col": 0, "row": max_row + 9, "size_x": 12, "size_y": 8,
         "parameter_mappings": [], "series": []},
        {"id": -3, "card_id": c_demo, "col": 12, "row": max_row + 9, "size_x": 12, "size_y": 8,
         "parameter_mappings": [], "series": []},
        {"id": -4, "card_id": c_scatter, "col": 0, "row": max_row + 17, "size_x": 24, "size_y": 10,
         "parameter_mappings": [], "series": []},
    ]
    _set_dashboard_cards(session_id, DASH_SEG, existing + new_cards)
    print("[metabase] dashboard 2: added cluster-comparison, label-composition, and scatter cards")
    print("[metabase] done")


if __name__ == "__main__":
    main()
