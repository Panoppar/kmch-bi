"""Dashboard 15: Executive Cockpit -- a single screen for a KMCH executive:
4 headline KPIs and a short ranked watch-list of areas needing a decision
this week, instead of scrolling through dashboards 1-14. Filterable by
catchment tier so leadership can exclude tiers they don't manage/fund
(e.g. tier-3 / non-catchment areas) and see only what's relevant to them.

Same dynamic-role design as Dashboard 14 (add_ml_action_dashboard.py): the
watch-list never hardcodes a cluster_id, it re-selects target clusters live
via RANK() OVER (...) so it stays correct if kmch-ml reruns.

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_executive_cockpit.py
"""

import os

import requests

import _ids  # kmch-bi: Metabase ids by name, see _ids.py

MB_URL = os.environ.get("MB_URL", "http://localhost:3000")
MB_EMAIL = os.environ["MB_EMAIL"]
MB_PASSWORD = os.environ["MB_PASSWORD"]
DATABASE_ID = _ids.database_id()  # kmch-bi: looked up by name (was 2)
COLLECTION_ID = _ids.collection_id()  # kmch-bi: looked up by name (was 3)

FIELD_AAP_TIER = _ids.field_id("agg_area_profile", "catchment_tier")  # kmch-bi: by name (was 530)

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

    tier_tag = {"tier": _field_filter_tag("tier", "ระดับพื้นที่ (Catchment Tier)", FIELD_AAP_TIER)}

    c_pop = _create_card(
        session_id, display="scalar",
        name="ประชากรในเขตบริการ (Catchment Population)",
        description="ผลรวมประชากรล่าสุดของหน่วยพื้นที่ทั้งหมด กรองตามระดับพื้นที่ได้ -- ตัวเลขนี้คือขนาดของภาระงานที่ต้องวางแผนรองรับ",
        sql="SELECT SUM(pop_total_latest) AS `ประชากรรวม` FROM agg_area_profile WHERE 1=1 [[AND {{tier}}]]",
        template_tags=tier_tag,
    )

    c_unstable = _create_card(
        session_id, display="scalar",
        name="หน่วยพื้นที่ที่กลุ่ม ML ไม่เสถียร (Unstable Units)",
        description="จำนวนหน่วยพื้นที่ที่ความเสถียรของการแบ่งกลุ่ม ML ต่ำกว่าเกณฑ์ -- ยิ่งมาก ยิ่งควรระวังการตัดสินใจตามผล ML ในพื้นที่นั้น",
        sql="SELECT COUNT(*) AS `หน่วยไม่เสถียร` FROM agg_area_profile WHERE ml_unstable = 1 [[AND {{tier}}]]",
        template_tags=tier_tag,
    )

    c_workers = _create_card(
        session_id, display="scalar",
        name="แรงงานในโรงงานที่ขึ้นทะเบียน (Registered Factory Workers)",
        description="ผลรวมแรงงานในโรงงานที่ขึ้นทะเบียน -- ฐานสำหรับประเมินขนาดโครงการอาชีวอนามัย",
        sql="SELECT SUM(workers_registered) AS `แรงงานรวม` FROM agg_area_profile WHERE 1=1 [[AND {{tier}}]]",
        template_tags=tier_tag,
    )

    c_disease = _create_card(
        session_id, display="scalar",
        name="อัตราป่วยเฉลี่ยต่อแสนประชากร (Avg Disease Burden)",
        description="ค่าเฉลี่ย disease_burden_rate_per_100k ของหน่วยพื้นที่ที่มีข้อมูล (ระดับจังหวัด ใช้ร่วมกันในทุกหน่วยของจังหวัดนั้น ดูคำอธิบายตาราง agg_area_profile) กรองตามระดับพื้นที่ได้",
        sql="SELECT ROUND(AVG(disease_burden_rate_per_100k),1) AS `อัตราป่วยเฉลี่ย` FROM agg_area_profile WHERE disease_burden_rate_per_100k IS NOT NULL [[AND {{tier}}]]",
        template_tags=tier_tag,
    )

    c_watchlist = _create_card(
        session_id, display="table",
        name="รายการที่ควรตัดสินใจสัปดาห์นี้ (This Week's Watch List)",
        description=(
            "รวม 3 กลุ่มเป้าหมายเชิงปฏิบัติการจากแดชบอร์ด 14 (อาชีวอนามัย/ผู้สูงอายุ/เด็ก-สูติ) เรียงตามตัวชี้วัดของแต่ละบทบาท "
            "แสดงเฉพาะ 5 อันดับแรกต่อบทบาท พร้อมระดับความมั่นใจ (ความเสถียร ML) -- กรองตามระดับพื้นที่ได้ "
            "กลุ่มเป้าหมายเลือกแบบคำนวณสดทุกครั้ง (ไม่ผูกกับรหัสกลุ่มตายตัว) เช่นเดียวกับแดชบอร์ด 14"
        ),
        sql=(
            f"WITH {ROLES_CTE} "
            "SELECT * FROM ("
            "  SELECT province_th AS `จังหวัด`, unit_th AS `ตำบล/แขวง`, catchment_tier AS `ระดับพื้นที่`, "
            "    'อาชีวอนามัย' AS `บทบาท`, CONCAT(workers_registered,' แรงงาน') AS `ตัวชี้วัดหลัก`, "
            "    CASE WHEN ml_stability>=0.9 THEN 'มั่นใจสูง' WHEN ml_stability>=0.8 THEN 'มั่นใจปานกลาง' ELSE 'มั่นใจต่ำ' END AS `ความมั่นใจ` "
            "  FROM agg_area_profile WHERE ml_cluster_id = (SELECT ml_cluster_id FROM roles WHERE industrial_rank=1) "
            "  [[AND {{tier}}]] ORDER BY workers_registered DESC LIMIT 5"
            ") t "
            "UNION ALL SELECT * FROM ("
            "  SELECT province_th, unit_th, catchment_tier, 'ผู้สูงอายุ', "
            "    CONCAT(ROUND(100*pop_elderly_share,1),'% สูงอายุ'), "
            "    CASE WHEN ml_stability>=0.9 THEN 'มั่นใจสูง' WHEN ml_stability>=0.8 THEN 'มั่นใจปานกลาง' ELSE 'มั่นใจต่ำ' END "
            "  FROM agg_area_profile WHERE ml_cluster_id = (SELECT ml_cluster_id FROM elderly_rank WHERE elderly_rank=1) "
            "  [[AND {{tier}}]] ORDER BY pop_elderly_share DESC LIMIT 5"
            ") t "
            "UNION ALL SELECT * FROM ("
            "  SELECT province_th, unit_th, catchment_tier, 'เด็ก/สูติ', "
            "    CONCAT(ROUND(pop_growth_pct,1),'% เติบโต'), "
            "    CASE WHEN ml_stability>=0.9 THEN 'มั่นใจสูง' WHEN ml_stability>=0.8 THEN 'มั่นใจปานกลาง' ELSE 'มั่นใจต่ำ' END "
            "  FROM agg_area_profile WHERE ml_cluster_id = (SELECT ml_cluster_id FROM roles WHERE growth_rank=1) "
            "  [[AND {{tier}}]] ORDER BY pop_growth_pct DESC LIMIT 5"
            ") t"
        ),
        template_tags={"tier": _field_filter_tag("tier", "ระดับพื้นที่ (Catchment Tier)", FIELD_AAP_TIER)},
    )

    print(f"[metabase] created: pop={c_pop} unstable={c_unstable} workers={c_workers} disease={c_disease} watchlist={c_watchlist}")

    dash15 = _create_dashboard(
        session_id,
        name="15. ภาพรวมสำหรับผู้บริหาร (Executive Cockpit)",
        description=(
            "หน้าจอเดียวสำหรับผู้บริหาร: 4 ตัวเลขหลักบอกสุขภาพโดยรวมของเขตบริการ และรายการที่ควรตัดสินใจสัปดาห์นี้ "
            "(อาชีวอนามัย/ผู้สูงอายุ/เด็ก-สูติ) พร้อมระดับความมั่นใจ กรองตามระดับพื้นที่ (catchment tier) ได้เพื่อตัดพื้นที่ที่ไม่เกี่ยวข้องออก"
        ),
    )
    p_tier = "f1e2d3c4"
    _set_dashboard_parameters(session_id, dash15, [_param(p_tier, "ระดับพื้นที่", "tier")])
    _set_dashboard_cards(session_id, dash15, [
        {"id": -1, "card_id": c_pop, "col": 0, "row": 0, "size_x": 6, "size_y": 5,
         "parameter_mappings": [{"parameter_id": p_tier, "card_id": c_pop, "target": ["dimension", ["template-tag", "tier"]]}], "series": []},
        {"id": -2, "card_id": c_unstable, "col": 6, "row": 0, "size_x": 6, "size_y": 5,
         "parameter_mappings": [{"parameter_id": p_tier, "card_id": c_unstable, "target": ["dimension", ["template-tag", "tier"]]}], "series": []},
        {"id": -3, "card_id": c_workers, "col": 12, "row": 0, "size_x": 6, "size_y": 5,
         "parameter_mappings": [{"parameter_id": p_tier, "card_id": c_workers, "target": ["dimension", ["template-tag", "tier"]]}], "series": []},
        {"id": -4, "card_id": c_disease, "col": 18, "row": 0, "size_x": 6, "size_y": 5,
         "parameter_mappings": [{"parameter_id": p_tier, "card_id": c_disease, "target": ["dimension", ["template-tag", "tier"]]}], "series": []},
        {"id": -5, "card_id": c_watchlist, "col": 0, "row": 5, "size_x": 24, "size_y": 12,
         "parameter_mappings": [{"parameter_id": p_tier, "card_id": c_watchlist, "target": ["dimension", ["template-tag", "tier"]]}], "series": []},
    ])
    print(f"[metabase] dashboard 15 (Executive Cockpit) id={dash15}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
