"""Builds the 3 segmentation dashboards (Executive Overview / Segmentation &
ML / Operational-Outreach) against a running Metabase instance, via its REST
API -- not hand-built through the UI. Idempotent at the collection level
(reuses an existing collection by name) but NOT at the card/dashboard level:
re-running this creates duplicate cards/dashboards. If you need to rebuild,
archive the old collection in the Metabase UI first.

Requires: a Metabase instance already bootstrapped (admin account + a
database connection named "gold" pointing at this warehouse's gold schema --
see docs/clinical-dwh.html's Metabase Bootstrap section) and that database's
schema already synced to include agg_area_profile/agg_segment_summary/
agg_population_trend_by_tier/agg_migrant_by_zone_month (POST
/api/database/{id}/sync_schema after running the pipeline, if those are new).

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/build_dashboards.py

Full rebuild (delete everything and recreate with clean low IDs): DELETE
every card (DELETE /api/card/{id} -- permanent, not just archive) and every
dashboard, then archive and delete every non-personal collection (collections
can only be archived via the API, not hard-deleted). Confirmed live: this
alone is NOT enough for a truly clean reset -- Metabase's `permissions`
table keeps one row per (group_id, collection path) that is never cleaned up
by deleting the collection, so the next collection creation collides on
that leftover row's unique constraint and 500s with "Duplicate entry
'1-/collection/<old_id>/'". Fix: against Metabase's own app database,
`DELETE FROM permissions WHERE object LIKE '%/collection/<old_id>/%'` for
each old id, then `ALTER TABLE collection AUTO_INCREMENT = 1` (same for
report_card/report_dashboard/report_dashboardcard) before rerunning this
script.
"""

import os

import requests

MB_URL = os.environ.get("MB_URL", "http://localhost:3000")
MB_EMAIL = os.environ["MB_EMAIL"]
MB_PASSWORD = os.environ["MB_PASSWORD"]
DATABASE_NAME = os.environ.get("MB_DATABASE_NAME", "gold")

COLLECTION_NAME = "แดชบอร์ดกลุ่มลูกค้าโรงพยาบาล (Segmentation)"
COLLECTION_DESCRIPTION = (
    "แดชบอร์ดสำหรับผู้บริหารและเจ้าหน้าที่โรงพยาบาล ใช้ประกอบการตัดสินใจจากข้อมูลประชากร "
    "การเข้าถึงบริการ และผลการแบ่งกลุ่มลูกค้าด้วย ML"
)


def _session():
    r = requests.post(f"{MB_URL}/api/session", json={"username": MB_EMAIL, "password": MB_PASSWORD})
    r.raise_for_status()
    return r.json()["id"]


def _headers(session_id):
    return {"X-Metabase-Session": session_id, "Content-Type": "application/json"}


def _get_database_id(session_id):
    r = requests.get(f"{MB_URL}/api/database", headers=_headers(session_id))
    r.raise_for_status()
    data = r.json()
    dbs = data.get("data", data if isinstance(data, list) else [])
    for db in dbs:
        if db["name"] == DATABASE_NAME:
            return db["id"]
    raise RuntimeError(f"No Metabase database connection named {DATABASE_NAME!r} found -- create it first (see docs/clinical-dwh.html)")


def _get_or_create_collection(session_id):
    r = requests.get(f"{MB_URL}/api/collection", headers=_headers(session_id))
    r.raise_for_status()
    for c in r.json():
        if c["name"] == COLLECTION_NAME:
            return c["id"]
    r = requests.post(
        f"{MB_URL}/api/collection", headers=_headers(session_id),
        json={"name": COLLECTION_NAME, "description": COLLECTION_DESCRIPTION, "color": "#2E75B6"},
    )
    r.raise_for_status()
    return r.json()["id"]


def _create_card(session_id, database_id, collection_id, *, name, description, sql, display, viz_settings=None):
    payload = {
        "name": name,
        "description": description,
        "collection_id": collection_id,
        "display": display,
        "visualization_settings": viz_settings or {},
        "dataset_query": {
            "type": "native",
            "native": {"query": sql, "template-tags": {}},
            "database": database_id,
        },
    }
    r = requests.post(f"{MB_URL}/api/card", headers=_headers(session_id), json=payload)
    r.raise_for_status()
    return r.json()["id"]


def _create_dashboard(session_id, collection_id, *, name, description):
    r = requests.post(
        f"{MB_URL}/api/dashboard", headers=_headers(session_id),
        json={"name": name, "description": description, "collection_id": collection_id},
    )
    r.raise_for_status()
    return r.json()["id"]


def _add_cards_to_dashboard(session_id, dashboard_id, placements):
    """placements: list of (card_id, x, y, w, h) in Metabase's 24-col grid units."""
    dashcards = [
        {"id": -(i + 1), "card_id": card_id, "col": x, "row": y, "size_x": w, "size_y": h,
         "parameter_mappings": [], "series": []}
        for i, (card_id, x, y, w, h) in enumerate(placements)
    ]
    r = requests.put(
        f"{MB_URL}/api/dashboard/{dashboard_id}/cards", headers=_headers(session_id),
        json={"cards": dashcards},
    )
    r.raise_for_status()


def main():
    session_id = _session()
    database_id = _get_database_id(session_id)
    collection_id = _get_or_create_collection(session_id)
    print(f"[metabase] database_id={database_id} collection_id={collection_id}")

    # -------------------------------------------------------------------
    # Dashboard 1: Executive Overview
    # -------------------------------------------------------------------
    c1 = _create_card(
        session_id, database_id, collection_id, display="scalar",
        name="ประชากรรวมในพื้นที่ให้บริการ",
        description="ผลรวมประชากรล่าสุดของทุกหน่วยพื้นที่ (จาก agg_area_profile.pop_total_latest) -- ปีอาจต่างกันในแต่ละหน่วยตามข้อมูลที่มี",
        sql="SELECT SUM(pop_total_latest) AS `ประชากรรวม` FROM agg_area_profile",
    )
    c2 = _create_card(
        session_id, database_id, collection_id, display="scalar",
        name="จำนวนหน่วยพื้นที่ในเขตให้บริการ",
        description="นับหน่วยพื้นที่ (dim_area) ที่ is_catchment=1 เท่านั้น (core/primary/extended)",
        sql="SELECT COUNT(*) AS `จำนวนหน่วย` FROM agg_area_profile WHERE is_catchment = 1",
    )
    c3 = _create_card(
        session_id, database_id, collection_id, display="table",
        name="เปรียบเทียบกลุ่มลูกค้า (ML Segment)",
        description=(
            "หนึ่งแถวต่อหนึ่งกลุ่มจากโมเดล ML (agg_segment_summary) -- avg_stability/pct_unstable บอกความ"
            "น่าเชื่อถือของกลุ่มนั้น ควรดูควบคู่กับตัวเลขอื่นเสมอ ไม่ใช่เชื่อชื่อกลุ่มอย่างเดียว"
        ),
        sql=(
            "SELECT ml_cluster_id AS `กลุ่ม`, ml_profile_name AS `ลักษณะกลุ่ม`, n_units AS `จำนวนหน่วย`, "
            "pop_total_sum AS `ประชากรรวม`, pop_growth_pct_avg AS `อัตราเติบโตเฉลี่ย (%)`, "
            "avg_dist_to_kmch_km AS `ระยะทางเฉลี่ยถึง KMCH (กม.)`, avg_nearest_duration_s AS `เวลาเดินทางเฉลี่ย (วินาที)`, "
            "pct_units_industrial AS `สัดส่วนหน่วยที่มีนิคมอุตสาหกรรม (%)`, "
            "avg_stability AS `ความเสถียรเฉลี่ยของกลุ่ม`, pct_unstable AS `สัดส่วนหน่วยที่กลุ่มไม่เสถียร (%)` "
            "FROM agg_segment_summary ORDER BY pop_total_sum DESC"
        ),
    )
    c4 = _create_card(
        session_id, database_id, collection_id, display="line",
        name="แนวโน้มประชากรตามระดับพื้นที่ (Catchment Tier)",
        description="ผลรวมประชากรรายปี แยกตาม catchment_tier (agg_population_trend_by_tier) -- core/primary/extended คือเขตให้บริการหลัก",
        sql=(
            "SELECT year_ce AS `ปี`, catchment_tier AS `ระดับพื้นที่`, pop_total AS `ประชากรรวม` "
            "FROM agg_population_trend_by_tier ORDER BY catchment_tier, year_ce"
        ),
        viz_settings={"graph.dimensions": ["ปี"], "graph.series_order_dimension": "ระดับพื้นที่", "graph.metrics": ["ประชากรรวม"]},
    )
    d1 = _create_dashboard(
        session_id, collection_id,
        name="1. ภาพรวมผู้บริหาร (Executive Overview)",
        description=(
            "ภาพรวมระดับผู้บริหาร: ประชากรในพื้นที่ให้บริการ แนวโน้มประชากรตามระดับพื้นที่ และการเปรียบเทียบ "
            "กลุ่มลูกค้าที่แบ่งด้วย ML -- สำหรับใช้ตัดสินใจเชิงกลยุทธ์ เช่น ควรขยายบริการไปพื้นที่ใด"
        ),
    )
    _add_cards_to_dashboard(session_id, d1, [
        (c1, 0, 0, 8, 4), (c2, 8, 0, 8, 4),
        (c3, 0, 4, 24, 8),
        (c4, 0, 12, 24, 8),
    ])
    print(f"[metabase] dashboard 1 (Executive Overview) id={d1}")

    # -------------------------------------------------------------------
    # Dashboard 2: Segmentation & ML
    # -------------------------------------------------------------------
    c5 = _create_card(
        session_id, database_id, collection_id, display="table",
        name="รายละเอียดการแบ่งกลุ่มรายหน่วยพื้นที่",
        description=(
            "หนึ่งแถวต่อหนึ่งหน่วยพื้นที่ (agg_area_profile) -- เทียบป้ายกำกับตามกฎ (CL-G1/CL-D1) กับกลุ่มจาก ML "
            "(ml_cluster_id) เคียงข้างกัน พร้อมค่าความเสถียร (ml_stability) ของการจัดกลุ่มนั้น"
        ),
        sql=(
            "SELECT province_th AS `จังหวัด`, amphoe_th AS `อำเภอ`, unit_th AS `ตำบล/แขวง`, "
            "catchment_tier AS `ระดับพื้นที่`, cl_g1 AS `ป้ายกำกับภูมิศาสตร์ (CL-G1)`, "
            "cl_d1 AS `ป้ายกำกับประชากร (CL-D1)`, ml_cluster_id AS `กลุ่ม ML`, "
            "ml_profile_name AS `ลักษณะกลุ่ม ML`, ml_stability AS `ความเสถียร`, "
            "CASE WHEN ml_unstable = 1 THEN 'ไม่เสถียร' ELSE 'ปกติ' END AS `สถานะความเสถียร` "
            "FROM agg_area_profile ORDER BY province_th, amphoe_th, unit_th"
        ),
    )
    c6 = _create_card(
        session_id, database_id, collection_id, display="table",
        name="เทียบป้ายกำกับตามกฎ (CL-G1) กับกลุ่ม ML",
        description=(
            "นับจำนวนหน่วยพื้นที่ในแต่ละคู่ (ป้ายกำกับภูมิศาสตร์ตามกฎ x กลุ่มจาก ML) -- ใช้ดูว่ากลุ่มที่โมเดลหาได้เอง "
            "สอดคล้องหรือขัดแย้งกับกฎที่ตั้งไว้ล่วงหน้าตรงไหนบ้าง"
        ),
        sql=(
            "SELECT cl_g1 AS `ป้ายกำกับภูมิศาสตร์ (CL-G1)`, ml_cluster_id AS `กลุ่ม ML`, COUNT(*) AS `จำนวนหน่วย` "
            "FROM agg_area_profile WHERE cl_g1 IS NOT NULL AND ml_cluster_id IS NOT NULL "
            "GROUP BY cl_g1, ml_cluster_id ORDER BY cl_g1, ml_cluster_id"
        ),
    )
    c7 = _create_card(
        session_id, database_id, collection_id, display="table",
        name="หน่วยพื้นที่ที่กลุ่ม ML ไม่เสถียร",
        description=(
            "หน่วยพื้นที่ที่ ml_unstable=1 -- การจัดกลุ่มของหน่วยเหล่านี้ไม่น่าเชื่อถือเท่าหน่วยอื่น "
            "ควรระมัดระวังเป็นพิเศษก่อนใช้กลุ่ม ML ของหน่วยเหล่านี้ประกอบการตัดสินใจ"
        ),
        sql=(
            "SELECT province_th AS `จังหวัด`, unit_th AS `ตำบล/แขวง`, ml_cluster_id AS `กลุ่ม ML`, "
            "ml_profile_name AS `ลักษณะกลุ่ม ML`, ml_stability AS `ความเสถียร` "
            "FROM agg_area_profile WHERE ml_unstable = 1 ORDER BY ml_stability ASC"
        ),
    )
    d2 = _create_dashboard(
        session_id, collection_id,
        name="2. กลุ่มลูกค้าและผล ML (Segmentation & ML)",
        description=(
            "รายละเอียดการแบ่งกลุ่มลูกค้าเชิงพื้นที่ เปรียบเทียบป้ายกำกับตามกฎที่ตั้งไว้ล่วงหน้ากับกลุ่มที่ได้จากโมเดล "
            "ML แบบไม่มีผู้สอน (unsupervised) เคียงข้างกัน พร้อมระบุหน่วยพื้นที่ที่ผลลัพธ์ ML ยังไม่น่าเชื่อถือ"
        ),
    )
    _add_cards_to_dashboard(session_id, d2, [
        (c6, 0, 0, 24, 8),
        (c7, 0, 8, 24, 6),
        (c5, 0, 14, 24, 10),
    ])
    print(f"[metabase] dashboard 2 (Segmentation & ML) id={d2}")

    # -------------------------------------------------------------------
    # Dashboard 3: Operational / Outreach
    # -------------------------------------------------------------------
    # need_score weighting (card c8 below) -- a deliberately simple,
    # unvalidated heuristic, not a scored model:
    #   nearest_duration_s/60        1x  (minutes, used as-is)
    #   GREATEST(pop_growth_pct,0)*2 2x  (only positive growth counts)
    #   disease_burden_rate_per_100k /100 (scaled down from its raw
    #                                  ~3900-5950 range so it's comparable
    #                                  in magnitude to the minutes/growth
    #                                  terms, not dominant over them --
    #                                  confirmed live across the 3
    #                                  catchment provinces)
    #   ml_unstable                  +20 flat bonus
    # Adjust the divisors/multipliers directly in the SQL below if the
    # relative weighting should change; there's no config knob for this.
    c8 = _create_card(
        session_id, database_id, collection_id, display="table",
        name="รายการพื้นที่ที่ควรพิจารณาก่อน (Worklist)",
        description=(
            "จัดอันดับหน่วยพื้นที่ในเขตให้บริการด้วยคะแนนความจำเป็น (need_score) แบบคำนวณง่ายๆ ไม่ใช่โมเดลที่ผ่านการ"
            "ตรวจสอบทางสถิติ: ยิ่งไกล + ประชากรโตเร็ว + ภาระโรคในจังหวัดสูง + กลุ่ม ML ไม่เสถียร ยิ่งคะแนนสูง "
            "(หมายเหตุ: ภาระโรคเป็นค่าระดับจังหวัด ไม่ใช่ระดับตำบล/แขวง ทุกหน่วยในจังหวัดเดียวกันจะได้ค่าเท่ากัน) "
            "ใช้เป็นจุดเริ่มต้นสำหรับทีมปฏิบัติการ ไม่ใช่คำตอบสุดท้าย"
        ),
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
            "FROM agg_area_profile WHERE is_catchment = 1 "
            "ORDER BY `คะแนนความจำเป็น (need_score)` DESC LIMIT 50"
        ),
    )
    c9 = _create_card(
        session_id, database_id, collection_id, display="table",
        name="สรุปใบอนุญาตแรงงานต่างด้าวรายเขต/เดือน",
        description="สรุปจำนวนใบอนุญาตแรงงานต่างด้าวตามเขต (BMA zone) และเดือน พร้อมหมวดที่มีจำนวนสูงสุดของเขตนั้น -- บริบทประกอบการทำความเข้าใจประชากรกลุ่มแรงงานในพื้นที่",
        sql=(
            "SELECT zone_name_th AS `เขต`, year_ce AS `ปี`, month_num AS `เดือน`, "
            "total_permits AS `จำนวนใบอนุญาตรวม`, top_permit_category AS `หมวดสูงสุด`, "
            "top_category_total AS `จำนวนหมวดสูงสุด` "
            "FROM agg_migrant_by_zone_month ORDER BY zone_name_th, year_ce, month_num"
        ),
    )
    c10 = _create_card(
        session_id, database_id, collection_id, display="line",
        name="แนวโน้มใบอนุญาตแรงงานต่างด้าวรายเดือน (รวมทุกเขต)",
        description="ผลรวมใบอนุญาตแรงงานต่างด้าวทุกเขตต่อเดือน -- ข้อมูลยังมีช่วงเวลาสั้น (ไม่กี่เดือน ณ ตอนสร้าง) จะมีความหมายมากขึ้นเมื่อมีข้อมูลสะสมมากกว่านี้",
        sql=(
            "SELECT CONCAT(year_ce, '-', LPAD(month_num,2,'0')) AS `เดือน`, SUM(total_permits) AS `จำนวนใบอนุญาตรวม` "
            "FROM agg_migrant_by_zone_month GROUP BY year_ce, month_num ORDER BY year_ce, month_num"
        ),
    )
    d3 = _create_dashboard(
        session_id, collection_id,
        name="3. ปฏิบัติการและพื้นที่ (Operational / Outreach)",
        description=(
            "สำหรับทีมปฏิบัติการ/ลงพื้นที่: รายการหน่วยพื้นที่ที่ควรพิจารณาก่อน พร้อมบริบทแรงงานต่างด้าวในแต่ละเขต "
            "เพื่อใช้วางแผนกิจกรรมลงพื้นที่ เช่น หน่วยคัดกรองเคลื่อนที่"
        ),
    )
    _add_cards_to_dashboard(session_id, d3, [
        (c8, 0, 0, 24, 10),
        (c10, 0, 10, 24, 6),
        (c9, 0, 16, 24, 8),
    ])
    print(f"[metabase] dashboard 3 (Operational / Outreach) id={d3}")

    print("[metabase] done")


if __name__ == "__main__":
    main()
