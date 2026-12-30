"""Adds a 4th dashboard -- basic descriptive/reference cards that don't fit
the decision-specific framing of the other 3 (Executive Overview /
Segmentation & ML / Operational-Outreach): tier distribution, a province
rollup, industrial context, disease ranking detail, migrant nationality
breakdown, access-time distribution, and population growth/decline
leaderboards. Run AFTER build_dashboards.py and add_enhancements.py.

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_basic_dashboard.py
"""

import os

import requests

import _ids  # kmch-bi: Metabase ids by name, see _ids.py

MB_URL = os.environ.get("MB_URL", "http://localhost:3000")
MB_EMAIL = os.environ["MB_EMAIL"]
MB_PASSWORD = os.environ["MB_PASSWORD"]
DATABASE_ID = _ids.database_id()  # kmch-bi: looked up by name (was 2)
COLLECTION_ID = _ids.collection_id()  # kmch-bi: looked up by name (was 3)

FIELD_AAP_PROVINCE = _ids.field_id("agg_area_profile", "province_th")  # kmch-bi: by name (was 534)
FIELD_AAP_TIER = _ids.field_id("agg_area_profile", "catchment_tier")  # kmch-bi: by name (was 530)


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


def main():
    session_id = _session()
    province_tag = {"province": _field_filter_tag("province", "จังหวัด", FIELD_AAP_PROVINCE)}
    province_tier_tags = {
        "province": _field_filter_tag("province", "จังหวัด", FIELD_AAP_PROVINCE),
        "tier": _field_filter_tag("tier", "ระดับพื้นที่", FIELD_AAP_TIER),
    }

    c_tier = _create_card(
        session_id, display="pie",
        name="สัดส่วนหน่วยพื้นที่ตามระดับ (Catchment Tier)",
        description="จำนวนหน่วยพื้นที่ (dim_area) แยกตาม catchment_tier -- core/primary/extended คือเขตให้บริการหลัก, bkk_other/province_other คือพื้นที่นอกเขตหลัก",
        sql="SELECT catchment_tier AS `ระดับพื้นที่`, COUNT(*) AS `จำนวนหน่วย` FROM agg_area_profile WHERE 1=1 [[AND {{province}}]] GROUP BY 1",
        template_tags=province_tag,
    )

    c_province = _create_card(
        session_id, display="table",
        name="สรุปรายจังหวัด (Province Summary)",
        description="จำนวนหน่วยพื้นที่ ประชากร โรงงาน และแรงงานในโรงงาน รวมตามจังหวัด",
        sql=(
            "SELECT province_th AS `จังหวัด`, COUNT(*) AS `จำนวนหน่วย`, "
            "SUM(pop_total_latest) AS `ประชากรรวม`, SUM(factories_registered) AS `จำนวนโรงงาน`, "
            "SUM(workers_registered) AS `แรงงานในโรงงานรวม` "
            "FROM agg_area_profile WHERE 1=1 [[AND {{province}}]] [[AND {{tier}}]] GROUP BY 1 ORDER BY `ประชากรรวม` DESC"
        ),
        template_tags=province_tier_tags,
    )

    c_industry = _create_card(
        session_id, display="bar",
        name="อุตสาหกรรมหลัก 10 อันดับ (Top Industrial Divisions)",
        description="จำนวนแรงงานในโรงงานรวม แยกตามหมวดอุตสาหกรรม (TSIC 2 หลัก) สูงสุด 10 อันดับ ทั้ง 3 จังหวัดในเขตให้บริการ",
        sql=(
            "SELECT d.division_name_en AS `หมวดอุตสาหกรรม`, SUM(iu.workers) AS `จำนวนแรงงาน` "
            "FROM agg_industrial_concentration_by_unit_division iu "
            "JOIN dim_industry_division d ON d.division_code = iu.division_code "
            "GROUP BY 1 ORDER BY `จำนวนแรงงาน` DESC LIMIT 10"
        ),
        viz_settings={"graph.dimensions": ["หมวดอุตสาหกรรม"], "graph.metrics": ["จำนวนแรงงาน"]},
    )

    c_disease = _create_card(
        session_id, display="table",
        name="โรคที่มีอัตราป่วยสูงสุดต่อจังหวัด (Top Diseases by Province)",
        description=(
            "อัตราป่วยต่อแสนประชากร (rate_per_100k) สูงสุด 5 อันดับต่อจังหวัด ของปีล่าสุดที่จังหวัดนั้นมีข้อมูล -- "
            "มาจากคลังข้อมูลโรคสำรอง (health-region PDF) ไม่ใช่ API ของ DDS โดยตรง (DDS ยังขัดข้องอยู่)"
        ),
        sql=(
            "SELECT g.province_name AS `จังหวัด`, dd.disease_name AS `โรค`, f.rate_per_100k AS `อัตราป่วยต่อแสนประชากร`, "
            "f.rank AS `อันดับ`, d.year_ce AS `ปี` "
            "FROM fact_disease_ranking f "
            "JOIN dim_geography g ON g.geo_key = f.geo_key "
            "JOIN dim_disease dd ON dd.disease_key = f.disease_key "
            "JOIN dim_date d ON d.date_key = f.date_key "
            "WHERE g.province_name IN ('กรุงเทพมหานคร','สมุทรปราการ','ฉะเชิงเทรา') "
            "AND f.rank <= 5 "
            "AND d.year_ce = (SELECT MAX(d2.year_ce) FROM fact_disease_ranking f2 JOIN dim_date d2 ON d2.date_key = f2.date_key WHERE f2.geo_key = f.geo_key) "
            "ORDER BY g.province_name, f.rank"
        ),
    )

    c_migrant = _create_card(
        session_id, display="pie",
        name="แรงงานต่างด้าวตามสัญชาติ (Migrant Worker by Nationality)",
        description="จำนวนใบอนุญาตแรงงานต่างด้าวรวมทุกเขต/เดือนที่มีข้อมูล แยกตามสัญชาติ (เฉพาะ 3 หมวดที่มีข้อมูลแยกสัญชาติ)",
        sql=(
            "SELECT nationality AS `สัญชาติ`, SUM(total) AS `จำนวนใบอนุญาตรวม` "
            "FROM fact_migrant_worker_permit WHERE nationality IS NOT NULL GROUP BY 1 ORDER BY 2 DESC"
        ),
    )

    c_access = _create_card(
        session_id, display="bar",
        name="การกระจายเวลาเดินทางถึงโรงพยาบาลที่ใกล้ที่สุด (Access Time Distribution)",
        description="จำนวนหน่วยพื้นที่ แบ่งตามช่วงเวลาเดินทาง (นาที) ถึงโรงพยาบาล/สถานที่ที่ใกล้ที่สุด",
        sql=(
            "SELECT CASE "
            "WHEN nearest_duration_s/60 < 15 THEN '< 15 นาที' "
            "WHEN nearest_duration_s/60 < 30 THEN '15-30 นาที' "
            "WHEN nearest_duration_s/60 < 45 THEN '30-45 นาที' "
            "WHEN nearest_duration_s/60 < 60 THEN '45-60 นาที' "
            "ELSE '60 นาทีขึ้นไป' END AS `ช่วงเวลาเดินทาง`, "
            "CASE WHEN nearest_duration_s/60 < 15 THEN 1 WHEN nearest_duration_s/60 < 30 THEN 2 "
            "WHEN nearest_duration_s/60 < 45 THEN 3 WHEN nearest_duration_s/60 < 60 THEN 4 ELSE 5 END AS ord, "
            "COUNT(*) AS `จำนวนหน่วย` "
            "FROM agg_area_profile WHERE nearest_duration_s IS NOT NULL [[AND {{province}}]] [[AND {{tier}}]] "
            "GROUP BY 1, 2 ORDER BY ord"
        ),
        template_tags=province_tier_tags,
        viz_settings={"graph.dimensions": ["ช่วงเวลาเดินทาง"], "graph.metrics": ["จำนวนหน่วย"]},
    )

    c_growth = _create_card(
        session_id, display="table",
        name="หน่วยพื้นที่ประชากรเติบโตเร็วที่สุด 10 อันดับ (Top Growth)",
        description="หน่วยพื้นที่ที่ pop_growth_pct สูงสุด (เทียบปีแรกสุดกับปีล่าสุดที่มีข้อมูล DOPA ของแต่ละหน่วย)",
        sql=(
            "SELECT province_th AS `จังหวัด`, unit_th AS `ตำบล/แขวง`, pop_growth_pct AS `อัตราเติบโต (%)`, "
            "pop_total_latest AS `ประชากรล่าสุด` "
            "FROM agg_area_profile WHERE pop_growth_pct IS NOT NULL [[AND {{province}}]] "
            "ORDER BY pop_growth_pct DESC LIMIT 10"
        ),
        template_tags=province_tag,
    )

    c_decline = _create_card(
        session_id, display="table",
        name="หน่วยพื้นที่ประชากรลดลงมากที่สุด 10 อันดับ (Top Decline)",
        description="หน่วยพื้นที่ที่ pop_growth_pct ต่ำสุด (ติดลบมากสุด) เทียบปีแรกสุดกับปีล่าสุดที่มีข้อมูล DOPA ของแต่ละหน่วย",
        sql=(
            "SELECT province_th AS `จังหวัด`, unit_th AS `ตำบล/แขวง`, pop_growth_pct AS `อัตราเติบโต (%)`, "
            "pop_total_latest AS `ประชากรล่าสุด` "
            "FROM agg_area_profile WHERE pop_growth_pct IS NOT NULL [[AND {{province}}]] "
            "ORDER BY pop_growth_pct ASC LIMIT 10"
        ),
        template_tags=province_tag,
    )

    print(f"[metabase] created cards: tier={c_tier} province={c_province} industry={c_industry} "
          f"disease={c_disease} migrant={c_migrant} access={c_access} growth={c_growth} decline={c_decline}")

    dash_id = _create_dashboard(
        session_id,
        name="4. ข้อมูลพื้นฐาน (Basic Reference)",
        description=(
            "ข้อมูลพื้นฐานเชิงพรรณนา สำหรับสำรวจ/อ้างอิงทั่วไป ไม่ผูกกับการตัดสินใจเฉพาะเจาะจงแบบ 3 แดชบอร์ดแรก -- "
            "สัดส่วนระดับพื้นที่ สรุปรายจังหวัด บริบทอุตสาหกรรม อันดับโรค สัญชาติแรงงานต่างด้าว การกระจายเวลาเดินทาง "
            "และหน่วยพื้นที่ที่ประชากรเปลี่ยนแปลงมากที่สุด"
        ),
    )
    p_province, p_tier = "b1a2c3d4", "f5e6a7b8"
    _set_dashboard_parameters(session_id, dash_id, [
        _param(p_province, "จังหวัด", "province"),
        _param(p_tier, "ระดับพื้นที่", "tier"),
    ])

    def mapping(card_id, tags):
        out = []
        for tag in tags:
            pid = {"province": p_province, "tier": p_tier}[tag]
            out.append({"parameter_id": pid, "card_id": card_id, "target": ["dimension", ["template-tag", tag]]})
        return out

    dashcards = [
        {"id": -1, "card_id": c_tier, "col": 0, "row": 0, "size_x": 12, "size_y": 8,
         "parameter_mappings": mapping(c_tier, ["province"]), "series": []},
        {"id": -2, "card_id": c_province, "col": 12, "row": 0, "size_x": 12, "size_y": 8,
         "parameter_mappings": mapping(c_province, ["province", "tier"]), "series": []},
        {"id": -3, "card_id": c_industry, "col": 0, "row": 8, "size_x": 24, "size_y": 8,
         "parameter_mappings": [], "series": []},
        {"id": -4, "card_id": c_disease, "col": 0, "row": 16, "size_x": 24, "size_y": 10,
         "parameter_mappings": [], "series": []},
        {"id": -5, "card_id": c_migrant, "col": 0, "row": 26, "size_x": 12, "size_y": 8,
         "parameter_mappings": [], "series": []},
        {"id": -6, "card_id": c_access, "col": 12, "row": 26, "size_x": 12, "size_y": 8,
         "parameter_mappings": mapping(c_access, ["province", "tier"]), "series": []},
        {"id": -7, "card_id": c_growth, "col": 0, "row": 34, "size_x": 12, "size_y": 8,
         "parameter_mappings": mapping(c_growth, ["province"]), "series": []},
        {"id": -8, "card_id": c_decline, "col": 12, "row": 34, "size_x": 12, "size_y": 8,
         "parameter_mappings": mapping(c_decline, ["province"]), "series": []},
    ]
    _set_dashboard_cards(session_id, dash_id, dashcards)
    print(f"[metabase] dashboard 4 (Basic Reference) id={dash_id}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
