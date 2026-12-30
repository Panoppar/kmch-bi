"""Dashboard 19: Adjacency Network & Risk Spillover.

bridge_area_adjacency (890 edges, rook+queen contiguity between area
centroids' Voronoi-like neighbors) lets us ask a question none of the
other 18 dashboards ask: not "is this area unstable", but "is this STABLE
area sitting next to unstable ones" -- i.e. where might ML instability
spread on the next kmch-ml run, before it actually shows up in that
area's own numbers.

Real findings from verifying this against the live warehouse before
building any card:
- Edges are stored once per pair (area_key_a, area_key_b) -- every query
  here expands them in both directions via UNION ALL, confirmed against
  the actual row counts (890 edges -> 1780 directed neighbor rows).
- 2 of the 312 areas have ZERO adjacency edges at all (no computed
  neighbor) -- surfaced as an explicit KPI rather than silently treating
  them as "0 risk".
- 25 areas are the mirror case: unstable themselves but surrounded by
  stable neighbors -- flagged separately as "isolated anomaly", since
  that reads as a different situation (possibly a local data quirk) than
  genuine spillover risk, not the same thing with the sign flipped.
- Max neighbor-cluster diversity is 4 out of 5 clusters -- some areas
  genuinely sit on a 3-4-way persona boundary.

No fabricated propagation model (no assumed decay rate, no simulated
spread) -- every card here is a direct, verifiable aggregate over the
real adjacency graph. Persona/cluster are referenced via ml_cluster_id
directly (not the dynamic persona-tag CTE from dashboards 16-18) because
the point of this dashboard is the raw instability signal, not role
framing.

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_adjacency_risk_spillover.py
"""

import os

import requests

import _ids  # kmch-bi: Metabase ids by name, see _ids.py

MB_URL = os.environ.get("MB_URL", "http://localhost:3000")
MB_EMAIL = os.environ["MB_EMAIL"]
MB_PASSWORD = os.environ["MB_PASSWORD"]
DATABASE_ID = _ids.database_id()  # kmch-bi: looked up by name (was 2)
COLLECTION_ID = _ids.collection_id()  # kmch-bi: looked up by name (was 3)

FIELD_AAP_CLUSTER = _ids.field_id("agg_area_profile", "ml_cluster_id")  # kmch-bi: by name (was 522)

NEIGHBORS_CTE = (
    "neighbors AS ("
    "  SELECT area_key_a AS area_key, area_key_b AS neighbor_key FROM bridge_area_adjacency "
    "  UNION ALL SELECT area_key_b, area_key_a FROM bridge_area_adjacency"
    "), "
    "nstats AS ("
    "  SELECT n.area_key, COUNT(*) AS n_neighbors, "
    "    SUM(CASE WHEN a2.ml_unstable=1 THEN 1 ELSE 0 END) AS n_unstable_neighbors, "
    "    AVG(a2.ml_stability) AS avg_neighbor_stability, "
    "    COUNT(DISTINCT a2.ml_cluster_id) AS n_distinct_neighbor_clusters "
    "  FROM neighbors n JOIN agg_area_profile a2 ON a2.area_key = n.neighbor_key "
    "  GROUP BY n.area_key"
    ")"
)


def _headers(session_id):
    return {"X-Metabase-Session": session_id, "Content-Type": "application/json"}


def _session():
    r = requests.post(f"{MB_URL}/api/session", json={"username": MB_EMAIL, "password": MB_PASSWORD})
    r.raise_for_status()
    return r.json()["id"]


def _field_filter_tag(name, display_name, field_id, widget_type="string/="):
    return {
        "id": name, "name": name, "display-name": display_name, "type": "dimension",
        "dimension": ["field", field_id, None], "widget-type": widget_type, "default": None,
    }


def _create_card(session_id, *, name, description, sql, display, template_tags=None, viz_settings=None):
    payload = {
        "name": name, "description": description, "collection_id": COLLECTION_ID,
        "display": display, "visualization_settings": viz_settings or {},
        "dataset_query": {"type": "native", "native": {"query": sql, "template-tags": template_tags or {}}, "database": DATABASE_ID},
    }
    r = requests.post(f"{MB_URL}/api/card", headers=_headers(session_id), json=payload)
    r.raise_for_status()
    return r.json()["id"]


def _create_dashboard(session_id, *, name, description):
    r = requests.post(f"{MB_URL}/api/dashboard", headers=_headers(session_id),
                       json={"name": name, "description": description, "collection_id": COLLECTION_ID})
    r.raise_for_status()
    return r.json()["id"]


def _set_dashboard_parameters(session_id, dashboard_id, parameters):
    r = requests.put(f"{MB_URL}/api/dashboard/{dashboard_id}", headers=_headers(session_id), json={"parameters": parameters})
    r.raise_for_status()


def _set_dashboard_cards(session_id, dashboard_id, dashcards):
    r = requests.put(f"{MB_URL}/api/dashboard/{dashboard_id}/cards", headers=_headers(session_id), json={"cards": dashcards})
    r.raise_for_status()


def _param(pid, name, slug):
    return {"id": pid, "name": name, "slug": slug, "type": "string/="}


def main():
    session_id = _session()
    cluster_tag = {"cluster": _field_filter_tag("cluster", "กลุ่ม ML (Cluster)", FIELD_AAP_CLUSTER)}

    c_total_edges = _create_card(
        session_id, display="scalar",
        name="จำนวนคู่พื้นที่ติดกันทั้งหมด (Total Adjacency Edges)",
        description="จำนวนคู่ (area_key_a, area_key_b) ใน bridge_area_adjacency -- นับครั้งเดียวต่อคู่ ไม่นับซ้ำสองทิศทาง",
        sql="SELECT COUNT(*) AS `คู่พื้นที่ติดกัน` FROM bridge_area_adjacency",
    )
    c_isolated = _create_card(
        session_id, display="scalar",
        name="หน่วยพื้นที่ที่ไม่มีข้อมูลเพื่อนบ้านเลย (Areas with Zero Adjacency Data)",
        description="หน่วยพื้นที่ใน agg_area_profile ที่ไม่ปรากฏใน bridge_area_adjacency เลยแม้แต่คู่เดียว -- ไม่สามารถประเมินความเสี่ยงลามได้สำหรับพื้นที่เหล่านี้ (ไม่ใช่ 0 ความเสี่ยง)",
        sql=(
            f"WITH {NEIGHBORS_CTE} "
            "SELECT COUNT(*) AS `ไม่มีข้อมูลเพื่อนบ้าน` FROM agg_area_profile a "
            "WHERE a.area_key NOT IN (SELECT area_key FROM neighbors)"
        ),
    )
    c_spillover_count = _create_card(
        session_id, display="scalar",
        name="หน่วยพื้นที่เสี่ยงลาม: ตัวเองเสถียรแต่มีเพื่อนบ้านไม่เสถียร (Spillover-Risk Count)",
        description="หน่วยพื้นที่ที่ ml_unstable=0 (ตัวเองดูเสถียร) แต่มีเพื่อนบ้านอย่างน้อย 1 แห่งที่ ml_unstable=1 -- สัญญาณว่าความไม่เสถียรอาจลามมาในรอบ ML ถัดไป",
        sql=(
            f"WITH {NEIGHBORS_CTE} "
            "SELECT COUNT(*) AS `พื้นที่เสี่ยงลาม` FROM agg_area_profile a JOIN nstats ns ON ns.area_key=a.area_key "
            "WHERE a.ml_unstable=0 AND ns.n_unstable_neighbors >= 1"
        ),
    )

    c_spillover_table = _create_card(
        session_id, display="table",
        name="รายชื่อหน่วยพื้นที่เสี่ยงลาม เรียงตามจำนวนเพื่อนบ้านไม่เสถียร (Spillover-Risk Watchlist)",
        description="หน่วยพื้นที่ที่ตัวเองเสถียร (ml_unstable=0) แต่ล้อมรอบด้วยเพื่อนบ้านไม่เสถียร -- ควรจับตาในรอบ ML ถัดไป ไม่ใช่ตัวชี้ความเสี่ยงทางคลินิกโดยตรง",
        sql=(
            f"WITH {NEIGHBORS_CTE} "
            "SELECT agg_area_profile.province_th AS `จังหวัด`, agg_area_profile.unit_th AS `ตำบล/แขวง`, agg_area_profile.ml_cluster_id AS `กลุ่ม ML`, "
            "ns.n_neighbors AS `จำนวนเพื่อนบ้าน`, ns.n_unstable_neighbors AS `เพื่อนบ้านไม่เสถียร`, "
            "ROUND(ns.avg_neighbor_stability,3) AS `ความเสถียรเพื่อนบ้านเฉลี่ย`, ns.n_distinct_neighbor_clusters AS `จำนวนกลุ่มเพื่อนบ้านที่ต่างกัน` "
            "FROM agg_area_profile JOIN nstats ns ON ns.area_key = agg_area_profile.area_key "
            "WHERE agg_area_profile.ml_unstable = 0 AND ns.n_unstable_neighbors >= 1 [[AND {{cluster}}]] "
            "ORDER BY ns.n_unstable_neighbors DESC, ns.avg_neighbor_stability ASC"
        ),
        template_tags=cluster_tag,
    )

    c_isolated_table = _create_card(
        session_id, display="table",
        name="หน่วยพื้นที่ผิดปกติโดดเดี่ยว: ตัวเองไม่เสถียรแต่เพื่อนบ้านเสถียร (Isolated-Anomaly Watchlist)",
        description=(
            "กรณีตรงข้าม: หน่วยพื้นที่ที่ ml_unstable=1 แต่เพื่อนบ้านโดยรอบเสถียรดี (ความเสถียรเพื่อนบ้านเฉลี่ย >= 0.9) -- "
            "น่าจะเป็นความผิดปกติเฉพาะจุด (data quirk) มากกว่าแนวโน้มเชิงพื้นที่ ควรตรวจสอบคุณภาพข้อมูลก่อนตัดสินใจ"
        ),
        sql=(
            f"WITH {NEIGHBORS_CTE} "
            "SELECT agg_area_profile.province_th AS `จังหวัด`, agg_area_profile.unit_th AS `ตำบล/แขวง`, agg_area_profile.ml_cluster_id AS `กลุ่ม ML`, "
            "ROUND(agg_area_profile.ml_stability,3) AS `ความเสถียรตัวเอง`, ROUND(ns.avg_neighbor_stability,3) AS `ความเสถียรเพื่อนบ้านเฉลี่ย` "
            "FROM agg_area_profile JOIN nstats ns ON ns.area_key = agg_area_profile.area_key "
            "WHERE agg_area_profile.ml_unstable = 1 AND ns.avg_neighbor_stability >= 0.9 [[AND {{cluster}}]] "
            "ORDER BY ns.avg_neighbor_stability DESC"
        ),
        template_tags=cluster_tag,
    )

    c_boundary_table = _create_card(
        session_id, display="table",
        name="หน่วยพื้นที่ชายขอบระหว่างหลายกลุ่ม ML (Cluster-Boundary Watchlist)",
        description="หน่วยพื้นที่ที่มีเพื่อนบ้านครอบคลุมหลายกลุ่ม ML มากที่สุด (สูงสุด 4 จาก 5 กลุ่มที่มีในปัจจุบัน) -- พื้นที่ชายขอบมักมีโอกาสเปลี่ยนกลุ่มในรอบ ML ถัดไปมากกว่าพื้นที่ใจกลางกลุ่ม",
        sql=(
            f"WITH {NEIGHBORS_CTE} "
            "SELECT agg_area_profile.province_th AS `จังหวัด`, agg_area_profile.unit_th AS `ตำบล/แขวง`, agg_area_profile.ml_cluster_id AS `กลุ่ม ML`, "
            "ns.n_distinct_neighbor_clusters AS `จำนวนกลุ่มเพื่อนบ้านที่ต่างกัน`, ns.n_neighbors AS `จำนวนเพื่อนบ้าน` "
            "FROM agg_area_profile JOIN nstats ns ON ns.area_key = agg_area_profile.area_key "
            "WHERE 1=1 [[AND {{cluster}}]] ORDER BY ns.n_distinct_neighbor_clusters DESC, ns.n_neighbors DESC LIMIT 20"
        ),
        template_tags=cluster_tag,
    )

    scatter_sql = (
        f"WITH {NEIGHBORS_CTE} "
        "SELECT a.ml_stability AS `ความเสถียรตัวเอง`, ns.avg_neighbor_stability AS `ความเสถียรเพื่อนบ้านเฉลี่ย`, "
        "ns.n_neighbors AS `จำนวนเพื่อนบ้าน`, a.ml_cluster_id AS `กลุ่ม ML` "
        "FROM agg_area_profile a JOIN nstats ns ON ns.area_key = a.area_key"
    )
    c_scatter = _create_card(
        session_id, display="scatter",
        name="ความเสถียรตัวเอง vs ความเสถียรเพื่อนบ้านเฉลี่ย (Self vs Neighborhood Stability)",
        description=(
            "แต่ละจุดคือหนึ่งหน่วยพื้นที่ -- มุมขวาบน (ตัวเองเสถียร+เพื่อนบ้านเสถียร) ปลอดภัยที่สุด, "
            "มุมซ้ายบน (ตัวเองเสถียรแต่เพื่อนบ้านไม่เสถียร) คือกลุ่มเสี่ยงลาม, มุมขวาล่าง (ตัวเองไม่เสถียรแต่เพื่อนบ้านเสถียร) คือผิดปกติโดดเดี่ยว, "
            "มุมซ้ายล่างคือโซนไม่เสถียรทั้งพื้นที่ ขนาดจุดแปรผันตามจำนวนเพื่อนบ้าน"
        ),
        sql=scatter_sql,
        viz_settings={
            "graph.dimensions": ["ความเสถียรตัวเอง", "กลุ่ม ML"],
            "graph.metrics": ["ความเสถียรเพื่อนบ้านเฉลี่ย"],
            "scatter.bubble": "จำนวนเพื่อนบ้าน",
        },
    )

    map_sql = (
        f"WITH {NEIGHBORS_CTE} "
        "SELECT d.centroid_lat AS `ละติจูด`, d.centroid_lon AS `ลองจิจูด`, agg_area_profile.unit_th AS `ตำบล/แขวง`, "
        "agg_area_profile.ml_cluster_id AS `กลุ่ม ML`, ns.n_unstable_neighbors AS `เพื่อนบ้านไม่เสถียร`, "
        "CASE WHEN agg_area_profile.ml_unstable=0 AND ns.n_unstable_neighbors>=1 THEN 'เสี่ยงลาม' "
        "     WHEN agg_area_profile.ml_unstable=1 AND ns.avg_neighbor_stability>=0.9 THEN 'ผิดปกติโดดเดี่ยว' "
        "     WHEN agg_area_profile.ml_unstable=1 THEN 'ไม่เสถียรทั้งโซน' ELSE 'ปกติ' END AS `สถานะ` "
        "FROM dim_area d JOIN agg_area_profile ON agg_area_profile.area_key = d.area_key "
        "JOIN nstats ns ON ns.area_key = agg_area_profile.area_key "
        "WHERE 1=1 [[AND {{cluster}}]]"
    )
    c_map = _create_card(
        session_id, display="map",
        name="แผนที่สถานะความเสี่ยงลาม (Spillover Status Map)",
        description="จุดทั้งหมดพร้อมสถานะ (เสี่ยงลาม / ผิดปกติโดดเดี่ยว / ไม่เสถียรทั้งโซน / ปกติ) เมื่อชี้ที่จุด",
        sql=map_sql,
        template_tags=cluster_tag,
        viz_settings={"map.type": "pin", "map.latitude_column": "ละติจูด", "map.longitude_column": "ลองจิจูด"},
    )

    print(f"[metabase] created: total_edges={c_total_edges} isolated={c_isolated} spillover_count={c_spillover_count} "
          f"spillover_table={c_spillover_table} isolated_table={c_isolated_table} boundary={c_boundary_table} "
          f"scatter={c_scatter} map={c_map}")

    dash19 = _create_dashboard(
        session_id,
        name="19. เครือข่ายพื้นที่ใกล้เคียงและความเสี่ยงลาม (Adjacency Network & Risk Spillover)",
        description=(
            "ใช้กราฟพื้นที่ติดกันจริง (bridge_area_adjacency, 890 คู่) เพื่อหาว่าหน่วยพื้นที่ที่ดูเสถียรแห่งใดบ้างที่ล้อมรอบด้วยเพื่อนบ้านไม่เสถียร "
            "(เสี่ยงลามในรอบ ML ถัดไป) และพื้นที่ชายขอบระหว่างหลายกลุ่ม -- ไม่มีแบบจำลองการลามแบบสมมติ ทุกตัวเลขคำนวณตรงจากกราฟจริง"
        ),
    )
    p_cluster = "e5f6a1b2c3d4"
    _set_dashboard_parameters(session_id, dash19, [_param(p_cluster, "กลุ่ม ML", "cluster")])
    cm = lambda cid: [{"parameter_id": p_cluster, "card_id": cid, "target": ["dimension", ["template-tag", "cluster"]]}]
    _set_dashboard_cards(session_id, dash19, [
        {"id": -1, "card_id": c_total_edges, "col": 0, "row": 0, "size_x": 8, "size_y": 5, "parameter_mappings": [], "series": []},
        {"id": -2, "card_id": c_isolated, "col": 8, "row": 0, "size_x": 8, "size_y": 5, "parameter_mappings": [], "series": []},
        {"id": -3, "card_id": c_spillover_count, "col": 16, "row": 0, "size_x": 8, "size_y": 5, "parameter_mappings": [], "series": []},
        {"id": -4, "card_id": c_scatter, "col": 0, "row": 5, "size_x": 14, "size_y": 11, "parameter_mappings": [], "series": []},
        {"id": -5, "card_id": c_map, "col": 14, "row": 5, "size_x": 10, "size_y": 11, "parameter_mappings": cm(c_map), "series": []},
        {"id": -6, "card_id": c_spillover_table, "col": 0, "row": 16, "size_x": 24, "size_y": 9, "parameter_mappings": cm(c_spillover_table), "series": []},
        {"id": -7, "card_id": c_isolated_table, "col": 0, "row": 25, "size_x": 12, "size_y": 9, "parameter_mappings": cm(c_isolated_table), "series": []},
        {"id": -8, "card_id": c_boundary_table, "col": 12, "row": 25, "size_x": 12, "size_y": 9, "parameter_mappings": cm(c_boundary_table), "series": []},
    ])
    print(f"[metabase] dashboard 19 (Adjacency Network & Risk Spillover) id={dash19}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
