"""Adds one card to Dashboard 17 (Action Matrix): a detailed ranking of
the 11 core-tier health units (catchment_tier='core' -- the units closest
to KMCH, highest operational priority), with the full column set from
agg_area_profile: population/age structure, access, industry/workers,
disease burden, and every ML output (cluster, persona, stability, all 6
CL-G/CL-D rule labels), ranked by the project's standard need_score
(same formula as dashboards 3/14/15).

Run this AFTER add_action_matrix.py has created Dashboard 17 and its 3
cards (hardcodes dashboard_id=17).

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_core_tier_ranking_card.py
"""

import os

import requests

import _ids  # kmch-bi: Metabase ids by name, see _ids.py

MB_URL = os.environ.get("MB_URL", "http://localhost:3000")
MB_EMAIL = os.environ["MB_EMAIL"]
MB_PASSWORD = os.environ["MB_PASSWORD"]
DATABASE_ID = _ids.database_id()  # kmch-bi: looked up by name (was 2)
COLLECTION_ID = _ids.collection_id()  # kmch-bi: looked up by name (was 3)
DASH_ACTION_MATRIX = _ids.dashboard_id(_ids.DASH_ACTION_MATRIX_NAME)  # kmch-bi: by name (was 17)

NEED_SCORE_EXPR = (
    "COALESCE(nearest_duration_s,0)/60 + GREATEST(COALESCE(pop_growth_pct,0),0)*2 + "
    "COALESCE(disease_burden_rate_per_100k,0)/100 + COALESCE(ml_unstable,0)*20"
)


def _headers(session_id):
    return {"X-Metabase-Session": session_id, "Content-Type": "application/json"}


def _session():
    r = requests.post(f"{MB_URL}/api/session", json={"username": MB_EMAIL, "password": MB_PASSWORD})
    r.raise_for_status()
    return r.json()["id"]


def main():
    session_id = _session()
    headers = _headers(session_id)

    sql = (
        f"SELECT ROW_NUMBER() OVER (ORDER BY ({NEED_SCORE_EXPR}) DESC) AS `อันดับ`, "
        "province_th AS `จังหวัด`, amphoe_th AS `อำเภอ`, unit_th AS `ตำบล/แขวง`, "
        "pop_total_latest AS `ประชากรล่าสุด`, pop_year_latest AS `ปีประชากร`, "
        "ROUND(pop_growth_pct,2) AS `อัตราเติบโตประชากร (%)`, "
        "ROUND(100*pop_youth_share,1) AS `สัดส่วนเด็ก (%)`, ROUND(100*pop_elderly_share,1) AS `สัดส่วนผู้สูงอายุ (%)`, "
        "nearest_facility_name AS `สถานพยาบาลที่ใกล้ที่สุด`, ROUND(nearest_duration_s/60,1) AS `เวลาเดินทาง (นาที)`, "
        "ROUND(nearest_distance_m/1000,2) AS `ระยะทาง (กม.)`, "
        "factories_registered AS `จำนวนโรงงาน`, workers_registered AS `แรงงานในโรงงาน`, "
        "industrial_concentration AS `มีนิคมอุตสาหกรรมกระจุกตัว`, top_division_name_en AS `อุตสาหกรรมหลัก`, "
        "disease_burden_rate_per_100k AS `อัตราป่วย/แสนปชก.`, disease_burden_year AS `ปีข้อมูลอัตราป่วย`, "
        "ml_cluster_id AS `กลุ่ม ML`, ml_profile_name AS `บุคลิกพื้นที่ (ML)`, ml_stability AS `ความเสถียร ML`, "
        "ml_unstable AS `ML ไม่เสถียร`, "
        "cl_g1 AS `CL-G1 (ภูมิศาสตร์เมือง)`, cl_g2 AS `CL-G2 (อุตสาหกรรม)`, cl_g3 AS `CL-G3 (เศรษฐกิจพิเศษ)`, "
        "cl_d1 AS `CL-D1 (สูงวัย)`, cl_d2 AS `CL-D2 (เด็ก)`, cl_d3 AS `CL-D3 (แฝง)`, "
        f"ROUND({NEED_SCORE_EXPR},1) AS `คะแนนความจำเป็น (need_score)` "
        "FROM agg_area_profile WHERE catchment_tier = 'core' ORDER BY `คะแนนความจำเป็น (need_score)` DESC"
    )

    payload = {
        "name": "อันดับหน่วยพื้นที่ระดับ Core แบบละเอียด (Core-Tier Unit Ranking, Detailed)",
        "description": (
            "จัดอันดับหน่วยพื้นที่ทั้ง 11 แห่งที่ catchment_tier='core' ตามคะแนนความจำเป็น (need_score เดียวกับแดชบอร์ด 3/15) "
            "พร้อมข้อมูลครบทุกมิติต่อหน่วย: ประชากรและโครงสร้างอายุ, การเข้าถึงบริการ, อุตสาหกรรมและแรงงาน, อัตราป่วย, "
            "และผลการแบ่งกลุ่ม/ป้ายกำกับ ML ทั้งหมด (ML cluster, บุคลิกพื้นที่, ความเสถียร, ป้ายกำกับ CL-G1-3/CL-D1-3) -- "
            "เขต core คือหน่วยพื้นที่ใกล้ KMCH ที่สุดและมีลำดับความสำคัญเชิงปฏิบัติการสูงสุด"
        ),
        "collection_id": COLLECTION_ID,
        "display": "table",
        "visualization_settings": {},
        "dataset_query": {"type": "native", "native": {"query": sql, "template-tags": {}}, "database": DATABASE_ID},
    }
    r = requests.post(f"{MB_URL}/api/card", headers=headers, json=payload)
    r.raise_for_status()
    card_id = r.json()["id"]
    print(f"[metabase] created card {card_id}")

    dash = requests.get(f"{MB_URL}/api/dashboard/{DASH_ACTION_MATRIX}", headers=headers).json()
    existing = [
        {"id": dc["id"], "card_id": dc["card_id"], "col": dc["col"], "row": dc["row"],
         "size_x": dc["size_x"], "size_y": dc["size_y"],
         "parameter_mappings": dc.get("parameter_mappings", []), "series": dc.get("series", []),
         "visualization_settings": dc.get("visualization_settings", {})}
        for dc in dash["dashcards"]
    ]
    max_row = max(dc["row"] + dc["size_y"] for dc in existing)
    new_card = {"id": -1, "card_id": card_id, "col": 0, "row": max_row, "size_x": 24, "size_y": 12,
                "parameter_mappings": [], "series": []}
    r2 = requests.put(f"{MB_URL}/api/dashboard/{DASH_ACTION_MATRIX}/cards", headers=headers, json={"cards": existing + [new_card]})
    r2.raise_for_status()
    print(f"[metabase] added card {card_id} to dashboard {DASH_ACTION_MATRIX}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
