"""Dashboard 17: Action Matrix -- area-level drill-down table.

For every sub-district: its dynamically-computed cluster persona, which
external driver is most extreme there relative to the regional average
(z-score based), a real cluster-shift indicator (compares the 2 actual
kmch-ml run dates in ml_area_profile_cluster -- currently 0 shifts, will
light up the day a unit actually moves cluster), and a rule-based
recommended hospital action.

The map card's pin click updates this dashboard's own `persona` filter
(Metabase "Update dashboard filter" click behavior), which the drill-down
table and KPI cards are wired to -- clicking a pin narrows the table to
that persona's areas without leaving the page.

Same dynamic-role principle as dashboards 14/15/16: no cluster_id is
hardcoded, every role/persona is computed live via RANK() OVER (...).

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_action_matrix.py
"""

import os

import requests

import _ids  # kmch-bi: Metabase ids by name, see _ids.py

MB_URL = os.environ.get("MB_URL", "http://localhost:3000")
MB_EMAIL = os.environ["MB_EMAIL"]
MB_PASSWORD = os.environ["MB_PASSWORD"]
DATABASE_ID = _ids.database_id()  # kmch-bi: looked up by name (was 2)
COLLECTION_ID = _ids.collection_id()  # kmch-bi: looked up by name (was 3)

FIELD_AAP_CLUSTER = _ids.field_id("agg_area_profile", "ml_cluster_id")  # kmch-bi: by name (was 522)
FIELD_AAP_PROVINCE = _ids.field_id("agg_area_profile", "province_th")  # kmch-bi: by name (was 534)

ROLES_CTE = (
    "roles AS ("
    "  SELECT ml_cluster_id, "
    "    RANK() OVER (ORDER BY pct_units_industrial DESC) AS industrial_rank, "
    "    RANK() OVER (ORDER BY pop_growth_pct_avg DESC) AS growth_rank "
    "  FROM agg_segment_summary"
    "), "
    "elderly_rank AS ("
    "  SELECT ml_cluster_id, RANK() OVER (ORDER BY AVG(pop_elderly_share) DESC) AS elderly_rank "
    "  FROM agg_area_profile WHERE ml_cluster_id IS NOT NULL GROUP BY ml_cluster_id"
    ")"
)

# z-score the 5 external drivers across all areas, then pick the single
# most extreme (largest absolute z-score) as that area's "dominant driver".
ZSCORE_CTE = (
    "zscored AS ("
    "  SELECT area_key, "
    "    (disease_burden_rate_per_100k - AVG(disease_burden_rate_per_100k) OVER()) / NULLIF(STDDEV_POP(disease_burden_rate_per_100k) OVER(),0) AS z_disease, "
    "    (pop_elderly_share - AVG(pop_elderly_share) OVER()) / NULLIF(STDDEV_POP(pop_elderly_share) OVER(),0) AS z_elderly, "
    "    (pop_growth_pct - AVG(pop_growth_pct) OVER()) / NULLIF(STDDEV_POP(pop_growth_pct) OVER(),0) AS z_growth, "
    "    (nearest_duration_s - AVG(nearest_duration_s) OVER()) / NULLIF(STDDEV_POP(nearest_duration_s) OVER(),0) AS z_access, "
    "    (workers_registered - AVG(workers_registered) OVER()) / NULLIF(STDDEV_POP(workers_registered) OVER(),0) AS z_workers "
    "  FROM agg_area_profile"
    ")"
)

SHIFT_CTE = (
    "shift AS ("
    "  SELECT n.area_key, o.cluster_id AS old_cluster, n.cluster_id AS new_cluster "
    "  FROM (SELECT area_key, cluster_id FROM ml_area_profile_cluster WHERE run_date = (SELECT MAX(run_date) FROM ml_area_profile_cluster)) n "
    "  JOIN (SELECT area_key, cluster_id FROM ml_area_profile_cluster WHERE run_date = "
    "    (SELECT MAX(run_date) FROM ml_area_profile_cluster WHERE run_date < (SELECT MAX(run_date) FROM ml_area_profile_cluster))) o "
    "  ON o.area_key = n.area_key"
    ")"
)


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


def main():
    session_id = _session()
    cluster_tag = _field_filter_tag("cluster", "บุคลิกพื้นที่ (Cluster)", FIELD_AAP_CLUSTER)
    province_tag = _field_filter_tag("province", "จังหวัด", FIELD_AAP_PROVINCE)

    c_shift_kpi = _create_card(
        session_id, display="scalar",
        name="หน่วยพื้นที่ที่เปลี่ยนกลุ่ม ML ระหว่าง 2 รอบล่าสุด (Cluster Shift Count)",
        description=(
            "เทียบ cluster_id ของแต่ละหน่วยพื้นที่ระหว่างรอบ ML ล่าสุด 2 รอบจริงใน ml_area_profile_cluster -- "
            "ปัจจุบันเป็น 0 เพราะมีเพียง 2 รอบและยังไม่มีหน่วยใดเปลี่ยนกลุ่ม ตัวเลขนี้จะเปลี่ยนเมื่อ kmch-ml รันใหม่แล้วผลเปลี่ยนจริง"
        ),
        sql=f"WITH {SHIFT_CTE} SELECT COUNT(*) AS `หน่วยที่เปลี่ยนกลุ่ม` FROM shift WHERE old_cluster <> new_cluster",
    )

    table_sql = (
        f"WITH {ROLES_CTE}, {ZSCORE_CTE}, {SHIFT_CTE} "
        "SELECT agg_area_profile.province_th AS `จังหวัด`, agg_area_profile.amphoe_th AS `อำเภอ`, agg_area_profile.unit_th AS `ตำบล/แขวง`, "
        "agg_area_profile.ml_profile_name AS `บุคลิกพื้นที่ (ML)`, "
        "CASE "
        "  WHEN ABS(z.z_disease) >= GREATEST(ABS(z.z_elderly),ABS(z.z_growth),ABS(z.z_access),ABS(z.z_workers)) THEN 'อัตราป่วย' "
        "  WHEN ABS(z.z_elderly) >= GREATEST(ABS(z.z_disease),ABS(z.z_growth),ABS(z.z_access),ABS(z.z_workers)) THEN 'สัดส่วนผู้สูงอายุ' "
        "  WHEN ABS(z.z_growth) >= GREATEST(ABS(z.z_disease),ABS(z.z_elderly),ABS(z.z_access),ABS(z.z_workers)) THEN 'อัตราเติบโตประชากร' "
        "  WHEN ABS(z.z_access) >= GREATEST(ABS(z.z_disease),ABS(z.z_elderly),ABS(z.z_growth),ABS(z.z_workers)) THEN 'เวลาเดินทาง' "
        "  ELSE 'แรงงานโรงงาน' "
        "END AS `ตัวขับเคลื่อนเด่น`, "
        "CASE WHEN s.old_cluster IS NULL THEN 'ไม่มีข้อมูลรอบก่อน' WHEN s.old_cluster = s.new_cluster THEN 'ไม่เปลี่ยนแปลง' "
        "  ELSE CONCAT('เปลี่ยนจาก ', s.old_cluster, ' เป็น ', s.new_cluster) END AS `การเปลี่ยนกลุ่ม`, "
        "CASE "
        "  WHEN agg_area_profile.ml_unstable = 1 THEN 'ตรวจสอบก่อน (ผล ML ไม่เสถียร)' "
        "  WHEN r.industrial_rank = 1 THEN 'ส่งหน่วยตรวจสุขภาพแรงงานเคลื่อนที่ (อาชีวอนามัย)' "
        "  WHEN er.elderly_rank = 1 THEN 'จัดบริการผู้สูงอายุ/เทเลเมดิซีนเชิงรุก' "
        "  WHEN r.growth_rank = 1 THEN 'เพิ่มบริการกุมารเวช/สูติ รองรับประชากรเพิ่ม' "
        "  ELSE 'ติดตามตามรอบปกติ' "
        "END AS `คำแนะนำเชิงปฏิบัติการ` "
        "FROM agg_area_profile "
        "JOIN zscored z ON z.area_key = agg_area_profile.area_key "
        "JOIN roles r ON r.ml_cluster_id = agg_area_profile.ml_cluster_id "
        "JOIN elderly_rank er ON er.ml_cluster_id = agg_area_profile.ml_cluster_id "
        "LEFT JOIN shift s ON s.area_key = agg_area_profile.area_key "
        "WHERE 1=1 [[AND {{cluster}}]] [[AND {{province}}]] "
        "ORDER BY agg_area_profile.province_th, agg_area_profile.amphoe_th, agg_area_profile.unit_th"
    )
    c_table = _create_card(
        session_id, display="table",
        name="ตารางปฏิบัติการระดับพื้นที่ (Area Action Matrix)",
        description=(
            "ทุกหน่วยพื้นที่ (312 แห่ง) พร้อมบุคลิกพื้นที่, ตัวขับเคลื่อนภายนอกที่เด่นที่สุด (z-score เทียบค่าเฉลี่ยทั้งหมด), "
            "สถานะการเปลี่ยนกลุ่ม ML จริงระหว่าง 2 รอบล่าสุด, และคำแนะนำเชิงปฏิบัติการตามกฎ -- ค้นหา/กรองได้ด้วยตัวกรองด้านบน"
        ),
        sql=table_sql,
        template_tags={"cluster": cluster_tag, "province": province_tag},
    )

    # Map used purely as a click-to-filter trigger for the table above --
    # same persona map as dashboard 16, reused here so a pin click can set
    # this dashboard's own `cluster` filter (Metabase click behavior).
    map_sql = (
        "SELECT d.centroid_lat AS `ละติจูด`, d.centroid_lon AS `ลองจิจูด`, agg_area_profile.unit_th AS `ตำบล/แขวง`, "
        "agg_area_profile.ml_cluster_id AS `กลุ่ม ML`, agg_area_profile.ml_profile_name AS `บุคลิกพื้นที่` "
        "FROM dim_area d JOIN agg_area_profile ON agg_area_profile.area_key = d.area_key "
        "WHERE 1=1 [[AND {{cluster}}]] [[AND {{province}}]]"
    )
    c_map = _create_card(
        session_id, display="map",
        name="แผนที่คลิกเพื่อกรองตาราง (Click-to-Filter Map)",
        description="คลิกที่จุดบนแผนที่เพื่อกรองตารางด้านล่างตามกลุ่ม ML ของพื้นที่นั้น (ตั้งค่า click behavior เชื่อมกับตัวกรอง cluster ของแดชบอร์ดนี้)",
        sql=map_sql,
        template_tags={"cluster": cluster_tag, "province": province_tag},
        viz_settings={"map.type": "pin", "map.latitude_column": "ละติจูด", "map.longitude_column": "ลองจิจูด"},
    )

    print(f"[metabase] created: shift_kpi={c_shift_kpi} table={c_table} map={c_map}")

    dash17 = _create_dashboard(
        session_id,
        name="17. ตารางปฏิบัติการเชิงพื้นที่ (Action Matrix)",
        description=(
            "ตารางค้นหา/กรองระดับหน่วยพื้นที่ พร้อมคำแนะนำเชิงปฏิบัติการตามกฎและสถานะการเปลี่ยนกลุ่ม ML จริง -- "
            "คลิกจุดบนแผนที่เพื่อกรองตารางทันที กรองตามบุคลิกพื้นที่/จังหวัดได้ด้วย"
        ),
    )
    p_cluster = "b2c3d4e5f6a1"
    p_province = "c3d4e5f6a1b2"
    _set_dashboard_parameters(session_id, dash17, [
        _param(p_cluster, "บุคลิกพื้นที่", "cluster"),
        _param(p_province, "จังหวัด", "province"),
    ])
    pm_table = [
        {"parameter_id": p_cluster, "card_id": c_table, "target": ["dimension", ["template-tag", "cluster"]]},
        {"parameter_id": p_province, "card_id": c_table, "target": ["dimension", ["template-tag", "province"]]},
    ]
    pm_map = [
        {"parameter_id": p_cluster, "card_id": c_map, "target": ["dimension", ["template-tag", "cluster"]]},
        {"parameter_id": p_province, "card_id": c_map, "target": ["dimension", ["template-tag", "province"]]},
    ]
    # Click behavior: clicking a map pin sets this dashboard's `cluster`
    # filter to that pin's "กลุ่ม ML" column value.
    map_click_behavior = {
        "click_behavior": {
            "type": "crossfilter",
            "parameterMapping": {
                p_cluster: {
                    "id": p_cluster,
                    "source": {"type": "column", "id": "กลุ่ม ML", "name": "กลุ่ม ML"},
                    "target": {"type": "parameter", "id": p_cluster},
                }
            },
        }
    }
    _set_dashboard_cards(session_id, dash17, [
        {"id": -1, "card_id": c_shift_kpi, "col": 0, "row": 0, "size_x": 8, "size_y": 5, "parameter_mappings": [], "series": []},
        {"id": -2, "card_id": c_map, "col": 0, "row": 5, "size_x": 24, "size_y": 12, "parameter_mappings": pm_map,
         "series": [], "visualization_settings": map_click_behavior},
        {"id": -3, "card_id": c_table, "col": 0, "row": 17, "size_x": 24, "size_y": 14, "parameter_mappings": pm_table, "series": []},
    ])
    print(f"[metabase] dashboard 17 (Action Matrix) id={dash17}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
