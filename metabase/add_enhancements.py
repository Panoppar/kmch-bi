"""Adds to the 3 segmentation dashboards (built by build_dashboards.py):
a population pyramid, a catchment map, a data-freshness indicator per
dashboard, and dashboard filters (province / catchment tier / ML cluster)
wired to the cards that can use them. Run this AFTER build_dashboards.py
has already created dashboards 1-3 and cards 1-10 (hardcodes those ids).

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_enhancements.py
"""

import os

import requests

import _ids  # kmch-bi: Metabase ids by name, see _ids.py

MB_URL = os.environ.get("MB_URL", "http://localhost:3000")
MB_EMAIL = os.environ["MB_EMAIL"]
MB_PASSWORD = os.environ["MB_PASSWORD"]
DATABASE_ID = _ids.database_id()  # kmch-bi: looked up by name (was 2)
COLLECTION_ID = _ids.collection_id()  # kmch-bi: looked up by name (was 3)
# kmch-bi: looked up by name (were 1, 2, 3)
DASH_EXEC, DASH_SEG, DASH_OPS = (_ids.dashboard_id(_ids.DASH_EXEC_NAME), _ids.dashboard_id(_ids.DASH_SEG_NAME),
                                 _ids.dashboard_id(_ids.DASH_OPS_NAME))
WORKLIST_CARD = _ids.card_id(_ids.WORKLIST_CARD_NAME)

# Field ids (from GET /api/table/{id}/query_metadata), used for Field
# Filter template tags so Metabase renders proper dropdown widgets instead
# of free-text boxes.
FIELD_AAP_PROVINCE = _ids.field_id("agg_area_profile", "province_th")  # kmch-bi: by name (was 534)
FIELD_AAP_TIER = _ids.field_id("agg_area_profile", "catchment_tier")  # kmch-bi: by name (was 530)
FIELD_AAP_CLUSTER = _ids.field_id("agg_area_profile", "ml_cluster_id")  # kmch-bi: by name (was 522)
FIELD_APTT_TIER = _ids.field_id("agg_population_trend_by_tier", "catchment_tier")  # kmch-bi: by name (was 538)
FIELD_DIM_AREA_PROVINCE = _ids.field_id("dim_area", "province_th")  # kmch-bi: by name (was 138)
FIELD_DIM_AREA_TIER = _ids.field_id("dim_area", "catchment_tier")  # kmch-bi: by name (was 146)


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


def _update_card_query(session_id, card_id, *, sql, template_tags, description=None):
    payload = {
        "dataset_query": {
            "type": "native",
            "native": {"query": sql, "template-tags": template_tags},
            "database": DATABASE_ID,
        },
    }
    if description is not None:
        payload["description"] = description
    r = requests.put(f"{MB_URL}/api/card/{card_id}", headers=_headers(session_id), json=payload)
    r.raise_for_status()


def _get_dashboard(session_id, dashboard_id):
    r = requests.get(f"{MB_URL}/api/dashboard/{dashboard_id}", headers=_headers(session_id))
    r.raise_for_status()
    return r.json()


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

    # -------------------------------------------------------------------
    # New card: Population Pyramid (added to Dashboard 1, Executive Overview)
    # Filterable by province/catchment tier via a CTE over dim_area, so the
    # filter tags appear exactly once regardless of the 10 UNION branches.
    # -------------------------------------------------------------------
    pyramid_sql = (
        "WITH filtered_areas AS ("
        "  SELECT area_key FROM dim_area WHERE 1=1 [[AND {{province}}]] [[AND {{tier}}]]"
        ") "
        "SELECT '00-04' AS `ช่วงอายุ`, 1 AS ord, -SUM(fine_male_0_4) AS `ชาย`, SUM(fine_female_0_4) AS `หญิง` "
        "FROM fact_population_by_area WHERE date_key=(SELECT MAX(date_key) FROM fact_population_by_area) AND area_key IN (SELECT area_key FROM filtered_areas) "
        "UNION ALL SELECT '05-09', 2, -SUM(fine_male_5_9), SUM(fine_female_5_9) FROM fact_population_by_area WHERE date_key=(SELECT MAX(date_key) FROM fact_population_by_area) AND area_key IN (SELECT area_key FROM filtered_areas) "
        "UNION ALL SELECT '10-14', 3, -SUM(fine_male_10_14), SUM(fine_female_10_14) FROM fact_population_by_area WHERE date_key=(SELECT MAX(date_key) FROM fact_population_by_area) AND area_key IN (SELECT area_key FROM filtered_areas) "
        "UNION ALL SELECT '15-17', 4, -SUM(fine_male_15_17), SUM(fine_female_15_17) FROM fact_population_by_area WHERE date_key=(SELECT MAX(date_key) FROM fact_population_by_area) AND area_key IN (SELECT area_key FROM filtered_areas) "
        "UNION ALL SELECT '18-22', 5, -SUM(fine_male_18_22), SUM(fine_female_18_22) FROM fact_population_by_area WHERE date_key=(SELECT MAX(date_key) FROM fact_population_by_area) AND area_key IN (SELECT area_key FROM filtered_areas) "
        "UNION ALL SELECT '23-29', 6, -SUM(fine_male_23_29), SUM(fine_female_23_29) FROM fact_population_by_area WHERE date_key=(SELECT MAX(date_key) FROM fact_population_by_area) AND area_key IN (SELECT area_key FROM filtered_areas) "
        "UNION ALL SELECT '30-39', 7, -SUM(fine_male_30_39), SUM(fine_female_30_39) FROM fact_population_by_area WHERE date_key=(SELECT MAX(date_key) FROM fact_population_by_area) AND area_key IN (SELECT area_key FROM filtered_areas) "
        "UNION ALL SELECT '40-49', 8, -SUM(fine_male_40_49), SUM(fine_female_40_49) FROM fact_population_by_area WHERE date_key=(SELECT MAX(date_key) FROM fact_population_by_area) AND area_key IN (SELECT area_key FROM filtered_areas) "
        "UNION ALL SELECT '50-59', 9, -SUM(fine_male_50_59), SUM(fine_female_50_59) FROM fact_population_by_area WHERE date_key=(SELECT MAX(date_key) FROM fact_population_by_area) AND area_key IN (SELECT area_key FROM filtered_areas) "
        "UNION ALL SELECT '60+', 10, -SUM(fine_male_60_plus), SUM(fine_female_60_plus) FROM fact_population_by_area WHERE date_key=(SELECT MAX(date_key) FROM fact_population_by_area) AND area_key IN (SELECT area_key FROM filtered_areas) "
        "ORDER BY ord"
    )
    c_pyramid = _create_card(
        session_id, display="bar",
        name="พีระมิดประชากร (Population Pyramid)",
        description=(
            "โครงสร้างประชากรแยกอายุและเพศ ของปีล่าสุดที่มีข้อมูล (DOPA) -- แท่งฝั่งซ้าย (ค่าติดลบ) คือชาย "
            "ฝั่งขวาคือหญิง ใช้กรองตามจังหวัด/ระดับพื้นที่ได้ด้านบนแดชบอร์ด เฉพาะหน่วยที่มีข้อมูล data_source='full' "
            "เท่านั้นที่มีข้อมูลช่วงอายุละเอียด (หน่วย total_only จะไม่ถูกนับในกราฟนี้)"
        ),
        sql=pyramid_sql,
        template_tags={
            "province": _field_filter_tag("province", "จังหวัด", FIELD_DIM_AREA_PROVINCE),
            "tier": _field_filter_tag("tier", "ระดับพื้นที่", FIELD_DIM_AREA_TIER),
        },
        viz_settings={
            "graph.dimensions": ["ช่วงอายุ"], "graph.metrics": ["ชาย", "หญิง"],
            "stackable.stack_type": None,
            "graph.x_axis.axis_enabled": True,
        },
    )
    print(f"[metabase] created population pyramid card id={c_pyramid}")

    # -------------------------------------------------------------------
    # New card: Catchment Map (added to Dashboard 2, Segmentation & ML)
    # Pin map over dim_area/agg_area_profile centroids -- tooltip carries
    # tier/cluster/stability so hovering a pin tells the segmentation story
    # even without per-pin colour-by-category (Metabase pin maps don't
    # support that natively); the province/tier/cluster filters let the
    # user narrow down which pins show instead.
    # -------------------------------------------------------------------
    map_sql = (
        "SELECT a.centroid_lat AS `ละติจูด`, a.centroid_lon AS `ลองจิจูด`, "
        "p.unit_th AS `ตำบล/แขวง`, p.catchment_tier AS `ระดับพื้นที่`, "
        "p.ml_cluster_id AS `กลุ่ม ML`, p.ml_profile_name AS `ลักษณะกลุ่ม ML`, p.ml_stability AS `ความเสถียร` "
        "FROM dim_area a JOIN agg_area_profile p ON p.area_key = a.area_key "
        "WHERE 1=1 [[AND {{province}}]] [[AND {{tier}}]] [[AND {{cluster}}]]"
    )
    c_map = _create_card(
        session_id, display="map",
        name="แผนที่หน่วยพื้นที่ตามกลุ่ม ML (Catchment Map)",
        description=(
            "ตำแหน่งหน่วยพื้นที่ทั้งหมด (จุดกึ่งกลางตำบล/แขวง) พร้อมข้อมูลระดับพื้นที่และกลุ่ม ML เมื่อชี้ที่จุด -- "
            "ใช้ตัวกรองด้านบนเพื่อดูเฉพาะจังหวัด/ระดับพื้นที่/กลุ่มที่สนใจ"
        ),
        sql=map_sql,
        template_tags={
            "province": _field_filter_tag("province", "จังหวัด", FIELD_AAP_PROVINCE),
            "tier": _field_filter_tag("tier", "ระดับพื้นที่", FIELD_AAP_TIER),
            "cluster": _field_filter_tag("cluster", "กลุ่ม ML", FIELD_AAP_CLUSTER),
        },
        viz_settings={
            "map.type": "pin", "map.latitude_column": "ละติจูด", "map.longitude_column": "ลองจิจูด",
        },
    )
    print(f"[metabase] created catchment map card id={c_map}")

    # -------------------------------------------------------------------
    # New cards: data-freshness indicator, one per dashboard (all read the
    # same agg_area_profile.built_at -- the whole table is rebuilt in one
    # pipeline run, so MAX(built_at) is effectively "when this pipeline run
    # finished", not a per-row event time).
    # -------------------------------------------------------------------
    freshness_sql = "SELECT MAX(built_at) AS `ข้อมูลล่าสุดเมื่อ` FROM agg_area_profile"
    freshness_desc = "เวลาที่ข้อมูลในแดชบอร์ดนี้ถูกคำนวณล่าสุด (ทั้งตารางถูกสร้างใหม่ทุกครั้งที่รัน pipeline ไม่ใช่ทีละแถว)"
    c_fresh_exec = _create_card(session_id, display="scalar", name="ข้อมูลล่าสุดเมื่อ (Executive)", description=freshness_desc, sql=freshness_sql)
    c_fresh_seg = _create_card(session_id, display="scalar", name="ข้อมูลล่าสุดเมื่อ (Segmentation)", description=freshness_desc, sql=freshness_sql)
    c_fresh_ops = _create_card(session_id, display="scalar", name="ข้อมูลล่าสุดเมื่อ (Operational)", description=freshness_desc, sql=freshness_sql)
    print(f"[metabase] created freshness cards id={c_fresh_exec},{c_fresh_seg},{c_fresh_ops}")

    # -------------------------------------------------------------------
    # Update existing cards to accept the province/tier/cluster filters.
    # -------------------------------------------------------------------
    # Dashboard 1 cards: c1 (total population), c2 (total units) -- both
    # query agg_area_profile directly.
    _update_card_query(
        session_id, _ids.base_card(1),  # kmch-bi: was card 1
        sql="SELECT SUM(pop_total_latest) AS `ประชากรรวม` FROM agg_area_profile WHERE 1=1 [[AND {{province}}]] [[AND {{tier}}]]",
        template_tags={
            "province": _field_filter_tag("province", "จังหวัด", FIELD_AAP_PROVINCE),
            "tier": _field_filter_tag("tier", "ระดับพื้นที่", FIELD_AAP_TIER),
        },
    )
    _update_card_query(
        session_id, _ids.base_card(2),  # kmch-bi: was card 2
        sql="SELECT COUNT(*) AS `จำนวนหน่วย` FROM agg_area_profile WHERE is_catchment = 1 [[AND {{province}}]] [[AND {{tier}}]]",
        template_tags={
            "province": _field_filter_tag("province", "จังหวัด", FIELD_AAP_PROVINCE),
            "tier": _field_filter_tag("tier", "ระดับพื้นที่", FIELD_AAP_TIER),
        },
    )
    # c4 (population trend by tier) -- only has catchment_tier, no province.
    _update_card_query(
        session_id, _ids.base_card(4),  # kmch-bi: was card 4
        sql=(
            "SELECT year_ce AS `ปี`, catchment_tier AS `ระดับพื้นที่`, pop_total AS `ประชากรรวม` "
            "FROM agg_population_trend_by_tier WHERE 1=1 [[AND {{tier}}]] ORDER BY catchment_tier, year_ce"
        ),
        template_tags={"tier": _field_filter_tag("tier", "ระดับพื้นที่", FIELD_APTT_TIER)},
    )

    # Dashboard 2 cards: c5 (detail table), c6 (cross-tab), c7 (unstable list).
    _update_card_query(
        session_id, _ids.base_card(5),  # kmch-bi: was card 5
        sql=(
            "SELECT province_th AS `จังหวัด`, amphoe_th AS `อำเภอ`, unit_th AS `ตำบล/แขวง`, "
            "catchment_tier AS `ระดับพื้นที่`, cl_g1 AS `ป้ายกำกับภูมิศาสตร์ (CL-G1)`, "
            "cl_d1 AS `ป้ายกำกับประชากร (CL-D1)`, ml_cluster_id AS `กลุ่ม ML`, "
            "ml_profile_name AS `ลักษณะกลุ่ม ML`, ml_stability AS `ความเสถียร`, "
            "CASE WHEN ml_unstable = 1 THEN 'ไม่เสถียร' ELSE 'ปกติ' END AS `สถานะความเสถียร` "
            "FROM agg_area_profile WHERE 1=1 [[AND {{province}}]] [[AND {{tier}}]] [[AND {{cluster}}]] "
            "ORDER BY province_th, amphoe_th, unit_th"
        ),
        template_tags={
            "province": _field_filter_tag("province", "จังหวัด", FIELD_AAP_PROVINCE),
            "tier": _field_filter_tag("tier", "ระดับพื้นที่", FIELD_AAP_TIER),
            "cluster": _field_filter_tag("cluster", "กลุ่ม ML", FIELD_AAP_CLUSTER),
        },
    )
    _update_card_query(
        session_id, _ids.base_card(6),  # kmch-bi: was card 6
        sql=(
            "SELECT cl_g1 AS `ป้ายกำกับภูมิศาสตร์ (CL-G1)`, ml_cluster_id AS `กลุ่ม ML`, COUNT(*) AS `จำนวนหน่วย` "
            "FROM agg_area_profile WHERE cl_g1 IS NOT NULL AND ml_cluster_id IS NOT NULL "
            "[[AND {{province}}]] [[AND {{tier}}]] [[AND {{cluster}}]] "
            "GROUP BY cl_g1, ml_cluster_id ORDER BY cl_g1, ml_cluster_id"
        ),
        template_tags={
            "province": _field_filter_tag("province", "จังหวัด", FIELD_AAP_PROVINCE),
            "tier": _field_filter_tag("tier", "ระดับพื้นที่", FIELD_AAP_TIER),
            "cluster": _field_filter_tag("cluster", "กลุ่ม ML", FIELD_AAP_CLUSTER),
        },
    )
    _update_card_query(
        session_id, _ids.base_card(7),  # kmch-bi: was card 7
        sql=(
            "SELECT province_th AS `จังหวัด`, unit_th AS `ตำบล/แขวง`, ml_cluster_id AS `กลุ่ม ML`, "
            "ml_profile_name AS `ลักษณะกลุ่ม ML`, ml_stability AS `ความเสถียร` "
            "FROM agg_area_profile WHERE ml_unstable = 1 [[AND {{province}}]] [[AND {{tier}}]] [[AND {{cluster}}]] "
            "ORDER BY ml_stability ASC"
        ),
        template_tags={
            "province": _field_filter_tag("province", "จังหวัด", FIELD_AAP_PROVINCE),
            "tier": _field_filter_tag("tier", "ระดับพื้นที่", FIELD_AAP_TIER),
            "cluster": _field_filter_tag("cluster", "กลุ่ม ML", FIELD_AAP_CLUSTER),
        },
    )

    # Dashboard 3 card: c8 (worklist).
    _update_card_query(
        session_id, _ids.base_card(8),  # kmch-bi: was card 8
        sql=(
            "SELECT province_th AS `จังหวัด`, amphoe_th AS `อำเภอ`, unit_th AS `ตำบล/แขวง`, "
            "catchment_tier AS `ระดับพื้นที่`, ROUND(nearest_duration_s/60, 1) AS `เวลาเดินทางถึงที่ใกล้สุด (นาที)`, "
            "pop_growth_pct AS `อัตราเติบโตประชากร (%)`, disease_burden_rate_per_100k AS `ภาระโรครวมต่อแสนประชากร (ระดับจังหวัด)`, "
            "ml_profile_name AS `ลักษณะกลุ่ม ML`, "
            "CASE WHEN ml_unstable = 1 THEN 'ไม่เสถียร' ELSE 'ปกติ' END AS `สถานะความเสถียร`, "
            "ROUND(COALESCE(nearest_duration_s, 0) / 60 "
            "+ GREATEST(COALESCE(pop_growth_pct, 0), 0) * 2 "
            "+ COALESCE(disease_burden_rate_per_100k, 0) / 100 "
            "+ COALESCE(ml_unstable, 0) * 20, 1) AS `คะแนนความจำเป็น (need_score)` "
            "FROM agg_area_profile WHERE is_catchment = 1 [[AND {{province}}]] [[AND {{tier}}]] [[AND {{cluster}}]] "
            "ORDER BY `คะแนนความจำเป็น (need_score)` DESC LIMIT 50"
        ),
        template_tags={
            "province": _field_filter_tag("province", "จังหวัด", FIELD_AAP_PROVINCE),
            "tier": _field_filter_tag("tier", "ระดับพื้นที่", FIELD_AAP_TIER),
            "cluster": _field_filter_tag("cluster", "กลุ่ม ML", FIELD_AAP_CLUSTER),
        },
    )
    print("[metabase] updated cards 1,2,4,5,6,7,8 with filter template tags")

    # -------------------------------------------------------------------
    # Dashboard parameters + mappings.
    # -------------------------------------------------------------------
    p_province, p_tier, p_cluster = "a1b2c3d4", "e5f6a7b8", "c9d0e1f2"

    # Dashboard 1: Executive Overview -- province + tier filters, mapped to
    # c1, c2 (both), c4 (tier only), plus the new pyramid and freshness cards.
    _set_dashboard_parameters(session_id, DASH_EXEC, [
        _param(p_province, "จังหวัด", "province"),
        _param(p_tier, "ระดับพื้นที่", "tier"),
    ])
    d1 = _get_dashboard(session_id, DASH_EXEC)
    existing = [
        {"id": dc["id"], "card_id": dc["card_id"], "col": dc["col"], "row": dc["row"],
         "size_x": dc["size_x"], "size_y": dc["size_y"], "parameter_mappings": [], "series": dc.get("series", [])}
        for dc in d1["dashcards"]
    ]
    pm = {1: ["province", "tier"], 2: ["province", "tier"], 4: ["tier"]}
    for dc in existing:
        for tag in pm.get(dc["card_id"], []):
            pid = {"province": p_province, "tier": p_tier}[tag]
            dc["parameter_mappings"].append({
                "parameter_id": pid, "card_id": dc["card_id"],
                "target": ["dimension", ["template-tag", tag]],
            })
    max_row = max((dc["row"] + dc["size_y"] for dc in existing), default=0)
    new_cards = [
        {"id": -1, "card_id": c_fresh_exec, "col": 0, "row": max_row, "size_x": 8, "size_y": 4, "parameter_mappings": [], "series": []},
        {"id": -2, "card_id": c_pyramid, "col": 0, "row": max_row + 4, "size_x": 24, "size_y": 10,
         "parameter_mappings": [
             {"parameter_id": p_province, "card_id": c_pyramid, "target": ["dimension", ["template-tag", "province"]]},
             {"parameter_id": p_tier, "card_id": c_pyramid, "target": ["dimension", ["template-tag", "tier"]]},
         ], "series": []},
    ]
    _set_dashboard_cards(session_id, DASH_EXEC, existing + new_cards)
    print("[metabase] dashboard 1: added filters + pyramid + freshness")

    # Dashboard 2: Segmentation & ML -- province + tier + cluster, mapped to
    # c5, c6, c7, plus the new map and freshness cards.
    _set_dashboard_parameters(session_id, DASH_SEG, [
        _param(p_province, "จังหวัด", "province"),
        _param(p_tier, "ระดับพื้นที่", "tier"),
        _param(p_cluster, "กลุ่ม ML", "cluster"),
    ])
    d2 = _get_dashboard(session_id, DASH_SEG)
    existing = [
        {"id": dc["id"], "card_id": dc["card_id"], "col": dc["col"], "row": dc["row"],
         "size_x": dc["size_x"], "size_y": dc["size_y"], "parameter_mappings": [], "series": dc.get("series", [])}
        for dc in d2["dashcards"]
    ]
    pm2 = {5: ["province", "tier", "cluster"], 6: ["province", "tier", "cluster"], 7: ["province", "tier", "cluster"]}
    for dc in existing:
        for tag in pm2.get(dc["card_id"], []):
            pid = {"province": p_province, "tier": p_tier, "cluster": p_cluster}[tag]
            dc["parameter_mappings"].append({
                "parameter_id": pid, "card_id": dc["card_id"],
                "target": ["dimension", ["template-tag", tag]],
            })
    max_row = max((dc["row"] + dc["size_y"] for dc in existing), default=0)
    new_cards = [
        {"id": -1, "card_id": c_fresh_seg, "col": 0, "row": max_row, "size_x": 8, "size_y": 4, "parameter_mappings": [], "series": []},
        {"id": -2, "card_id": c_map, "col": 0, "row": max_row + 4, "size_x": 24, "size_y": 12,
         "parameter_mappings": [
             {"parameter_id": p_province, "card_id": c_map, "target": ["dimension", ["template-tag", "province"]]},
             {"parameter_id": p_tier, "card_id": c_map, "target": ["dimension", ["template-tag", "tier"]]},
             {"parameter_id": p_cluster, "card_id": c_map, "target": ["dimension", ["template-tag", "cluster"]]},
         ], "series": []},
    ]
    _set_dashboard_cards(session_id, DASH_SEG, existing + new_cards)
    print("[metabase] dashboard 2: added filters + map + freshness")

    # Dashboard 3: Operational / Outreach -- province + tier + cluster,
    # mapped to c8 only (c9/c10 are zone-grain, no catchment columns).
    _set_dashboard_parameters(session_id, DASH_OPS, [
        _param(p_province, "จังหวัด", "province"),
        _param(p_tier, "ระดับพื้นที่", "tier"),
        _param(p_cluster, "กลุ่ม ML", "cluster"),
    ])
    d3 = _get_dashboard(session_id, DASH_OPS)
    existing = [
        {"id": dc["id"], "card_id": dc["card_id"], "col": dc["col"], "row": dc["row"],
         "size_x": dc["size_x"], "size_y": dc["size_y"], "parameter_mappings": [], "series": dc.get("series", [])}
        for dc in d3["dashcards"]
    ]
    for dc in existing:
        if dc["card_id"] == WORKLIST_CARD:  # kmch-bi: was card 8
            dc["parameter_mappings"] = [
                {"parameter_id": p_province, "card_id": WORKLIST_CARD, "target": ["dimension", ["template-tag", "province"]]},
                {"parameter_id": p_tier, "card_id": WORKLIST_CARD, "target": ["dimension", ["template-tag", "tier"]]},
                {"parameter_id": p_cluster, "card_id": WORKLIST_CARD, "target": ["dimension", ["template-tag", "cluster"]]},
            ]
    max_row = max((dc["row"] + dc["size_y"] for dc in existing), default=0)
    new_cards = [
        {"id": -1, "card_id": c_fresh_ops, "col": 0, "row": max_row, "size_x": 8, "size_y": 4, "parameter_mappings": [], "series": []},
    ]
    _set_dashboard_cards(session_id, DASH_OPS, existing + new_cards)
    print("[metabase] dashboard 3: added filters + freshness")

    print("[metabase] done")


if __name__ == "__main__":
    main()
