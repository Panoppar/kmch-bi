"""Adds 2 new dashboards covering gold's remaining fact/dim tables that had
no visualization anywhere yet: fact_income, fact_community_population,
fact_factory, fact_hdc_observation, fact_hdc_weekly_observation,
dim_catchment_place, dim_geography, dim_hdc_report. (fact_disease_ranking,
fact_population_by_area, fact_hospital_access, fact_migrant_worker_permit,
dim_area, dim_bma_zone, dim_industry_division, ml_area_*, agg_* are all
already covered across dashboards 1-4.)

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_source_data_dashboards.py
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


def _field_filter_tag(name, display_name, field_id, widget_type="string/="):
    return {
        "id": name, "name": name, "display-name": display_name, "type": "dimension",
        "dimension": ["field", field_id, None], "widget-type": widget_type, "default": None,
    }


def _create_card(session_id, *, name, description, sql, display, template_tags=None, viz_settings=None):
    payload = {
        "name": name, "description": description, "collection_id": COLLECTION_ID,
        "display": display, "visualization_settings": viz_settings or {},
        "dataset_query": {
            "type": "native",
            "native": {"query": sql, "template-tags": template_tags or {}},
            "database": DATABASE_ID,
        },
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
    r = requests.put(f"{MB_URL}/api/dashboard/{dashboard_id}", headers=_headers(session_id),
                      json={"parameters": parameters})
    r.raise_for_status()


def _set_dashboard_cards(session_id, dashboard_id, dashcards):
    r = requests.put(f"{MB_URL}/api/dashboard/{dashboard_id}/cards", headers=_headers(session_id),
                      json={"cards": dashcards})
    r.raise_for_status()


def _param(pid, name, slug):
    return {"id": pid, "name": name, "slug": slug, "type": "string/="}


def _field_id(session_id, table_id, col_name):
    r = requests.get(f"{MB_URL}/api/table/{table_id}/query_metadata", headers=_headers(session_id))
    r.raise_for_status()
    for f in r.json()["fields"]:
        if f["name"] == col_name:
            return f["id"]
    raise RuntimeError(f"field {col_name} not found on table {table_id}")


def _table_id(session_id, table_name):
    r = requests.get(f"{MB_URL}/api/database/{DATABASE_ID}?include=tables", headers=_headers(session_id))
    r.raise_for_status()
    for t in r.json()["tables"]:
        if t["name"] == table_name:
            return t["id"]
    raise RuntimeError(f"table {table_name} not found")


def main():
    session_id = _session()

    # Field ids needed for Field Filter template tags.
    t_fact_income = _table_id(session_id, "fact_income")
    t_dim_geo = _table_id(session_id, "dim_geography")
    t_dim_catchment_place = _table_id(session_id, "dim_catchment_place")
    f_geo_province = _field_id(session_id, t_dim_geo, "province_name")
    f_catchment_category = _field_id(session_id, t_dim_catchment_place, "category")
    f_catchment_tier = _field_id(session_id, t_dim_catchment_place, "market_tier")

    # =====================================================================
    # Dashboard 5: Economic & Community Source Data
    # =====================================================================
    c_income = _create_card(
        session_id, display="bar",
        name="รายได้เฉลี่ยต่อจังหวัด (NSO Average Income by Province)",
        description=(
            "รายได้เฉลี่ยรายจังหวัด จาก NSO -- ครอบคลุมทั้งประเทศ ไม่ใช่เฉพาะ 3 จังหวัดในเขตให้บริการ KMCH "
            "(ใช้ตัวกรองจังหวัดเพื่อโฟกัสเฉพาะที่สนใจ) แสดง 20 อันดับแรกตามค่าเฉลี่ย"
        ),
        sql=(
            "SELECT g.province_name AS `จังหวัด`, AVG(f.income_value) AS `รายได้เฉลี่ย` "
            "FROM fact_income f JOIN dim_geography g ON g.geo_key = f.geo_key "
            "WHERE 1=1 [[AND {{province}}]] "
            "GROUP BY 1 ORDER BY `รายได้เฉลี่ย` DESC LIMIT 20"
        ),
        template_tags={"province": _field_filter_tag("province", "จังหวัด", f_geo_province)},
        viz_settings={"graph.dimensions": ["จังหวัด"], "graph.metrics": ["รายได้เฉลี่ย"]},
    )

    c_community_type = _create_card(
        session_id, display="pie",
        name="ประชากรชุมชนตามประเภท (Community Population by Type)",
        description="ผลรวมประชากร (fact_community_population, ข้อมูล BMA) แยกตามประเภทชุมชน",
        sql="SELECT type_of_community AS `ประเภทชุมชน`, SUM(population) AS `ประชากรรวม` FROM fact_community_population WHERE population IS NOT NULL GROUP BY 1",
    )

    c_community_trend = _create_card(
        session_id, display="line",
        name="แนวโน้มประชากรชุมชนรายปี (Community Population Trend)",
        description="ผลรวมประชากรชุมชนรายปี แยกตามจังหวัด (fact_community_population, ข้อมูล BMA -- เฉพาะพื้นที่ที่ BMA มีข้อมูลทะเบียนชุมชน)",
        sql=(
            "SELECT d.year_ce AS `ปี`, g.province_name AS `จังหวัด`, SUM(f.population) AS `ประชากรรวม` "
            "FROM fact_community_population f JOIN dim_geography g ON g.geo_key = f.geo_key JOIN dim_date d ON d.date_key = f.date_key "
            "WHERE f.population IS NOT NULL GROUP BY 1, 2 ORDER BY 2, 1"
        ),
        viz_settings={"graph.dimensions": ["ปี", "จังหวัด"], "graph.metrics": ["ประชากรรวม"]},
    )

    c_factory_province = _create_card(
        session_id, display="bar",
        name="จำนวนโรงงานและแรงงานตามจังหวัด (Factories by Province)",
        description="จำนวนโรงงานที่ขึ้นทะเบียนกับ DIW และแรงงานรวม แยกตามจังหวัด (fact_factory, ภาพรวมทะเบียน ณ ปัจจุบัน ไม่ใช่ข้อมูลรายปี)",
        sql=(
            "SELECT g.province_name AS `จังหวัด`, COUNT(*) AS `จำนวนโรงงาน`, SUM(f.workers) AS `แรงงานรวม` "
            "FROM fact_factory f JOIN dim_geography g ON g.geo_key = f.geo_key GROUP BY 1 ORDER BY `จำนวนโรงงาน` DESC"
        ),
        viz_settings={"graph.dimensions": ["จังหวัด"], "graph.metrics": ["จำนวนโรงงาน", "แรงงานรวม"]},
    )

    dash5 = _create_dashboard(
        session_id,
        name="5. เศรษฐกิจและชุมชน (Economic & Community Source Data)",
        description="ข้อมูลต้นทางเศรษฐกิจและชุมชนที่ยังไม่เคยแสดงในแดชบอร์ดอื่น -- รายได้ (NSO), ประชากรชุมชน (BMA), และโรงงาน (DIW)",
    )
    p_province5 = "d5e6f7a8"
    _set_dashboard_parameters(session_id, dash5, [_param(p_province5, "จังหวัด", "province")])
    _set_dashboard_cards(session_id, dash5, [
        {"id": -1, "card_id": c_income, "col": 0, "row": 0, "size_x": 24, "size_y": 9,
         "parameter_mappings": [{"parameter_id": p_province5, "card_id": c_income, "target": ["dimension", ["template-tag", "province"]]}],
         "series": []},
        {"id": -2, "card_id": c_community_type, "col": 0, "row": 9, "size_x": 12, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -3, "card_id": c_community_trend, "col": 12, "row": 9, "size_x": 12, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -4, "card_id": c_factory_province, "col": 0, "row": 17, "size_x": 24, "size_y": 8, "parameter_mappings": [], "series": []},
    ])
    print(f"[metabase] dashboard 5 (Economic & Community) id={dash5}")

    # =====================================================================
    # Dashboard 6: Health & Reference Source Data
    # =====================================================================
    c_hdc_top = _create_card(
        session_id, display="bar",
        name="รายงาน HDC ที่มีข้อมูลมากที่สุด 10 อันดับ (Top HDC Reports by Volume)",
        description="จำนวนระเบียนข้อมูล (fact_hdc_observation) แยกตามรายงาน HDC -- บอกว่ารายงานใดมีข้อมูลสะสมมากที่สุด ไม่ใช่ตัวชี้วัดสุขภาพโดยตรง",
        sql=(
            "SELECT r.report_name AS `รายงาน`, COUNT(*) AS `จำนวนระเบียน` "
            "FROM fact_hdc_observation f JOIN dim_hdc_report r ON r.report_key = f.report_key "
            "GROUP BY 1 ORDER BY `จำนวนระเบียน` DESC LIMIT 10"
        ),
        viz_settings={"graph.dimensions": ["รายงาน"], "graph.metrics": ["จำนวนระเบียน"]},
    )

    c_hdc_catalog = _create_card(
        session_id, display="pie",
        name="หมวดหมู่รายงาน HDC (HDC Report Catalog by Subcatalog)",
        description="จำนวนรายงาน (dim_hdc_report, รายการอ้างอิง 116 รายงาน) แยกตามหมวดย่อย",
        sql="SELECT COALESCE(subcatalog_name, 'ไม่ระบุหมวด') AS `หมวดย่อย`, COUNT(*) AS `จำนวนรายงาน` FROM dim_hdc_report GROUP BY 1 ORDER BY 2 DESC",
    )

    c_weekly = _create_card(
        session_id, display="line",
        name="จำนวนระเบียนรายงานสัปดาห์ PM2.5 ตามสัปดาห์ (Weekly PM2.5-linked Reports, Record Volume)",
        description=(
            "จำนวนระเบียนที่มีข้อมูล (ไม่ใช่ค่าตัวชี้วัดสุขภาพ) ของ fact_hdc_weekly_observation แยกตามสัปดาห์ -- "
            "metric_variant (m/y/z/zy) ของ HDC ไม่มีคำอธิบายความหมายที่ชัดเจนจากต้นทาง จึงยังไม่นำค่า metric_value "
            "มารวมเป็นตัวชี้วัดเดียวในกราฟนี้ เพื่อไม่ให้ตีความคลาดเคลื่อน"
        ),
        sql=(
            "SELECT week_number AS `สัปดาห์`, COUNT(*) AS `จำนวนระเบียน` "
            "FROM fact_hdc_weekly_observation WHERE week_number IS NOT NULL GROUP BY 1 ORDER BY 1"
        ),
        viz_settings={"graph.dimensions": ["สัปดาห์"], "graph.metrics": ["จำนวนระเบียน"]},
    )

    c_geo_hierarchy = _create_card(
        session_id, display="bar",
        name="จำนวนเขตการปกครองตามระดับ (Admin Hierarchy Counts)",
        description="จำนวนแถวใน dim_geography แยกตามระดับการปกครอง (จังหวัด/อำเภอ/ตำบล) -- ครอบคลุมทั้งประเทศ ไม่ใช่เฉพาะเขตให้บริการ",
        sql="SELECT admin_level AS `ระดับ`, COUNT(*) AS `จำนวน` FROM dim_geography GROUP BY 1",
        viz_settings={"graph.dimensions": ["ระดับ"], "graph.metrics": ["จำนวน"]},
    )

    c_place_category = _create_card(
        session_id, display="bar",
        name="สถานที่ในเขตพื้นที่ตามหมวดหมู่ (Catchment Places by Category)",
        description="จำนวนสถานที่ (dim_catchment_place -- หมู่บ้าน/โรงเรียน/นิคมอุตสาหกรรม/ตลาด ฯลฯ) แยกตามหมวดหมู่",
        sql=(
            "SELECT category AS `หมวดหมู่`, COUNT(*) AS `จำนวน` FROM dim_catchment_place "
            "WHERE 1=1 [[AND {{tier}}]] GROUP BY 1 ORDER BY `จำนวน` DESC"
        ),
        template_tags={"tier": _field_filter_tag("tier", "ระดับศักยภาพตลาด", f_catchment_tier)},
        viz_settings={"graph.dimensions": ["หมวดหมู่"], "graph.metrics": ["จำนวน"]},
    )

    c_place_map = _create_card(
        session_id, display="map",
        name="แผนที่สถานที่ในเขตพื้นที่ (Catchment Places Map)",
        description="ตำแหน่งสถานที่ทั้งหมด 1,333 แห่ง (จุดกึ่งกลางตำบล/แขวงที่สถานที่ตั้งอยู่ ไม่ใช่พิกัดจริงของสถานที่ -- ดูหมายเหตุใน dim_catchment_place) กรองตามหมวดหมู่/ระดับศักยภาพตลาดได้",
        sql=(
            "SELECT lat AS `ละติจูด`, lon AS `ลองจิจูด`, place_name_th AS `ชื่อสถานที่`, "
            "category AS `หมวดหมู่`, market_tier AS `ระดับศักยภาพตลาด` "
            "FROM dim_catchment_place WHERE lat IS NOT NULL [[AND {{category}}]] [[AND {{tier}}]]"
        ),
        template_tags={
            "category": _field_filter_tag("category", "หมวดหมู่", f_catchment_category),
            "tier": _field_filter_tag("tier", "ระดับศักยภาพตลาด", f_catchment_tier),
        },
        viz_settings={"map.type": "pin", "map.latitude_column": "ละติจูด", "map.longitude_column": "ลองจิจูด"},
    )

    dash6 = _create_dashboard(
        session_id,
        name="6. สุขภาพและข้อมูลอ้างอิง (Health & Reference Source Data)",
        description="ข้อมูลต้นทางด้านสุขภาพ (HDC) และข้อมูลอ้างอิง (สถานที่ในเขตพื้นที่, เขตการปกครอง) ที่ยังไม่เคยแสดงในแดชบอร์ดอื่น",
    )
    p_category6, p_tier6 = "c1d2e3f4", "a9b8c7d6"
    _set_dashboard_parameters(session_id, dash6, [
        _param(p_category6, "หมวดหมู่สถานที่", "category"),
        _param(p_tier6, "ระดับศักยภาพตลาด", "tier"),
    ])
    _set_dashboard_cards(session_id, dash6, [
        {"id": -1, "card_id": c_hdc_top, "col": 0, "row": 0, "size_x": 24, "size_y": 9, "parameter_mappings": [], "series": []},
        {"id": -2, "card_id": c_hdc_catalog, "col": 0, "row": 9, "size_x": 12, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -3, "card_id": c_geo_hierarchy, "col": 12, "row": 9, "size_x": 12, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -4, "card_id": c_weekly, "col": 0, "row": 17, "size_x": 24, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -5, "card_id": c_place_category, "col": 0, "row": 25, "size_x": 12, "size_y": 8,
         "parameter_mappings": [{"parameter_id": p_tier6, "card_id": c_place_category, "target": ["dimension", ["template-tag", "tier"]]}],
         "series": []},
        {"id": -6, "card_id": c_place_map, "col": 12, "row": 25, "size_x": 12, "size_y": 10,
         "parameter_mappings": [
             {"parameter_id": p_category6, "card_id": c_place_map, "target": ["dimension", ["template-tag", "category"]]},
             {"parameter_id": p_tier6, "card_id": c_place_map, "target": ["dimension", ["template-tag", "tier"]]},
         ], "series": []},
    ])
    print(f"[metabase] dashboard 6 (Health & Reference) id={dash6}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
