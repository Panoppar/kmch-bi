"""Dashboard 12: Community & Disease Deep-Dive -- more angles on
fact_community_population (BMA) and fact_disease_ranking (DDS) beyond
what's on dashboards 4/5: top districts by community population, overall
gender split, a named disease trend over years (COVID-19 in Bangkok, a
real declining trend 2024-2026), and a case-fatality-rate leaderboard
nationwide.

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_community_disease_deepdive.py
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

    c_districts = _create_card(
        session_id, display="bar",
        name="เขต/อำเภอที่มีประชากรชุมชนมากที่สุด 10 อันดับ (Top Districts by Community Population)",
        description="ผลรวมประชากรชุมชน (fact_community_population, ข้อมูล BMA) แยกตามเขต/อำเภอ",
        sql="SELECT g.district_name AS `เขต/อำเภอ`, SUM(f.population) AS `ประชากรรวม` FROM fact_community_population f JOIN dim_geography g ON g.geo_key=f.geo_key WHERE g.district_name IS NOT NULL GROUP BY 1 ORDER BY `ประชากรรวม` DESC LIMIT 10",
        viz_settings={"graph.dimensions": ["เขต/อำเภอ"], "graph.metrics": ["ประชากรรวม"]},
    )

    c_gender = _create_card(
        session_id, display="pie",
        name="สัดส่วนประชากรชุมชนชาย-หญิง (Community Population Gender Split)",
        description="ผลรวมประชากรชุมชนชาย/หญิง ทุกแถวที่มีข้อมูล (fact_community_population)",
        sql="SELECT 'ชาย' AS `เพศ`, SUM(male) AS `จำนวน` FROM fact_community_population UNION ALL SELECT 'หญิง', SUM(female) FROM fact_community_population",
    )

    c_covid_trend = _create_card(
        session_id, display="line",
        name="แนวโน้มอัตราป่วย COVID-19 กรุงเทพมหานคร (COVID-19 Rate Trend, Bangkok)",
        description="อัตราป่วยต่อแสนประชากร (rate_per_100k) ของ COVID-19 ในกรุงเทพมหานคร รายปีที่มีข้อมูล -- แนวโน้มลดลงต่อเนื่อง (ตัวอย่างการใช้ fact_disease_ranking ติดตามโรคใดโรคหนึ่งข้ามปี)",
        sql=(
            "SELECT d.year_ce AS `ปี`, f.rate_per_100k AS `อัตราป่วยต่อแสนประชากร` "
            "FROM fact_disease_ranking f JOIN dim_disease dd ON dd.disease_key=f.disease_key "
            "JOIN dim_geography g ON g.geo_key=f.geo_key JOIN dim_date d ON d.date_key=f.date_key "
            "WHERE g.province_name='กรุงเทพมหานคร' AND dd.disease_name='COVID-19' ORDER BY d.year_ce"
        ),
        viz_settings={"graph.dimensions": ["ปี"], "graph.metrics": ["อัตราป่วยต่อแสนประชากร"]},
    )

    c_fatality = _create_card(
        session_id, display="table",
        name="โรคที่มีอัตราป่วยตายสูงสุด 10 อันดับ ทั่วประเทศ (Highest Case-Fatality Rate, Nationwide)",
        description="case_fatality_pct สูงสุด (fact_disease_ranking) ทั่วประเทศ ทุกจังหวัด/ปีที่มีข้อมูล -- ไม่ใช่เฉพาะ 3 จังหวัดในเขตให้บริการ",
        sql=(
            "SELECT dd.disease_name AS `โรค`, g.province_name AS `จังหวัด`, d.year_ce AS `ปี`, f.case_fatality_pct AS `อัตราป่วยตาย (%)` "
            "FROM fact_disease_ranking f JOIN dim_disease dd ON dd.disease_key=f.disease_key "
            "JOIN dim_geography g ON g.geo_key=f.geo_key JOIN dim_date d ON d.date_key=f.date_key "
            "WHERE f.case_fatality_pct > 0 ORDER BY f.case_fatality_pct DESC LIMIT 10"
        ),
    )

    print(f"[metabase] created: districts={c_districts} gender={c_gender} covid={c_covid_trend} fatality={c_fatality}")

    dash12 = _create_dashboard(
        session_id,
        name="12. ชุมชนและโรคเชิงลึก (Community & Disease Deep-Dive)",
        description="มุมมองเพิ่มเติมของ fact_community_population (BMA) และ fact_disease_ranking (DDS) นอกเหนือจากแดชบอร์ด 4/5 -- เขตที่มีประชากรมากที่สุด สัดส่วนเพศ แนวโน้ม COVID-19 และโรคที่มีอัตราตายสูงสุด",
    )
    _set_dashboard_cards(session_id, dash12, [
        {"id": -1, "card_id": c_districts, "col": 0, "row": 0, "size_x": 16, "size_y": 9, "parameter_mappings": [], "series": []},
        {"id": -2, "card_id": c_gender, "col": 16, "row": 0, "size_x": 8, "size_y": 9, "parameter_mappings": [], "series": []},
        {"id": -3, "card_id": c_covid_trend, "col": 0, "row": 9, "size_x": 12, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -4, "card_id": c_fatality, "col": 12, "row": 9, "size_x": 12, "size_y": 8, "parameter_mappings": [], "series": []},
    ])
    print(f"[metabase] dashboard 12 (Community & Disease Deep-Dive) id={dash12}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
