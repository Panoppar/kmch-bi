"""Dashboard 16: Spatial & External Intelligence -- Overview.

Combines ML spatial clustering (ml_area_profile_cluster / agg_area_profile)
with external contextual data (disease burden, factories/workers, travel
time, elderly share) at the sub-district grain. KPI/alert strip, a
persona-colored pin map (no polygon boundaries exist in this warehouse --
see docs/clinical-dwh.html caveats -- so this is the Metabase-native
ceiling, not a true choropleth), a normalized driver-comparison bar vs the
regional baseline, and 2 time-series trend cards built from the only real
time series this warehouse has (disease burden by year, migrant permits by
month) -- both grains are explicitly labeled in their descriptions, not
papered over.

No "External Factor category" dropdown that swaps a chart's metric:
Metabase native cards don't support that cleanly, so each external driver
gets its own card instead (consistent with every other dashboard here).

Persona labels are NOT a static cluster_id -> name lookup table: they are
computed live via RANK() OVER (...) against agg_segment_summary /
agg_area_profile, same dynamic-role principle as dashboards 14/15, so they
stay correct if kmch-ml reruns and cluster characteristics change.

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_spatial_intelligence_overview.py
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

PERSONA_CTE = (
    "persona_rank AS ("
    "  SELECT ml_cluster_id, ml_profile_name, n_units, avg_stability, pct_unstable, "
    "    pop_total_avg, pop_growth_pct_avg, pct_units_industrial, avg_dist_to_kmch_km, "
    "    RANK() OVER (ORDER BY pct_units_industrial DESC) AS industrial_rank, "
    "    RANK() OVER (ORDER BY pop_growth_pct_avg DESC) AS growth_rank, "
    "    RANK() OVER (ORDER BY pop_growth_pct_avg ASC) AS decline_rank, "
    "    RANK() OVER (ORDER BY pop_total_avg DESC) AS density_rank, "
    "    RANK() OVER (ORDER BY avg_dist_to_kmch_km DESC) AS low_access_rank "
    "  FROM agg_segment_summary"
    "), "
    "elderly_rank AS ("
    "  SELECT ml_cluster_id, RANK() OVER (ORDER BY AVG(pop_elderly_share) DESC) AS elderly_rank "
    "  FROM agg_area_profile WHERE ml_cluster_id IS NOT NULL GROUP BY ml_cluster_id"
    "), "
    "persona AS ("
    "  SELECT p.ml_cluster_id, p.ml_profile_name, p.n_units, p.avg_stability, p.pct_unstable, "
    "    COALESCE(NULLIF(TRIM(BOTH '-' FROM CONCAT("
    "      CASE WHEN p.industrial_rank=1 THEN 'อุตสาหกรรมสูง-' ELSE '' END,"
    "      CASE WHEN p.decline_rank=1 THEN 'ประชากรหด-' WHEN p.growth_rank=1 THEN 'เติบโตเร็ว-' ELSE '' END,"
    "      CASE WHEN e.elderly_rank=1 THEN 'สูงวัย-' ELSE '' END,"
    "      CASE WHEN p.density_rank=1 THEN 'หนาแน่น-' ELSE '' END,"
    "      CASE WHEN p.low_access_rank=1 THEN 'เข้าถึงยาก-' ELSE '' END"
    "    )),''), 'ทั่วไป-ปานกลางทุกมิติ') AS persona_tag"
    "  FROM persona_rank p JOIN elderly_rank e ON e.ml_cluster_id = p.ml_cluster_id"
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
    cluster_tag = {"cluster": _field_filter_tag("cluster", "บุคลิกพื้นที่ (Cluster Persona)", FIELD_AAP_CLUSTER)}

    # -- KPI / alert strip -------------------------------------------------
    c_total_areas = _create_card(
        session_id, display="scalar",
        name="หน่วยพื้นที่ทั้งหมดที่ติดตาม (Total Monitored Areas)",
        description="จำนวนหน่วยพื้นที่ (ตำบล/แขวง) ทั้งหมดใน agg_area_profile ที่มีผลการแบ่งกลุ่ม ML",
        sql="SELECT COUNT(*) AS `หน่วยพื้นที่` FROM agg_area_profile WHERE ml_cluster_id IS NOT NULL [[AND {{cluster}}]]",
        template_tags=cluster_tag,
    )
    c_persona_dist = _create_card(
        session_id, display="bar",
        name="การกระจายตัวของบุคลิกพื้นที่ (Persona Distribution)",
        description="จำนวนหน่วยพื้นที่ต่อบุคลิกพื้นที่ -- คำนวณสดจากอันดับของแต่ละกลุ่มในมิติอุตสาหกรรม/เติบโต/ผู้สูงอายุ/ความหนาแน่น/การเข้าถึง ไม่ผูกกับรหัสกลุ่มตายตัว",
        sql=f"WITH {PERSONA_CTE} SELECT persona_tag AS `บุคลิกพื้นที่`, n_units AS `จำนวนหน่วย` FROM persona ORDER BY n_units DESC",
        viz_settings={"graph.dimensions": ["บุคลิกพื้นที่"], "graph.metrics": ["จำนวนหน่วย"]},
    )
    c_alert = _create_card(
        session_id, display="scalar",
        name="เขตเฝ้าระวังสูง: ไม่เสถียร + ความจำเป็นสูง (High-Alert Zones)",
        description=(
            "จำนวนหน่วยพื้นที่ที่ ML ไม่เสถียร (ml_unstable=1) และมีระยะเวลาเดินทางถึง รพ. มากกว่าค่ามัธยฐาน -- "
            "สัญญาณเตือนว่าควรตรวจสอบก่อนใช้ผลแบ่งกลุ่มตัดสินใจ ไม่ใช่ตัวชี้ความเสี่ยงทางคลินิก"
        ),
        sql=(
            "SELECT COUNT(*) AS `เขตเฝ้าระวัง` FROM agg_area_profile WHERE ml_unstable = 1 "
            "AND nearest_duration_s > (SELECT AVG(nearest_duration_s) FROM agg_area_profile) [[AND {{cluster}}]]"
        ),
        template_tags=cluster_tag,
    )

    # -- Pin map, persona-colored via tooltip -------------------------------
    map_sql = (
        f"WITH {PERSONA_CTE} "
        "SELECT d.centroid_lat AS `ละติจูด`, d.centroid_lon AS `ลองจิจูด`, agg_area_profile.unit_th AS `ตำบล/แขวง`, "
        "p.persona_tag AS `บุคลิกพื้นที่`, ROUND(agg_area_profile.disease_burden_rate_per_100k,0) AS `อัตราป่วย/แสนปชก.`, "
        "ROUND(100*agg_area_profile.pop_elderly_share,1) AS `สัดส่วนผู้สูงอายุ (%)`, ROUND(agg_area_profile.nearest_duration_s/60,1) AS `เวลาเดินทาง (นาที)` "
        "FROM dim_area d JOIN agg_area_profile ON agg_area_profile.area_key = d.area_key "
        "JOIN persona p ON p.ml_cluster_id = agg_area_profile.ml_cluster_id WHERE 1=1 [[AND {{cluster}}]]"
    )
    c_map = _create_card(
        session_id, display="map",
        name="แผนที่หน่วยพื้นที่ตามบุคลิกพื้นที่ (Persona Spatial Map)",
        description=(
            "ตำแหน่งจุดกึ่งกลางตำบล/แขวงทั้งหมด พร้อมบุคลิกพื้นที่และตัวชี้วัดภายนอก (อัตราป่วย/สัดส่วนผู้สูงอายุ/เวลาเดินทาง) เมื่อชี้ที่จุด -- "
            "หมายเหตุ: คลังข้อมูลนี้มีเฉพาะพิกัดจุดศูนย์กลาง ไม่มีขอบเขตรูปหลายเหลี่ยม (polygon/GeoJSON) จึงแสดงเป็นแผนที่จุดแทน choropleth เต็มรูปแบบ"
        ),
        sql=map_sql,
        template_tags=cluster_tag,
        viz_settings={"map.type": "pin", "map.latitude_column": "ละติจูด", "map.longitude_column": "ลองจิจูด"},
    )

    # -- Cluster profile comparison vs regional baseline (normalized bar) --
    compare_sql = (
        "WITH stats AS ("
        "  SELECT ml_cluster_id, "
        "    AVG(disease_burden_rate_per_100k) AS disease, AVG(pop_elderly_share)*100 AS elderly, "
        "    AVG(pop_growth_pct) AS growth, AVG(nearest_duration_s)/60 AS access_min, "
        "    AVG(workers_registered) AS workers "
        "  FROM agg_area_profile WHERE ml_cluster_id IS NOT NULL GROUP BY ml_cluster_id"
        "), bounds AS ("
        "  SELECT MIN(disease) d0, MAX(disease) d1, MIN(elderly) e0, MAX(elderly) e1, "
        "    MIN(growth) g0, MAX(growth) g1, MIN(access_min) a0, MAX(access_min) a1, "
        "    MIN(workers) w0, MAX(workers) w1 FROM stats"
        ") "
        "SELECT s.ml_cluster_id AS `กลุ่ม`, 'อัตราป่วย' AS `ตัวขับเคลื่อน`, "
        "ROUND(100*(s.disease-b.d0)/NULLIF(b.d1-b.d0,0),1) AS `คะแนนเทียบ (0-100)` FROM stats s CROSS JOIN bounds b "
        "UNION ALL SELECT s.ml_cluster_id, 'สัดส่วนผู้สูงอายุ', ROUND(100*(s.elderly-b.e0)/NULLIF(b.e1-b.e0,0),1) FROM stats s CROSS JOIN bounds b "
        "UNION ALL SELECT s.ml_cluster_id, 'อัตราเติบโตประชากร', ROUND(100*(s.growth-b.g0)/NULLIF(b.g1-b.g0,0),1) FROM stats s CROSS JOIN bounds b "
        "UNION ALL SELECT s.ml_cluster_id, 'เวลาเดินทาง', ROUND(100*(s.access_min-b.a0)/NULLIF(b.a1-b.a0,0),1) FROM stats s CROSS JOIN bounds b "
        "UNION ALL SELECT s.ml_cluster_id, 'แรงงานโรงงาน', ROUND(100*(s.workers-b.w0)/NULLIF(b.w1-b.w0,0),1) FROM stats s CROSS JOIN bounds b "
        "ORDER BY 1, 2"
    )
    c_compare = _create_card(
        session_id, display="bar",
        name="เปรียบเทียบตัวขับเคลื่อนของแต่ละกลุ่มกับเส้นฐานภูมิภาค (Driver Comparison vs Baseline)",
        description=(
            "แต่ละตัวขับเคลื่อนปรับเป็นคะแนน 0-100 แบบ min-max ข้ามทั้ง 5 กลุ่ม (0=ต่ำสุด, 100=สูงสุดในกลุ่มทั้งหมด) "
            "เพื่อเปรียบเทียบรูปร่างของแต่ละกลุ่มได้ในสเกลเดียวกัน -- Metabase ไม่รองรับ radar chart จึงใช้ grouped bar แทน"
        ),
        sql=compare_sql,
        viz_settings={"graph.dimensions": ["กลุ่ม", "ตัวขับเคลื่อน"], "graph.metrics": ["คะแนนเทียบ (0-100)"]},
    )

    # -- Temporal trend cards (real time series only, grain caveats noted) -
    c_trend_disease = _create_card(
        session_id, display="line",
        name="แนวโน้มอัตราป่วยรายปี ตามจังหวัดในเขตบริการ (Disease Burden Trend by Province)",
        description="SUM(rate_per_100k) ต่อปี ต่อจังหวัด จาก fact_disease_ranking เฉพาะจังหวัดในเขตบริการ -- ระดับจังหวัด ไม่ใช่ระดับตำบล/แขวง (ข้อจำกัดของแหล่งข้อมูล DDS stand-in)",
        sql=(
            "SELECT d.year_ce AS `ปี`, g.province_name AS `จังหวัด`, SUM(f.rate_per_100k) AS `อัตราป่วยรวม` "
            "FROM fact_disease_ranking f JOIN dim_geography g ON g.geo_key=f.geo_key JOIN dim_date d ON d.date_key=f.date_key "
            "WHERE g.admin_level='province' AND g.province_name IN ('กรุงเทพมหานคร','สมุทรปราการ','ฉะเชิงเทรา') "
            "GROUP BY 1,2 ORDER BY 2,1"
        ),
        viz_settings={"graph.dimensions": ["ปี", "จังหวัด"], "graph.metrics": ["อัตราป่วยรวม"]},
    )
    c_trend_migrant = _create_card(
        session_id, display="line",
        name="แนวโน้มแรงงานต่างด้าวรายเดือน (Migrant Worker Trend)",
        description="ผลรวมแรงงานต่างด้าวตามเดือนที่มีข้อมูล จาก agg_migrant_by_zone_month -- ระดับเขต/เดือน ประวัติข้อมูลยังสั้น",
        sql="SELECT CONCAT(year_ce,'-',LPAD(month_num,2,'0')) AS `เดือน`, SUM(total_permits) AS `แรงงานรวม` FROM agg_migrant_by_zone_month GROUP BY 1 ORDER BY 1",
        viz_settings={"graph.dimensions": ["เดือน"], "graph.metrics": ["แรงงานรวม"]},
    )

    print(f"[metabase] created: total={c_total_areas} dist={c_persona_dist} alert={c_alert} map={c_map} "
          f"compare={c_compare} trend_disease={c_trend_disease} trend_migrant={c_trend_migrant}")

    dash16 = _create_dashboard(
        session_id,
        name="16. พื้นที่และปัจจัยภายนอกเชิงลึก (Spatial & External Intelligence)",
        description=(
            "ผสานผลการแบ่งกลุ่มพื้นที่ด้วย ML เข้ากับข้อมูลภายนอก (อัตราป่วย ผู้สูงอายุ แรงงานโรงงาน เวลาเดินทาง) เพื่อวางแผนทรัพยากร รพ. "
            "และการเข้าถึงบริการ -- กรองตามบุคลิกพื้นที่ได้ บุคลิกพื้นที่คำนวณสดทุกครั้ง ไม่ผูกกับรหัสกลุ่มตายตัว"
        ),
    )
    p_cluster = "a1b2c3d4e5f6"
    _set_dashboard_parameters(session_id, dash16, [_param(p_cluster, "บุคลิกพื้นที่", "cluster")])
    cluster_mapping = lambda cid: [{"parameter_id": p_cluster, "card_id": cid, "target": ["dimension", ["template-tag", "cluster"]]}]
    _set_dashboard_cards(session_id, dash16, [
        {"id": -1, "card_id": c_total_areas, "col": 0, "row": 0, "size_x": 8, "size_y": 5, "parameter_mappings": cluster_mapping(c_total_areas), "series": []},
        {"id": -2, "card_id": c_alert, "col": 8, "row": 0, "size_x": 8, "size_y": 5, "parameter_mappings": cluster_mapping(c_alert), "series": []},
        {"id": -3, "card_id": c_persona_dist, "col": 16, "row": 0, "size_x": 8, "size_y": 5, "parameter_mappings": [], "series": []},
        {"id": -4, "card_id": c_map, "col": 0, "row": 5, "size_x": 14, "size_y": 12, "parameter_mappings": cluster_mapping(c_map), "series": []},
        {"id": -5, "card_id": c_compare, "col": 14, "row": 5, "size_x": 10, "size_y": 12, "parameter_mappings": [], "series": []},
        {"id": -6, "card_id": c_trend_disease, "col": 0, "row": 17, "size_x": 12, "size_y": 9, "parameter_mappings": [], "series": []},
        {"id": -7, "card_id": c_trend_migrant, "col": 12, "row": 17, "size_x": 12, "size_y": 9, "parameter_mappings": [], "series": []},
    ])
    print(f"[metabase] dashboard 16 (Spatial & External Intelligence) id={dash16}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
