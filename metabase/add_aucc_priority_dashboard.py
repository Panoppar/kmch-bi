"""Dashboard 23: AUCC-R1 Priority Worklist -- surfaces gold.ml4_area_priority,
the output of kmch-ml's new AUCC-R1 clustering + priority-score path
(src/clustering_aucc.py + src/priority_aucc.py), validated and first
written back 2026-12-20. Adapted from the external patch's own
metabase_r3.sql (4 reference questions), rewritten against this
warehouse's real column/table names and gold schema (no `gold.` prefix
needed -- the Metabase database connection already points at `gold`
directly, same as every other dashboard script here).

Added ALONGSIDE the existing need_score cards (dashboards 3/14/15/17), not
replacing them -- AUCC-R1 is a second, parallel, still-experimental
methodology (see src/config.py's ML4_RULE comment and
kmch-ml's docs/02_ml4_k_selection.th.html for why it can't reuse the "ML4-R3" tag).
Every query filters to the latest run_date live (never hardcoded), same
pattern as vw_ml_area_community_type_wide.

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_aucc_priority_dashboard.py
"""

import os

import requests

import _ids  # kmch-bi: Metabase ids by name, see _ids.py

MB_URL = os.environ.get("MB_URL", "http://localhost:3000")
MB_EMAIL = os.environ["MB_EMAIL"]
MB_PASSWORD = os.environ["MB_PASSWORD"]
DATABASE_ID = _ids.database_id()  # kmch-bi: looked up by name (was 2)
COLLECTION_ID = _ids.collection_id()  # kmch-bi: looked up by name (was 3)

LATEST_RUN_SQL = "(SELECT MAX(run_date) FROM ml4_area_priority WHERE ml4_rule='AUCC-R1')"
LATEST_FILTER = f"p.ml4_rule = 'AUCC-R1' AND p.run_date = {LATEST_RUN_SQL}"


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


def _set_dashboard_cards(session_id, dashboard_id, *, dashcards):
    payload = {"tabs": [], "cards": dashcards}
    r = requests.put(f"{MB_URL}/api/dashboard/{dashboard_id}/cards", headers=_headers(session_id), json=payload)
    r.raise_for_status()
    return r.json()


def main():
    session_id = _session()

    dash_id = _create_dashboard(
        session_id,
        name="AUCC-R1: รายชื่อพื้นที่ลำดับความสำคัญ (Priority Worklist, ทดลอง)",
        description=(
            "ผลลัพธ์จาก AUCC-R1 (kmch-ml/src/clustering_aucc.py + priority_aucc.py) -- วิธีการจัดกลุ่มแบบคู่ขนานกับ ML4 "
            "ที่ใช้ production อยู่ (ไม่ได้แทนที่) เลือก k ด้วย gap statistic (Tibshirani 2001) แทนการกำหนด k ตายตัว "
            "และให้คะแนนลำดับความสำคัญ (priority_score) ด้วยสูตร Gaussian distance-decay ที่มีที่มาชัดเจน "
            "(ต่างจาก need_score เดิมที่ใช้ในแดชบอร์ด 3/14/15/17 ซึ่งไม่มีสูตรอ้างอิง) "
            "ยังเป็นสถานะทดลอง (parallel_AUCC_R1) -- ไม่ใช้แทน need_score จนกว่าจะเปรียบเทียบผลลัพธ์ทั้งสองแบบแล้ว"
        ),
    )
    print(f"[dashboard] created id={dash_id}")

    # (1) Worklist: top 15 by priority_rank, service area only.
    worklist_sql = (
        "SELECT p.priority_rank AS `อันดับ`, d.province_th AS `จังหวัด`, d.amphoe_th AS `อำเภอ/เขต`, "
        "d.unit_th AS `ตำบล/แขวง`, p.cluster_id AS `กลุ่ม`, p.profile_name AS `ชื่อกลุ่ม`, "
        "p.dist_km AS `ระยะทาง (กม.)`, p.pop_total AS `ประชากร`, "
        "ROUND(p.pop_change_5y * 100, 2) AS `เปลี่ยนแปลง 5 ปี (%)`, "
        "p.priority_score AS `คะแนนลำดับความสำคัญ (PS)`, p.package AS `แพ็กเกจที่เสนอ`, "
        "CASE WHEN p.unstable THEN 'ตรวจสอบก่อน' ELSE '' END AS `หมายเหตุ` "
        "FROM ml4_area_priority p JOIN dim_area d ON d.area_key = p.area_key "
        f"WHERE {LATEST_FILTER} AND p.in_service = 1 "
        "ORDER BY p.priority_rank LIMIT 15"
    )
    card_worklist = _create_card(
        session_id, name="Worklist: 15 อันดับพื้นที่ลำดับความสำคัญสูงสุด (AUCC-R1)",
        description="แทนที่คำถามเดิมที่ใช้ need_score -- จัดอันดับด้วย priority_score (สูตร Gaussian distance-decay)",
        sql=worklist_sql, display="table",
    )

    # (2) Action matrix: cluster x action counts, service area.
    matrix_sql = (
        "SELECT p.cluster_id AS `กลุ่ม`, p.action AS `คำแนะนำ`, COUNT(*) AS `จำนวนตำบล` "
        "FROM ml4_area_priority p "
        f"WHERE {LATEST_FILTER} AND p.in_service = 1 "
        "GROUP BY p.cluster_id, p.action ORDER BY p.cluster_id, COUNT(*) DESC"
    )
    card_matrix = _create_card(
        session_id, name="Action Matrix: กลุ่ม x คำแนะนำ (AUCC-R1)",
        description="จำนวนตำบลในแต่ละกลุ่ม ML แยกตามคำแนะนำเชิงปฏิบัติ (rule-based, เฉพาะพื้นที่ในรัศมีบริการ)",
        sql=matrix_sql, display="table",
    )

    # (3) Market-potential share by cluster.
    mp_sql = (
        "SELECT p.cluster_id AS `กลุ่ม`, COUNT(*) AS `หน่วย`, "
        f"ROUND(100 * SUM(p.mp_elderly) / (SELECT SUM(mp_elderly) FROM ml4_area_priority WHERE {LATEST_FILTER.replace('p.', '')} AND in_service=1), 1) AS `ผู้สูงอายุ (%)`, "
        f"ROUND(100 * SUM(p.mp_child) / (SELECT SUM(mp_child) FROM ml4_area_priority WHERE {LATEST_FILTER.replace('p.', '')} AND in_service=1), 1) AS `เด็ก/ครอบครัว (%)`, "
        f"ROUND(100 * SUM(p.mp_occupational) / (SELECT SUM(mp_occupational) FROM ml4_area_priority WHERE {LATEST_FILTER.replace('p.', '')} AND in_service=1), 1) AS `พนักงานโรงงาน (%)`, "
        f"ROUND(100 * SUM(p.mp_general) / (SELECT SUM(mp_general) FROM ml4_area_priority WHERE {LATEST_FILTER.replace('p.', '')} AND in_service=1), 1) AS `ทั่วไป (%)` "
        "FROM ml4_area_priority p "
        f"WHERE {LATEST_FILTER} AND p.in_service = 1 "
        "GROUP BY p.cluster_id ORDER BY p.cluster_id"
    )
    card_mp = _create_card(
        session_id, name="สัดส่วนศักยภาพตลาด (Market Potential) ต่อกลุ่ม (AUCC-R1)",
        description="ส่วนแบ่งของ market potential แต่ละกลุ่มประชากร (ผู้สูงอายุ/เด็ก/พนักงานโรงงาน/ทั่วไป) แยกตามกลุ่ม ML",
        sql=mp_sql, display="table",
    )

    # (4) Unit detail: all 312 units, service + non-service, for drill-down.
    detail_sql = (
        "SELECT d.unit_th AS `ตำบล/แขวง`, p.cluster_id AS `กลุ่ม`, p.profile_name AS `ชื่อกลุ่ม`, "
        "p.driver AS `ตัวแปรเด่น`, p.catchment_tier AS `ระดับพื้นที่บริการ`, "
        "p.stability AS `ความเสถียร`, p.priority_score AS `PS`, p.action AS `คำแนะนำ` "
        "FROM ml4_area_priority p JOIN dim_area d ON d.area_key = p.area_key "
        f"WHERE {LATEST_FILTER} "
        "ORDER BY p.priority_rank IS NULL, p.priority_rank"
    )
    card_detail = _create_card(
        session_id, name="รายละเอียดทุกพื้นที่ (312 ตำบล/แขวง) -- AUCC-R1",
        description="ตารางค้นหา/กรองได้ทุกพื้นที่ รวมพื้นที่นอกรัศมีบริการ (priority_score เป็น NULL)",
        sql=detail_sql, display="table",
    )

    dashcards = [
        {"id": -1, "card_id": card_worklist, "row": 0, "col": 0, "size_x": 12, "size_y": 6},
        {"id": -2, "card_id": card_matrix, "row": 6, "col": 0, "size_x": 6, "size_y": 6},
        {"id": -3, "card_id": card_mp, "row": 6, "col": 6, "size_x": 6, "size_y": 6},
        {"id": -4, "card_id": card_detail, "row": 12, "col": 0, "size_x": 12, "size_y": 8},
    ]
    _set_dashboard_cards(session_id, dash_id, dashcards=dashcards)
    print(f"[dashboard] {len(dashcards)} cards added to dashboard {dash_id}")


if __name__ == "__main__":
    main()
