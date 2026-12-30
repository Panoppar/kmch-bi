"""Dashboard 14: ML Action Dashboard -- operationalizes the 3 real-life use
cases discussed for the ML segmentation (occupational health targeting,
aging/chronic-care planning, pediatric/maternal capacity planning).

Critical design choice: NO card hardcodes a cluster_id (e.g. "C1") as
"the industrial cluster". Every card instead computes which cluster holds
which role live, via RANK() OVER (...) against agg_segment_summary/
agg_area_profile. If kmch-ml reruns and cluster roles shift, these cards
automatically re-target -- confirmed live that re-running this script's
queries after a hypothetical relabeling would pick up the new cluster_id
with no code change needed.

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_ml_action_dashboard.py
"""

import os

import requests

import _ids  # kmch-bi: Metabase ids by name, see _ids.py

MB_URL = os.environ.get("MB_URL", "http://localhost:3000")
MB_EMAIL = os.environ["MB_EMAIL"]
MB_PASSWORD = os.environ["MB_PASSWORD"]
DATABASE_ID = _ids.database_id()  # kmch-bi: looked up by name (was 2)
COLLECTION_ID = _ids.collection_id()  # kmch-bi: looked up by name (was 3)

ROLES_CTE = (
    "roles AS ("
    "  SELECT ml_cluster_id, ml_profile_name, n_units, avg_stability, pct_unstable, "
    "    pct_units_industrial, pop_growth_pct_avg, "
    "    RANK() OVER (ORDER BY pct_units_industrial DESC) AS industrial_rank, "
    "    RANK() OVER (ORDER BY pop_growth_pct_avg DESC) AS growth_rank "
    "  FROM agg_segment_summary"
    "), "
    "elderly_rank AS ("
    "  SELECT ml_cluster_id, AVG(pop_elderly_share) AS avg_elderly, "
    "    RANK() OVER (ORDER BY AVG(pop_elderly_share) DESC) AS elderly_rank "
    "  FROM agg_area_profile WHERE ml_cluster_id IS NOT NULL GROUP BY ml_cluster_id"
    ")"
)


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
    r = requests.put(f"{MB_URL}/api/dashboard/{dashboard_id}/cards", headers=_headers(session_id), json={"cards": dashcards})
    r.raise_for_status()


def main():
    session_id = _session()

    c_rank_ref = _create_card(
        session_id, display="table",
        name="อันดับบทบาทของแต่ละกลุ่ม ML (Cluster Role Ranking Reference)",
        description=(
            "อันดับของแต่ละกลุ่ม ML ในแต่ละมิติ คำนวณสดทุกครั้งที่เปิดการ์ดนี้ -- ไม่ได้ผูกกับรหัสกลุ่มใดตายตัว "
            "ถ้า kmch-ml รันใหม่แล้วอันดับเปลี่ยน การ์ดด้านล่างในแดชบอร์ดนี้จะเปลี่ยนเป้าหมายตามไปด้วยอัตโนมัติ"
        ),
        sql=(
            f"WITH {ROLES_CTE} "
            "SELECT r.ml_cluster_id AS `กลุ่ม`, r.ml_profile_name AS `ลักษณะกลุ่ม`, "
            "r.industrial_rank AS `อันดับอุตสาหกรรม (1=มากที่สุด)`, "
            "r.growth_rank AS `อันดับเติบโต (1=เร็วที่สุด)`, "
            "er.elderly_rank AS `อันดับผู้สูงอายุ (1=มากที่สุด)` "
            "FROM roles r JOIN elderly_rank er ON er.ml_cluster_id = r.ml_cluster_id "
            "ORDER BY r.ml_cluster_id"
        ),
    )

    c_roles_summary = _create_card(
        session_id, display="table",
        name="กลุ่มเป้าหมายเชิงปฏิบัติการปัจจุบัน (Current Action-Target Clusters)",
        description=(
            "กลุ่ม ML ที่ถืออันดับ 1 ในมิติใดมิติหนึ่ง (อุตสาหกรรมมากที่สุด/เติบโตเร็วที่สุด/ผู้สูงอายุมากที่สุด) -- "
            "หนึ่งกลุ่มอาจถือมากกว่า 1 บทบาทพร้อมกัน (เช่น เป็นทั้งกลุ่มอุตสาหกรรมและกลุ่มเติบโตเร็วในเวลาเดียวกัน) "
            "ซึ่งหมายความว่าโครงการสำหรับทั้ง 2 บทบาทนั้นควรวางแผนร่วมกันในพื้นที่เดียวกัน ไม่ใช่แยกกัน"
        ),
        sql=(
            f"WITH {ROLES_CTE} "
            "SELECT r.ml_cluster_id AS `กลุ่ม`, r.ml_profile_name AS `ลักษณะกลุ่ม`, "
            "'เป้าหมายอาชีวอนามัย (อุตสาหกรรมมากที่สุด)' AS `บทบาท`, r.n_units AS `จำนวนหน่วย`, "
            "r.avg_stability AS `ความเสถียรเฉลี่ย`, r.pct_unstable AS `สัดส่วนไม่เสถียร (%)` "
            "FROM roles r WHERE r.industrial_rank = 1 "
            "UNION ALL "
            "SELECT r.ml_cluster_id, r.ml_profile_name, 'เป้าหมายขยายบริการเด็ก/สูติ (เติบโตเร็วที่สุด)', r.n_units, "
            "r.avg_stability, r.pct_unstable FROM roles r WHERE r.growth_rank = 1 "
            "UNION ALL "
            "SELECT s.ml_cluster_id, s.ml_profile_name, 'เป้าหมายบริการผู้สูงอายุ (สัดส่วนสูงวัยมากที่สุด)', s.n_units, "
            "s.avg_stability, s.pct_unstable FROM agg_segment_summary s "
            "JOIN elderly_rank er ON er.ml_cluster_id = s.ml_cluster_id WHERE er.elderly_rank = 1"
        ),
    )

    c_occupational = _create_card(
        session_id, display="table",
        name="รายชื่อหน่วยพื้นที่ -- เป้าหมายโครงการอาชีวอนามัย (Occupational Health Target Units)",
        description="หน่วยพื้นที่ในกลุ่ม ML ที่มีสัดส่วนนิคมอุตสาหกรรมสูงสุด (คำนวณสด) -- ใช้วางแผนโครงการตรวจสุขภาพแรงงาน/คัดกรองโรคจากการทำงานร่วมกับโรงงานในพื้นที่เหล่านี้",
        sql=(
            f"WITH {ROLES_CTE} "
            "SELECT a.province_th AS `จังหวัด`, a.amphoe_th AS `อำเภอ`, a.unit_th AS `ตำบล/แขวง`, "
            "a.factories_registered AS `จำนวนโรงงาน`, a.workers_registered AS `แรงงานในโรงงาน`, "
            "a.industrial_concentration AS `มีนิคมอุตสาหกรรมกระจุกตัว`, a.ml_stability AS `ความเสถียร` "
            "FROM agg_area_profile a WHERE a.ml_cluster_id = (SELECT ml_cluster_id FROM roles WHERE industrial_rank = 1) "
            "ORDER BY a.workers_registered DESC"
        ),
    )

    c_aging = _create_card(
        session_id, display="table",
        name="รายชื่อหน่วยพื้นที่ -- เป้าหมายบริการผู้สูงอายุ (Aging Care Target Units)",
        description="หน่วยพื้นที่ในกลุ่ม ML ที่มีสัดส่วนผู้สูงอายุเฉลี่ยสูงสุด (คำนวณสด) -- ใช้วางแผนคลินิกผู้สูงอายุ/โรคเรื้อรัง หรือบริการเยี่ยมบ้าน",
        sql=(
            f"WITH {ROLES_CTE} "
            "SELECT a.province_th AS `จังหวัด`, a.amphoe_th AS `อำเภอ`, a.unit_th AS `ตำบล/แขวง`, "
            "ROUND(100*a.pop_elderly_share,1) AS `สัดส่วนผู้สูงอายุ (%)`, a.pop_total_latest AS `ประชากรล่าสุด`, "
            "a.pop_growth_pct AS `อัตราเติบโต (%)`, a.ml_stability AS `ความเสถียร` "
            "FROM agg_area_profile a "
            "WHERE a.ml_cluster_id = (SELECT ml_cluster_id FROM elderly_rank WHERE elderly_rank = 1) "
            "ORDER BY a.pop_elderly_share DESC"
        ),
    )

    c_growth = _create_card(
        session_id, display="table",
        name="รายชื่อหน่วยพื้นที่ -- เป้าหมายขยายบริการเด็ก/สูติ (Pediatric/Maternal Growth Target Units)",
        description="หน่วยพื้นที่ในกลุ่ม ML ที่มีอัตราเติบโตประชากรเฉลี่ยสูงสุด (คำนวณสด) -- ใช้วางแผนขยายเตียง/บริการกุมารเวชและสูตินรีเวช",
        sql=(
            f"WITH {ROLES_CTE} "
            "SELECT a.province_th AS `จังหวัด`, a.amphoe_th AS `อำเภอ`, a.unit_th AS `ตำบล/แขวง`, "
            "a.pop_growth_pct AS `อัตราเติบโต (%)`, a.pop_total_latest AS `ประชากรล่าสุด`, "
            "ROUND(100*a.pop_youth_share,1) AS `สัดส่วนเด็ก (%)`, a.ml_stability AS `ความเสถียร` "
            "FROM agg_area_profile a WHERE a.ml_cluster_id = (SELECT ml_cluster_id FROM roles WHERE growth_rank = 1) "
            "ORDER BY a.pop_growth_pct DESC"
        ),
    )

    c_map = _create_card(
        session_id, display="map",
        name="แผนที่หน่วยพื้นที่เป้าหมายเชิงปฏิบัติการ (Action-Target Units Map)",
        description="ตำแหน่งหน่วยพื้นที่ทั้งหมดในกลุ่มเป้าหมาย 3 บทบาท (อาจซ้อนทับกันได้หากกลุ่มเดียวถือหลายบทบาท) พร้อมป้ายกำกับบทบาทเมื่อชี้ที่จุด",
        sql=(
            f"WITH {ROLES_CTE} "
            "SELECT a.centroid_lat AS `ละติจูด`, a.centroid_lon AS `ลองจิจูด`, p.unit_th AS `ตำบล/แขวง`, "
            "'อาชีวอนามัย' AS `บทบาท` "
            "FROM dim_area a JOIN agg_area_profile p ON p.area_key = a.area_key "
            "WHERE p.ml_cluster_id = (SELECT ml_cluster_id FROM roles WHERE industrial_rank = 1) "
            "UNION ALL "
            "SELECT a.centroid_lat, a.centroid_lon, p.unit_th, 'ผู้สูงอายุ' "
            "FROM dim_area a JOIN agg_area_profile p ON p.area_key = a.area_key "
            "WHERE p.ml_cluster_id = (SELECT ml_cluster_id FROM elderly_rank WHERE elderly_rank = 1) "
            "UNION ALL "
            "SELECT a.centroid_lat, a.centroid_lon, p.unit_th, 'เด็ก/สูติ' "
            "FROM dim_area a JOIN agg_area_profile p ON p.area_key = a.area_key "
            "WHERE p.ml_cluster_id = (SELECT ml_cluster_id FROM roles WHERE growth_rank = 1)"
        ),
        viz_settings={"map.type": "pin", "map.latitude_column": "ละติจูด", "map.longitude_column": "ลองจิจูด"},
    )

    print(f"[metabase] created: rank_ref={c_rank_ref} roles_summary={c_roles_summary} "
          f"occupational={c_occupational} aging={c_aging} growth={c_growth} map={c_map}")

    dash14 = _create_dashboard(
        session_id,
        name="14. การนำผล ML ไปใช้จริง (ML Action Dashboard)",
        description=(
            "แปลงผลการแบ่งกลุ่ม ML เป็นรายการปฏิบัติจริง 3 แนวทาง: โครงการอาชีวอนามัยในพื้นที่อุตสาหกรรม, "
            "บริการผู้สูงอายุในพื้นที่สูงวัย, และขยายบริการเด็ก/สูติในพื้นที่เติบโตเร็ว -- ทุกการ์ดเลือกกลุ่มเป้าหมายแบบคำนวณสด "
            "ไม่ผูกกับรหัสกลุ่มตายตัว หาก kmch-ml รันใหม่แล้วผลเปลี่ยน แดชบอร์ดนี้จะปรับเป้าหมายตามข้อมูลใหม่โดยอัตโนมัติ"
        ),
    )
    _set_dashboard_cards(session_id, dash14, [
        {"id": -1, "card_id": c_rank_ref, "col": 0, "row": 0, "size_x": 24, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -2, "card_id": c_roles_summary, "col": 0, "row": 8, "size_x": 24, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -3, "card_id": c_occupational, "col": 0, "row": 16, "size_x": 24, "size_y": 10, "parameter_mappings": [], "series": []},
        {"id": -4, "card_id": c_aging, "col": 0, "row": 26, "size_x": 24, "size_y": 10, "parameter_mappings": [], "series": []},
        {"id": -5, "card_id": c_growth, "col": 0, "row": 36, "size_x": 24, "size_y": 10, "parameter_mappings": [], "series": []},
        {"id": -6, "card_id": c_map, "col": 0, "row": 46, "size_x": 24, "size_y": 12, "parameter_mappings": [], "series": []},
    ])
    print(f"[metabase] dashboard 14 (ML Action Dashboard) id={dash14}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
