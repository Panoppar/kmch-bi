"""Dashboard 9: Population Deep-Dive -- many more angles on
fact_population_by_area beyond the pyramid/tier-trend already on
dashboard 1: gender ratio, density leaderboard, elderly/youth/dependency
trends over the full 2017-2025 span, province-level trend, and data
completeness (full vs total_only rows).

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_population_deepdive.py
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


def _field_filter_tag(name, display_name, field_id):
    return {
        "id": name, "name": name, "display-name": display_name, "type": "dimension",
        "dimension": ["field", field_id, None], "widget-type": "string/=", "default": None,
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


def _table_id(session_id, table_name):
    r = requests.get(f"{MB_URL}/api/database/{DATABASE_ID}?include=tables", headers=_headers(session_id))
    r.raise_for_status()
    for t in r.json()["tables"]:
        if t["name"] == table_name:
            return t["id"]
    raise RuntimeError(f"table {table_name} not found")


def _field_id(session_id, table_id, col_name):
    r = requests.get(f"{MB_URL}/api/table/{table_id}/query_metadata", headers=_headers(session_id))
    r.raise_for_status()
    for f in r.json()["fields"]:
        if f["name"] == col_name:
            return f["id"]
    raise RuntimeError(f"field {col_name} not found on table {table_id}")


def main():
    session_id = _session()
    t_dim_area = _table_id(session_id, "dim_area")
    f_province = _field_id(session_id, t_dim_area, "province_th")
    province_tag = {"province": _field_filter_tag("province", "จังหวัด", f_province)}

    c_gender = _create_card(
        session_id, display="bar",
        name="สัดส่วนประชากรชาย-หญิง รายจังหวัด (Gender Split by Province)",
        description="ผลรวมประชากรชาย/หญิง ของปีล่าสุดที่มีข้อมูล (fact_population_by_area.pop_male/pop_female) แยกตามจังหวัด",
        sql=(
            "SELECT a.province_th AS `จังหวัด`, SUM(f.pop_male) AS `ชาย`, SUM(f.pop_female) AS `หญิง` "
            "FROM fact_population_by_area f JOIN dim_area a ON a.area_key = f.area_key "
            "WHERE f.date_key = (SELECT MAX(date_key) FROM fact_population_by_area) [[AND {{province}}]] "
            "GROUP BY 1"
        ),
        template_tags=province_tag,
        viz_settings={"graph.dimensions": ["จังหวัด"], "graph.metrics": ["ชาย", "หญิง"]},
    )

    c_density = _create_card(
        session_id, display="table",
        name="หน่วยพื้นที่หนาแน่นประชากรที่สุด 10 อันดับ (Highest Population Density)",
        description="ประชากรต่อตารางกิโลเมตร (pop_total / dim_area.area_km2) ของปีล่าสุดที่มีข้อมูล -- เฉพาะหน่วยที่มีขนาดพื้นที่ (area_km2) บันทึกไว้",
        sql=(
            "SELECT a.unit_th AS `ตำบล/แขวง`, a.province_th AS `จังหวัด`, "
            "ROUND(f.pop_total / a.area_km2, 1) AS `ความหนาแน่น (คน/ตร.กม.)` "
            "FROM fact_population_by_area f JOIN dim_area a ON a.area_key = f.area_key "
            "WHERE f.date_key = (SELECT MAX(date_key) FROM fact_population_by_area) AND a.area_km2 > 0 [[AND {{province}}]] "
            "ORDER BY `ความหนาแน่น (คน/ตร.กม.)` DESC LIMIT 10"
        ),
        template_tags=province_tag,
    )

    c_elderly_trend = _create_card(
        session_id, display="line",
        name="แนวโน้มสัดส่วนผู้สูงอายุ 2560-2568 (Elderly Share Trend)",
        description="(ชาย+หญิง อายุ 60 ปีขึ้นไป) / ประชากรรวม ทั้งเขตให้บริการ รายปี -- เพิ่มจาก 16.5% (2560) เป็น 23.0% (2568)",
        sql=(
            "SELECT d.year_ce AS `ปี`, ROUND(100*SUM(f.coarse_male_60_plus+f.coarse_female_60_plus)/SUM(f.pop_total), 2) AS `สัดส่วนผู้สูงอายุ (%)` "
            "FROM fact_population_by_area f JOIN dim_date d ON d.date_key = f.date_key "
            "WHERE f.pop_total > 0 GROUP BY 1 ORDER BY 1"
        ),
        viz_settings={"graph.dimensions": ["ปี"], "graph.metrics": ["สัดส่วนผู้สูงอายุ (%)"]},
    )

    c_youth_trend = _create_card(
        session_id, display="line",
        name="แนวโน้มสัดส่วนเด็ก 2560-2568 (Youth Share Trend)",
        description="(ชาย+หญิง อายุ 0-14 ปี) / ประชากรรวม ทั้งเขตให้บริการ รายปี",
        sql=(
            "SELECT d.year_ce AS `ปี`, ROUND(100*SUM(f.coarse_male_0_14+f.coarse_female_0_14)/SUM(f.pop_total), 2) AS `สัดส่วนเด็ก (%)` "
            "FROM fact_population_by_area f JOIN dim_date d ON d.date_key = f.date_key "
            "WHERE f.pop_total > 0 GROUP BY 1 ORDER BY 1"
        ),
        viz_settings={"graph.dimensions": ["ปี"], "graph.metrics": ["สัดส่วนเด็ก (%)"]},
    )

    c_dependency = _create_card(
        session_id, display="line",
        name="อัตราส่วนภาระพึ่งพิง 2560-2568 (Dependency Ratio Trend)",
        description="(เด็ก 0-14 + ผู้สูงอายุ 60+) / ประชากรวัยทำงาน (15-59) x 100 -- ยิ่งสูง ยิ่งมีภาระพึ่งพิงต่อประชากรวัยทำงานมาก",
        sql=(
            "SELECT d.year_ce AS `ปี`, ROUND(100*SUM(f.coarse_male_0_14+f.coarse_female_0_14+f.coarse_male_60_plus+f.coarse_female_60_plus)"
            "/NULLIF(SUM(f.coarse_male_15_59+f.coarse_female_15_59),0), 2) AS `อัตราส่วนภาระพึ่งพิง` "
            "FROM fact_population_by_area f JOIN dim_date d ON d.date_key = f.date_key GROUP BY 1 ORDER BY 1"
        ),
        viz_settings={"graph.dimensions": ["ปี"], "graph.metrics": ["อัตราส่วนภาระพึ่งพิง"]},
    )

    c_province_trend = _create_card(
        session_id, display="line",
        name="แนวโน้มประชากรรายจังหวัด 2560-2568 (Population Trend by Province)",
        description="ผลรวมประชากรรายปี แยกตามจังหวัด (ต่างจากแนวโน้มตามระดับพื้นที่ในแดชบอร์ด 1 -- นี่คือมุมมองรายจังหวัดโดยตรง)",
        sql=(
            "SELECT d.year_ce AS `ปี`, a.province_th AS `จังหวัด`, SUM(f.pop_total) AS `ประชากรรวม` "
            "FROM fact_population_by_area f JOIN dim_area a ON a.area_key = f.area_key JOIN dim_date d ON d.date_key = f.date_key "
            "GROUP BY 1, 2 ORDER BY 2, 1"
        ),
        viz_settings={"graph.dimensions": ["ปี", "จังหวัด"], "graph.metrics": ["ประชากรรวม"]},
    )

    c_completeness = _create_card(
        session_id, display="pie",
        name="ความครบถ้วนของข้อมูลประชากร (Data Completeness by Source)",
        description="data_source='full' มีข้อมูลช่วงอายุละเอียดครบ, 'total_only' มีเฉพาะยอดรวม (ส่วนเติมข้อมูลย้อนหลัง 2560-2564 ของสมุทรปราการ/ฉะเชิงเทรา) -- แถวนับทุก (หน่วย, ปี) ไม่ใช่แค่หน่วยที่ไม่ซ้ำ",
        sql="SELECT CASE WHEN data_source='full' THEN 'ข้อมูลครบ (full)' ELSE 'เฉพาะยอดรวม (total_only)' END AS `ประเภทข้อมูล`, COUNT(*) AS `จำนวนแถว` FROM fact_population_by_area GROUP BY 1",
    )

    print(f"[metabase] created: gender={c_gender} density={c_density} elderly={c_elderly_trend} "
          f"youth={c_youth_trend} dependency={c_dependency} province_trend={c_province_trend} completeness={c_completeness}")

    dash9 = _create_dashboard(
        session_id,
        name="9. ประชากรเชิงลึก (Population Deep-Dive)",
        description="มุมมองเพิ่มเติมของ fact_population_by_area (DOPA) นอกเหนือจากพีระมิดประชากรและแนวโน้มตามระดับพื้นที่ในแดชบอร์ด 1 -- สัดส่วนเพศ ความหนาแน่น แนวโน้มผู้สูงอายุ/เด็ก/ภาระพึ่งพิง และความครบถ้วนของข้อมูล",
    )
    p_province9 = "e1f2a3b4"
    _set_dashboard_parameters(session_id, dash9, [_param(p_province9, "จังหวัด", "province")])

    def mapping(card_id):
        return [{"parameter_id": p_province9, "card_id": card_id, "target": ["dimension", ["template-tag", "province"]]}]

    _set_dashboard_cards(session_id, dash9, [
        {"id": -1, "card_id": c_gender, "col": 0, "row": 0, "size_x": 12, "size_y": 8, "parameter_mappings": mapping(c_gender), "series": []},
        {"id": -2, "card_id": c_density, "col": 12, "row": 0, "size_x": 12, "size_y": 8, "parameter_mappings": mapping(c_density), "series": []},
        {"id": -3, "card_id": c_elderly_trend, "col": 0, "row": 8, "size_x": 12, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -4, "card_id": c_youth_trend, "col": 12, "row": 8, "size_x": 12, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -5, "card_id": c_dependency, "col": 0, "row": 16, "size_x": 24, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -6, "card_id": c_province_trend, "col": 0, "row": 24, "size_x": 16, "size_y": 9, "parameter_mappings": [], "series": []},
        {"id": -7, "card_id": c_completeness, "col": 16, "row": 24, "size_x": 8, "size_y": 9, "parameter_mappings": [], "series": []},
    ])
    print(f"[metabase] dashboard 9 (Population Deep-Dive) id={dash9}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
