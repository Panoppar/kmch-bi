"""Dashboard 20: Market Outreach & Competitor Proximity.

IMPORTANT CORRECTION to earlier guidance in this project: dim_facility
has only 1 row (KMCH itself), and that was accurately described earlier
as "no competitor data". But dim_catchment_place (1,333 rows) turns out
to hold real business-development intelligence: housing estates,
corporate offices, religious/CSR targets, industrial sites tagged with a
market_tier (High/Medium/Strategic Partner) -- AND 4 real nearby/
competitor hospitals (category='Hospital/Clinic': Lat Krabang Bangkok
Hospital, Chularat 8, Sirindhorn, Chularat 9 Airport), each with a real
avg_distance_km/avg_travel_time_min from KMCH. This was missed in the
earlier "no competitor facility data exists" statement; this dashboard
corrects that.

Grain note: dim_catchment_place links to dim_geography at SUBDISTRICT
level (geo_key), not directly to agg_area_profile.area_key. Verified a
96.3% match rate (1284/1333) joining on (subdistrict_name, province_name)
-- the unmatched ~3.7% are not silently dropped from any KPI card (those
use the full 1333), only from the cards that need a persona/cluster join.

No fabricated "market share" or revenue estimate -- every number here is
a direct count, distance, or persona join over the real target/competitor
data. Competitor proximity uses real haversine distance (dim_area
centroid to nearest of the 4 known competitor hospitals), not straight-
line guesswork.

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_market_outreach_competitor.py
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
    "  SELECT ml_cluster_id, "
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
    "  SELECT p.ml_cluster_id, "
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

CATEGORY_GROUP_CASE = (
    "CASE "
    "  WHEN category = 'Hospital/Clinic' THEN 'คู่แข่ง/รพ.ใกล้เคียง' "
    "  WHEN category IN ('Industrial / Logistics (B2B)','Industrial / Refinery (B2B)','Industrial / SME (B2B)',"
    "    'Company/Factory','Corporate Office (B2B)','Corporate Partner (B2B)','Company/Office') THEN 'อุตสาหกรรม/องค์กร B2B' "
    "  WHEN category IN ('Housing Estate (B2C)','Housing Estate (Industrial Zone)','Housing Estate','Condominium (B2C)') THEN 'ที่อยู่อาศัย B2C' "
    "  WHEN category = 'Education' THEN 'การศึกษา' "
    "  WHEN category IN ('Market / Community','Market / Retail','Market/Community','Retail/Mall') THEN 'ตลาด/ค้าปลีก' "
    "  WHEN category IN ('Religious / CSR Target','Religious Place','Temple/Community') THEN 'ศาสนา/เป้าหมาย CSR' "
    "  WHEN category IN ('Hotel / Service Apartment','Hotel') THEN 'โรงแรม/เซอร์วิสอพาร์ตเมนต์' "
    "  WHEN category = 'Government/Public' THEN 'ภาครัฐ' "
    "  WHEN category = 'Community (Industrial Health Risk)' THEN 'ชุมชนเสี่ยงสุขภาพอุตสาหกรรม' "
    "  ELSE 'อื่นๆ' "
    "END"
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
    cluster_tag = {"cluster": _field_filter_tag("cluster", "บุคลิกพื้นที่ (Cluster)", FIELD_AAP_CLUSTER)}

    c_total = _create_card(
        session_id, display="scalar",
        name="เป้าหมาย/สถานที่ในเขตบริการทั้งหมด (Total Catchment Places)",
        description="จำนวนแถวทั้งหมดใน dim_catchment_place -- ที่อยู่อาศัย องค์กร ศาสนสถาน ตลาด โรงพยาบาลใกล้เคียง ฯลฯ",
        sql="SELECT COUNT(*) AS `สถานที่ทั้งหมด` FROM dim_catchment_place",
    )
    c_competitors = _create_card(
        session_id, display="scalar",
        name="โรงพยาบาล/คลินิกใกล้เคียงที่ทราบ (Known Nearby Hospitals)",
        description=(
            "แก้ไขข้อมูลที่เคยแจ้งไว้ก่อนหน้านี้ว่า 'ไม่มีข้อมูลคู่แข่งเลย' -- ข้อความนั้นถูกต้องสำหรับ dim_facility (มี KMCH แถวเดียว) "
            "แต่ dim_catchment_place มีโรงพยาบาล/คลินิกใกล้เคียงจริง 4 แห่งพร้อมระยะทาง/เวลาเดินทางจาก KMCH"
        ),
        sql="SELECT COUNT(*) AS `โรงพยาบาลใกล้เคียง` FROM dim_catchment_place WHERE category = 'Hospital/Clinic'",
    )
    c_high_tier = _create_card(
        session_id, display="scalar",
        name="เป้าหมายระดับ High Tier (High-Tier Outreach Targets)",
        description="จำนวนสถานที่ที่ market_tier = 'High' -- เป้าหมายลำดับแรกสำหรับทีมการตลาด/CSR/พันธมิตรองค์กร",
        sql="SELECT COUNT(*) AS `เป้าหมาย High Tier` FROM dim_catchment_place WHERE market_tier = 'High'",
    )

    c_category_bar = _create_card(
        session_id, display="bar",
        name="สถานที่ตามกลุ่มประเภท (Places by Category Group)",
        description="จัดกลุ่ม 23 หมวดดิบของ dim_catchment_place.category เป็น 9 กลุ่มหลักเพื่อให้อ่านง่าย",
        sql=f"SELECT {CATEGORY_GROUP_CASE} AS `กลุ่มประเภท`, COUNT(*) AS `จำนวน` FROM dim_catchment_place GROUP BY 1 ORDER BY 2 DESC",
        viz_settings={"graph.dimensions": ["กลุ่มประเภท"], "graph.metrics": ["จำนวน"]},
    )
    c_tier_bar = _create_card(
        session_id, display="bar",
        name="สถานที่ตามระดับความสำคัญทางการตลาด (Places by Market Tier)",
        description="market_tier ของ dim_catchment_place -- High/Medium to High/Medium/Strategic Partner",
        sql="SELECT market_tier AS `ระดับ`, COUNT(*) AS `จำนวน` FROM dim_catchment_place GROUP BY 1 ORDER BY 2 DESC",
        viz_settings={"graph.dimensions": ["ระดับ"], "graph.metrics": ["จำนวน"]},
    )

    c_competitor_table = _create_card(
        session_id, display="table",
        name="รายชื่อโรงพยาบาล/คลินิกใกล้เคียง พร้อมบุคลิกพื้นที่ (Nearby Hospitals with Persona)",
        description="โรงพยาบาลใกล้เคียง 4 แห่งที่ทราบ พร้อมระยะทาง/เวลาเดินทางจาก KMCH และบุคลิกพื้นที่ที่ตั้งอยู่ -- ทั้ง 4 แห่งอยู่ในตำบลเดียวกัน (ลาดกระบัง) แสดงว่าแรงกดดันด้านคู่แข่งกระจุกตัว ไม่กระจาย",
        sql=(
            f"WITH {PERSONA_CTE} "
            "SELECT p.place_name_th AS `ชื่อ`, p.avg_distance_km AS `ระยะทางจาก KMCH (กม.)`, "
            "p.avg_travel_time_min AS `เวลาเดินทาง (นาที)`, agg_area_profile.province_th AS `จังหวัด`, "
            "agg_area_profile.unit_th AS `ตำบล/แขวง`, per.persona_tag AS `บุคลิกพื้นที่` "
            "FROM dim_catchment_place p "
            "JOIN dim_geography g ON g.geo_key = p.geo_key "
            "JOIN agg_area_profile ON agg_area_profile.unit_th = g.subdistrict_name AND agg_area_profile.province_th = g.province_name "
            "JOIN persona per ON per.ml_cluster_id = agg_area_profile.ml_cluster_id "
            "WHERE p.category = 'Hospital/Clinic' ORDER BY p.avg_distance_km"
        ),
    )

    c_proximity_by_persona = _create_card(
        session_id, display="bar",
        name="ระยะทางเฉลี่ยถึงคู่แข่งที่ใกล้ที่สุด ตามบุคลิกพื้นที่ (Avg Distance to Nearest Competitor by Persona)",
        description=(
            "ระยะทางฮาร์เวอร์ไซน์จริง (เส้นตรง ไม่ใช่เวลาเดินทางถนน) จากจุดกึ่งกลางแต่ละหน่วยพื้นที่ถึงโรงพยาบาลใกล้เคียงที่ใกล้ที่สุดใน 4 แห่งที่ทราบ "
            "เฉลี่ยตามบุคลิกพื้นที่ -- ยิ่งค่าน้อย ยิ่งมีแรงกดดันด้านคู่แข่งในพื้นที่นั้นสูง"
        ),
        sql=(
            f"WITH {PERSONA_CTE}, competitors AS ("
            "  SELECT lat, lon FROM dim_catchment_place WHERE category = 'Hospital/Clinic'"
            "), dist AS ("
            "  SELECT d.area_key, MIN(6371 * 2 * ASIN(SQRT("
            "    POWER(SIN(RADIANS(c.lat - d.centroid_lat)/2),2) + "
            "    COS(RADIANS(d.centroid_lat)) * COS(RADIANS(c.lat)) * POWER(SIN(RADIANS(c.lon - d.centroid_lon)/2),2)"
            "  ))) AS km_to_nearest_competitor "
            "  FROM dim_area d CROSS JOIN competitors c GROUP BY d.area_key"
            ") "
            "SELECT per.persona_tag AS `บุคลิกพื้นที่`, ROUND(AVG(dist.km_to_nearest_competitor),2) AS `ระยะทางเฉลี่ย (กม.)` "
            "FROM agg_area_profile JOIN dist ON dist.area_key = agg_area_profile.area_key "
            "JOIN persona per ON per.ml_cluster_id = agg_area_profile.ml_cluster_id "
            "WHERE agg_area_profile.ml_cluster_id IS NOT NULL GROUP BY 1 ORDER BY 2"
        ),
        viz_settings={"graph.dimensions": ["บุคลิกพื้นที่"], "graph.metrics": ["ระยะทางเฉลี่ย (กม.)"]},
    )

    c_outreach_by_persona = _create_card(
        session_id, display="bar",
        name="เป้าหมายการตลาดระดับสูง ตามบุคลิกพื้นที่ (High-Tier Outreach Targets by Persona)",
        description=(
            "จำนวนเป้าหมาย market_tier สูง (High/Medium to High) ไม่รวมโรงพยาบาลคู่แข่ง จับคู่กับบุคลิกพื้นที่ -- "
            "ใช้วางแผนทีมการตลาด/พันธมิตรองค์กรว่าควรเริ่มที่บุคลิกพื้นที่ใดก่อน (join ได้ 1,284 จาก 1,333 แห่ง หรือ 96.3%)"
        ),
        sql=(
            f"WITH {PERSONA_CTE} "
            "SELECT per.persona_tag AS `บุคลิกพื้นที่`, SUM(CASE WHEN p.market_tier='High' THEN 1 ELSE 0 END) AS `เป้าหมาย High`, "
            "SUM(CASE WHEN p.market_tier='Medium to High' THEN 1 ELSE 0 END) AS `เป้าหมาย Medium-High` "
            "FROM dim_catchment_place p "
            "JOIN dim_geography g ON g.geo_key = p.geo_key "
            "JOIN agg_area_profile ON agg_area_profile.unit_th = g.subdistrict_name AND agg_area_profile.province_th = g.province_name "
            "JOIN persona per ON per.ml_cluster_id = agg_area_profile.ml_cluster_id "
            "WHERE p.category <> 'Hospital/Clinic' AND p.market_tier IN ('High','Medium to High') "
            "GROUP BY 1 ORDER BY 2 DESC"
        ),
        viz_settings={"graph.dimensions": ["บุคลิกพื้นที่"], "graph.metrics": ["เป้าหมาย High", "เป้าหมาย Medium-High"]},
    )

    c_map = _create_card(
        session_id, display="map",
        name="แผนที่เป้าหมายการตลาดและคู่แข่ง (Outreach Targets & Competitor Map)",
        description="จุดทั้งหมด 1,333 แห่ง จัดกลุ่มประเภทและระดับ market tier เมื่อชี้ที่จุด -- โรงพยาบาลคู่แข่งแยกเป็นกลุ่ม 'คู่แข่ง/รพ.ใกล้เคียง'",
        sql=f"SELECT lat AS `ละติจูด`, lon AS `ลองจิจูด`, place_name_th AS `ชื่อ`, {CATEGORY_GROUP_CASE} AS `กลุ่มประเภท`, market_tier AS `ระดับ` FROM dim_catchment_place",
        viz_settings={"map.type": "pin", "map.latitude_column": "ละติจูด", "map.longitude_column": "ลองจิจูด"},
    )

    print(f"[metabase] created: total={c_total} competitors={c_competitors} high_tier={c_high_tier} "
          f"category_bar={c_category_bar} tier_bar={c_tier_bar} competitor_table={c_competitor_table} "
          f"proximity={c_proximity_by_persona} outreach={c_outreach_by_persona} map={c_map}")

    dash20 = _create_dashboard(
        session_id,
        name="20. การตลาดเชิงพื้นที่และความใกล้คู่แข่ง (Market Outreach & Competitor Proximity)",
        description=(
            "แก้ไขข้อมูลก่อนหน้านี้ที่ระบุว่าคลังข้อมูลนี้ไม่มีข้อมูลคู่แข่งเลย -- dim_catchment_place มีโรงพยาบาลใกล้เคียงจริง 4 แห่ง "
            "พร้อมเป้าหมายการตลาด B2B/B2C/CSR อีก 1,329 แห่ง เชื่อมกับบุคลิกพื้นที่ ML ได้ 96.3% ใช้วางแผนทีมการตลาดและประเมินแรงกดดันคู่แข่งเชิงพื้นที่"
        ),
    )
    p_cluster = "f6a1b2c3d4e5"
    _set_dashboard_parameters(session_id, dash20, [_param(p_cluster, "บุคลิกพื้นที่", "cluster")])
    _set_dashboard_cards(session_id, dash20, [
        {"id": -1, "card_id": c_total, "col": 0, "row": 0, "size_x": 8, "size_y": 5, "parameter_mappings": [], "series": []},
        {"id": -2, "card_id": c_competitors, "col": 8, "row": 0, "size_x": 8, "size_y": 5, "parameter_mappings": [], "series": []},
        {"id": -3, "card_id": c_high_tier, "col": 16, "row": 0, "size_x": 8, "size_y": 5, "parameter_mappings": [], "series": []},
        {"id": -4, "card_id": c_category_bar, "col": 0, "row": 5, "size_x": 12, "size_y": 10, "parameter_mappings": [], "series": []},
        {"id": -5, "card_id": c_tier_bar, "col": 12, "row": 5, "size_x": 12, "size_y": 10, "parameter_mappings": [], "series": []},
        {"id": -6, "card_id": c_map, "col": 0, "row": 15, "size_x": 24, "size_y": 12, "parameter_mappings": [], "series": []},
        {"id": -7, "card_id": c_competitor_table, "col": 0, "row": 27, "size_x": 24, "size_y": 7, "parameter_mappings": [], "series": []},
        {"id": -8, "card_id": c_proximity_by_persona, "col": 0, "row": 34, "size_x": 12, "size_y": 9, "parameter_mappings": [], "series": []},
        {"id": -9, "card_id": c_outreach_by_persona, "col": 12, "row": 34, "size_x": 12, "size_y": 9, "parameter_mappings": [], "series": []},
    ])
    print(f"[metabase] dashboard 20 (Market Outreach & Competitor Proximity) id={dash20}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
