"""Dashboard 11: Income Deep-Dive -- more angles on fact_income (NSO)
beyond the province bar chart on dashboard 5: breakdown by socioeconomic
class and income-source category, plus a 2023->2025 year-over-year
change leaderboard (only 2 years exist, so this is a 2-point comparison,
not a long trend).

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_income_deepdive.py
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
    r = requests.put(f"{MB_URL}/api/dashboard/{dashboard_id}/cards", headers=_headers(session_id), json={"cards": dashcards})
    r.raise_for_status()


def main():
    session_id = _session()

    c_class = _create_card(
        session_id, display="bar",
        name="รายได้เฉลี่ยตามกลุ่มอาชีพ (Income by Socioeconomic Class)",
        description="รายได้เฉลี่ย (fact_income.income_value) แยกตาม soc_eco_class1 -- ลูกจ้างมีจำนวนมากที่สุด แต่ผู้ประกอบธุรกิจส่วนตัว (นอกเกษตร) มีรายได้เฉลี่ยสูงสุด",
        sql="SELECT soc_eco_class1 AS `กลุ่มอาชีพ`, ROUND(AVG(income_value),2) AS `รายได้เฉลี่ย`, COUNT(*) AS `จำนวนตัวอย่าง` FROM fact_income GROUP BY 1 ORDER BY `รายได้เฉลี่ย` DESC",
        viz_settings={"graph.dimensions": ["กลุ่มอาชีพ"], "graph.metrics": ["รายได้เฉลี่ย"]},
    )

    c_source = _create_card(
        session_id, display="bar",
        name="รายได้เฉลี่ยตามประเภทรายได้ (Income by Source Category)",
        description="รายได้เฉลี่ย แยกตาม source_income1 (รายได้ประจำ/รายได้ทั้งสิ้นต่อเดือน/รายได้ไม่ประจำ) -- 3 ประเภทนี้วัดคนละมิติ ไม่ควรบวกรวมกัน",
        sql="SELECT source_income1 AS `ประเภทรายได้`, ROUND(AVG(income_value),2) AS `รายได้เฉลี่ย` FROM fact_income GROUP BY 1 ORDER BY `รายได้เฉลี่ย` DESC",
        viz_settings={"graph.dimensions": ["ประเภทรายได้"], "graph.metrics": ["รายได้เฉลี่ย"]},
    )

    c_yoy = _create_card(
        session_id, display="table",
        name="การเปลี่ยนแปลงรายได้เฉลี่ย 2566 เทียบ 2568 รายจังหวัด (YoY Income Change)",
        description="เปลี่ยนแปลง % ของรายได้เฉลี่ยรายจังหวัด ระหว่างปี 2566 และ 2568 (มีข้อมูลแค่ 2 ปีนี้ -- ไม่ใช่แนวโน้มระยะยาว) เรียงจากเปลี่ยนแปลงมากไปน้อย",
        sql=(
            "SELECT y23.province_name AS `จังหวัด`, ROUND(y23.avg_inc,2) AS `รายได้เฉลี่ย 2566`, "
            "ROUND(y25.avg_inc,2) AS `รายได้เฉลี่ย 2568`, ROUND(100*(y25.avg_inc-y23.avg_inc)/y23.avg_inc,2) AS `เปลี่ยนแปลง (%)` "
            "FROM (SELECT g.province_name, AVG(f.income_value) avg_inc FROM fact_income f JOIN dim_geography g ON g.geo_key=f.geo_key JOIN dim_date d ON d.date_key=f.date_key WHERE d.year_ce=2023 GROUP BY 1) y23 "
            "JOIN (SELECT g.province_name, AVG(f.income_value) avg_inc FROM fact_income f JOIN dim_geography g ON g.geo_key=f.geo_key JOIN dim_date d ON d.date_key=f.date_key WHERE d.year_ce=2025 GROUP BY 1) y25 "
            "ON y25.province_name = y23.province_name "
            "ORDER BY `เปลี่ยนแปลง (%)` DESC"
        ),
    )

    print(f"[metabase] created: class={c_class} source={c_source} yoy={c_yoy}")

    dash11 = _create_dashboard(
        session_id,
        name="11. รายได้เชิงลึก (Income Deep-Dive)",
        description="มุมมองเพิ่มเติมของ fact_income (NSO) นอกเหนือจากรายได้เฉลี่ยรายจังหวัดในแดชบอร์ด 5 -- แยกตามกลุ่มอาชีพ ประเภทรายได้ และการเปลี่ยนแปลงระหว่างปี 2566-2568",
    )
    _set_dashboard_cards(session_id, dash11, [
        {"id": -1, "card_id": c_class, "col": 0, "row": 0, "size_x": 12, "size_y": 9, "parameter_mappings": [], "series": []},
        {"id": -2, "card_id": c_source, "col": 12, "row": 0, "size_x": 12, "size_y": 9, "parameter_mappings": [], "series": []},
        {"id": -3, "card_id": c_yoy, "col": 0, "row": 9, "size_x": 24, "size_y": 12, "parameter_mappings": [], "series": []},
    ])
    print(f"[metabase] dashboard 11 (Income Deep-Dive) id={dash11}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
