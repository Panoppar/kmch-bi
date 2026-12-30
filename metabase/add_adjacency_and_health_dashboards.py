"""Adds 2 more dashboards:
- Dashboard 7 (Area Adjacency / Spatial Network): visualizes
  gold.bridge_area_adjacency, completely unused until now (890 unit-pairs,
  precomputed polygon contiguity for kmch-ml's DEGURBA rule).
- Dashboard 8 (Data Quality & Pipeline Health): a meta-dashboard --
  row counts across gold's key tables, data-freshness per table, and a
  consolidated "known caveats" reference (DDS outage, Overpass block,
  province-grain sources, etc.) that's so far only been scattered across
  individual card descriptions.

Metabase's connection is gold-schema-only (metabase_ro has no bronze/
silver grants, confirmed live) -- row counts below are gold tables only.

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_adjacency_and_health_dashboards.py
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
        "display": display, "visualization_settings": viz_settings or {},
        "dataset_query": {"type": "native", "native": {"query": sql, "template-tags": {}}, "database": DATABASE_ID},
    }
    r = requests.post(f"{MB_URL}/api/card", headers=_headers(session_id), json=payload)
    r.raise_for_status()
    return r.json()["id"]


def _create_dashboard(session_id, *, name, description):
    r = requests.post(f"{MB_URL}/api/dashboard", headers=_headers(session_id),
                       json={"name": name, "description": description, "collection_id": COLLECTION_ID})
    r.raise_for_status()
    return r.json()["id"]


def _set_dashboard_cards(session_id, dashboard_id, dashcards):
    r = requests.put(f"{MB_URL}/api/dashboard/{dashboard_id}/cards", headers=_headers(session_id),
                      json={"cards": dashcards})
    r.raise_for_status()


def main():
    session_id = _session()

    # =====================================================================
    # Dashboard 7: Area Adjacency / Spatial Network
    # =====================================================================
    c_dist = _create_card(
        session_id, display="bar",
        name="การกระจายจำนวนหน่วยพื้นที่ข้างเคียง (Neighbor Count Distribution)",
        description="จำนวนหน่วยพื้นที่ (จาก 312 หน่วย) แยกตามจำนวนหน่วยข้างเคียงที่สัมผัสขอบเขตกัน (gold.bridge_area_adjacency) -- นับทั้ง rook (สัมผัสขอบจริง) และ queen-only (สัมผัสแค่มุม)",
        sql=(
            "SELECT n_neighbors AS `จำนวนเพื่อนบ้าน`, COUNT(*) AS `จำนวนหน่วย` FROM ("
            "  SELECT area_key, COUNT(*) AS n_neighbors FROM ("
            "    SELECT area_key_a AS area_key FROM bridge_area_adjacency "
            "    UNION ALL SELECT area_key_b AS area_key FROM bridge_area_adjacency"
            "  ) t GROUP BY area_key"
            ") counts GROUP BY n_neighbors ORDER BY n_neighbors"
        ),
        viz_settings={"graph.dimensions": ["จำนวนเพื่อนบ้าน"], "graph.metrics": ["จำนวนหน่วย"]},
    )

    c_most = _create_card(
        session_id, display="table",
        name="หน่วยพื้นที่ที่เชื่อมต่อมากที่สุด 10 อันดับ (Most Connected Units)",
        description="หน่วยพื้นที่ที่มีหน่วยข้างเคียงมากที่สุด -- มักอยู่กลางเขตเมืองหนาแน่น ล้อมรอบด้วยหน่วยเล็กจำนวนมาก",
        sql=(
            "SELECT a.unit_th AS `ตำบล/แขวง`, a.province_th AS `จังหวัด`, c.n_neighbors AS `จำนวนเพื่อนบ้าน` "
            "FROM (SELECT area_key, COUNT(*) AS n_neighbors FROM ("
            "    SELECT area_key_a AS area_key FROM bridge_area_adjacency "
            "    UNION ALL SELECT area_key_b AS area_key FROM bridge_area_adjacency"
            "  ) t GROUP BY area_key) c "
            "JOIN dim_area a ON a.area_key = c.area_key "
            "ORDER BY c.n_neighbors DESC LIMIT 10"
        ),
    )

    c_least = _create_card(
        session_id, display="table",
        name="หน่วยพื้นที่ที่เชื่อมต่อน้อยที่สุด 10 อันดับ (Least Connected Units)",
        description="หน่วยพื้นที่ที่มีหน่วยข้างเคียงน้อยที่สุด -- อาจเป็นพื้นที่ชายขอบเขตให้บริการ หรือหน่วยที่มีขนาดใหญ่ล้อมรอบด้วยหน่วยใหญ่เช่นกัน",
        sql=(
            "SELECT a.unit_th AS `ตำบล/แขวง`, a.province_th AS `จังหวัด`, c.n_neighbors AS `จำนวนเพื่อนบ้าน` "
            "FROM (SELECT area_key, COUNT(*) AS n_neighbors FROM ("
            "    SELECT area_key_a AS area_key FROM bridge_area_adjacency "
            "    UNION ALL SELECT area_key_b AS area_key FROM bridge_area_adjacency"
            "  ) t GROUP BY area_key) c "
            "JOIN dim_area a ON a.area_key = c.area_key "
            "ORDER BY c.n_neighbors ASC LIMIT 10"
        ),
    )

    c_rook = _create_card(
        session_id, display="pie",
        name="สัดส่วนรูปแบบการสัมผัสขอบเขต (Rook vs Queen-only Contiguity)",
        description="is_rook=1 คือสัมผัสขอบเขตจริง (ความยาวร่วม > 10 เมตร) ส่วน is_rook=0 คือสัมผัสกันแค่มุมเดียว (queen-only) -- ใช้กับกฎ DEGURBA ของ kmch-ml (CL-G1)",
        sql="SELECT CASE WHEN is_rook=1 THEN 'สัมผัสขอบจริง (rook)' ELSE 'สัมผัสมุมเดียว (queen-only)' END AS `รูปแบบ`, COUNT(*) AS `จำนวนคู่` FROM bridge_area_adjacency GROUP BY 1",
    )

    dash7 = _create_dashboard(
        session_id,
        name="7. เครือข่ายพื้นที่ใกล้เคียง (Area Adjacency / Spatial Network)",
        description="การเชื่อมต่อเชิงพื้นที่ระหว่างหน่วยพื้นที่ (gold.bridge_area_adjacency) -- ข้อมูลที่คำนวณไว้สำหรับกฎ DEGURBA ของ kmch-ml แต่ยังไม่เคยถูกแสดงในแดชบอร์ดใดมาก่อน",
    )
    _set_dashboard_cards(session_id, dash7, [
        {"id": -1, "card_id": c_dist, "col": 0, "row": 0, "size_x": 24, "size_y": 9, "parameter_mappings": [], "series": []},
        {"id": -2, "card_id": c_most, "col": 0, "row": 9, "size_x": 12, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -3, "card_id": c_least, "col": 12, "row": 9, "size_x": 12, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -4, "card_id": c_rook, "col": 0, "row": 17, "size_x": 12, "size_y": 8, "parameter_mappings": [], "series": []},
    ])
    print(f"[metabase] dashboard 7 (Area Adjacency) id={dash7}")

    # =====================================================================
    # Dashboard 8: Data Quality & Pipeline Health
    # =====================================================================
    c_rowcounts = _create_card(
        session_id, display="table",
        name="จำนวนแถวตามตารางหลัก (Row Counts, Gold Layer)",
        description=(
            "จำนวนแถวปัจจุบันของตารางหลักใน gold schema -- การเชื่อมต่อ Metabase จำกัดไว้ที่ gold เท่านั้น "
            "(ตาม least-privilege design ของโปรเจกต์นี้) จึงไม่รวม bronze/silver"
        ),
        sql=(
            "SELECT 'dim_area' AS `ตาราง`, (SELECT COUNT(*) FROM dim_area) AS `จำนวนแถว` "
            "UNION ALL SELECT 'fact_population_by_area', (SELECT COUNT(*) FROM fact_population_by_area) "
            "UNION ALL SELECT 'fact_factory', (SELECT COUNT(*) FROM fact_factory) "
            "UNION ALL SELECT 'fact_disease_ranking', (SELECT COUNT(*) FROM fact_disease_ranking) "
            "UNION ALL SELECT 'fact_migrant_worker_permit', (SELECT COUNT(*) FROM fact_migrant_worker_permit) "
            "UNION ALL SELECT 'fact_hdc_observation', (SELECT COUNT(*) FROM fact_hdc_observation) "
            "UNION ALL SELECT 'fact_hdc_weekly_observation', (SELECT COUNT(*) FROM fact_hdc_weekly_observation) "
            "UNION ALL SELECT 'agg_area_profile', (SELECT COUNT(*) FROM agg_area_profile) "
            "UNION ALL SELECT 'agg_segment_summary', (SELECT COUNT(*) FROM agg_segment_summary) "
            "UNION ALL SELECT 'ml_area_profile_cluster', (SELECT COUNT(*) FROM ml_area_profile_cluster) "
            "UNION ALL SELECT 'ml_area_community_type', (SELECT COUNT(*) FROM ml_area_community_type) "
            "UNION ALL SELECT 'dim_catchment_place', (SELECT COUNT(*) FROM dim_catchment_place) "
            "UNION ALL SELECT 'bridge_area_adjacency', (SELECT COUNT(*) FROM bridge_area_adjacency)"
        ),
    )

    c_freshness = _create_card(
        session_id, display="table",
        name="เวลาข้อมูลล่าสุดต่อตาราง (Freshness by Table)",
        description="เวลาที่ตารางนี้ถูกคำนวณ/เขียนล่าสุด -- ตาราง agg_* ถูกสร้างใหม่ทั้งตารางทุกครั้งที่รัน pipeline (ไม่ใช่ทีละแถว) ส่วน ml_* มาจาก kmch-ml ซึ่งเป็นโปรเจกต์แยกต่างหาก",
        sql=(
            "SELECT 'agg_area_profile' AS `ตาราง`, MAX(built_at) AS `เวลาล่าสุด` FROM agg_area_profile "
            "UNION ALL SELECT 'agg_segment_summary', MAX(built_at) FROM agg_segment_summary "
            "UNION ALL SELECT 'agg_population_trend_by_tier', MAX(built_at) FROM agg_population_trend_by_tier "
            "UNION ALL SELECT 'agg_migrant_by_zone_month', MAX(built_at) FROM agg_migrant_by_zone_month "
            "UNION ALL SELECT 'ml_area_profile_cluster (kmch-ml)', MAX(run_date) FROM ml_area_profile_cluster "
            "UNION ALL SELECT 'ml_area_community_type (kmch-ml)', MAX(run_date) FROM ml_area_community_type"
        ),
    )

    c_caveats = _create_card(
        session_id, display="table",
        name="ข้อจำกัดและข้อควรระวังของข้อมูล (Known Data Caveats)",
        description="สรุปข้อควรระวังสำคัญที่กระจายอยู่ในคำอธิบายการ์ดต่างๆ มารวมไว้ที่เดียว -- อ่านก่อนตีความตัวเลขข้ามแดชบอร์ด",
        sql=(
            "SELECT 'DDS Disease Ranking API' AS `แหล่งข้อมูล/ตัวชี้วัด`, "
            "'ขัดข้องตั้งแต่ 2026-10-25 (server error)' AS `สถานะ`, "
            "'fact_disease_ranking/disease_burden_rate_per_100k ใช้ข้อมูลสำรองจาก health-region PDF (skr6/skr13) แทน ไม่ใช่ข้อมูลสดจาก DDS' AS `ผลกระทบ`"
            " UNION ALL SELECT 'Overpass (OSM) API', 'ถูกบล็อกตั้งแต่ 2026-10-26', "
            "'dim_facility มีเพียง 1 แถว (KMCH เอง) -- ระยะทาง/เวลาเดินทางคือระยะถึง KMCH เท่านั้น ไม่ใช่โรงพยาบาลอื่น'"
            " UNION ALL SELECT 'NSO รายได้ (fact_income)', 'มีข้อมูลระดับจังหวัดเท่านั้น', "
            "'ไม่ได้เชื่อมกับ dim_area เพราะไม่มี crosswalk หน่วยพื้นที่<->จังหวัด ที่แม่นยำพอ จึงไม่ปรากฏใน agg_area_profile'"
            " UNION ALL SELECT 'ภาระโรค (disease_burden_rate_per_100k)', 'คำนวณระดับจังหวัดเท่านั้น', "
            "'ทุกหน่วยพื้นที่ในจังหวัดเดียวกันได้ค่าเท่ากันเป๊ะ ไม่ใช่ค่าเฉพาะตำบล/แขวง'"
            " UNION ALL SELECT 'แรงงานต่างด้าว (fact_migrant_worker_permit)', 'ระดับเขต BMA (12 เขต) เท่านั้น', "
            "'ไม่ได้เชื่อมกับหน่วยพื้นที่ (dim_area) โดยตรง เขตหนึ่งครอบคลุมหลายอำเภอ'"
            " UNION ALL SELECT 'กลุ่ม ML (ml_area_profile_cluster)', 'kmch-ml รันแล้ว 2 ครั้ง (2026-11-19, 2026-11-27)', "
            "'ยังน้อยเกินไปสำหรับดูแนวโน้มการเปลี่ยนกลุ่ม -- ที่ผ่านมาทุกหน่วยยังอยู่กลุ่มเดิม (เสถียร)'"
            " UNION ALL SELECT 'need_score (แดชบอร์ดปฏิบัติการ)', 'สูตรคำนวณเอง ยังไม่ผ่านการตรวจสอบทางสถิติ', "
            "'น้ำหนักแต่ละองค์ประกอบเลือกเองเพื่อให้สเกลใกล้เคียงกัน ไม่ใช่ผลจากโมเดลที่ validate แล้ว'"
        ),
    )

    dash8 = _create_dashboard(
        session_id,
        name="8. สถานะข้อมูลและไปป์ไลน์ (Data Quality & Pipeline Health)",
        description="ภาพรวมสุขภาพของคลังข้อมูล สำหรับทีมดูแลระบบ/วิเคราะห์ข้อมูล -- จำนวนแถว ความสดของข้อมูล และข้อจำกัดสำคัญที่ควรรู้ก่อนตีความแดชบอร์ดอื่น",
    )
    _set_dashboard_cards(session_id, dash8, [
        {"id": -1, "card_id": c_rowcounts, "col": 0, "row": 0, "size_x": 12, "size_y": 12, "parameter_mappings": [], "series": []},
        {"id": -2, "card_id": c_freshness, "col": 12, "row": 0, "size_x": 12, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -3, "card_id": c_caveats, "col": 0, "row": 12, "size_x": 24, "size_y": 12, "parameter_mappings": [], "series": []},
    ])
    print(f"[metabase] dashboard 8 (Data Quality & Pipeline Health) id={dash8}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
