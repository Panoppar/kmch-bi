"""Dashboard 18: Seasonal Trend & Demand Forecast.

Delivers the one piece of the original "seasonal demand forecasting" ask
that this warehouse can actually back with real data: a CAGR-based
1-year-ahead population projection, defensible because agg_area_profile
has a clean, consistent 8-year span (2017-2025) for all 312 areas.

Deliberately does NOT build a disease-burden forecast: while verifying
the data, fact_disease_ranking shows Bangkok's province-level rate
dropping from 15,034/100k (2025) to 3,936/100k (2026) -- almost certainly
a partial-year artifact (2026 isn't over yet), not a real decline. A
linear/slope-based projection on top of that would manufacture a
confident-looking number from a data-quality problem, so this dashboard
surfaces the raw trend (already on Dashboard 16) and stops there instead
of pretending a defensible forecast exists where it doesn't.

Migrant worker trend gets a month-over-month %-change card, explicitly
labeled as NOT a seasonality finding: 4 months of history cannot
establish a seasonal pattern.

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_demand_forecast.py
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

CAGR_EXPR = (
    "POWER(pop_total_latest/pop_total_earliest, 1/(pop_year_latest-pop_year_earliest))-1"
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

    c_cagr_by_persona = _create_card(
        session_id, display="bar",
        name="อัตราเติบโตประชากรเฉลี่ยต่อปี (CAGR) ตามบุคลิกพื้นที่",
        description=(
            "อัตราเติบโตทบต้นต่อปี (CAGR) คำนวณจากประชากรปี 2017 เทียบปี 2025 (ช่วงเวลาเดียวกันครบทั้ง 312 หน่วยพื้นที่) "
            "เฉลี่ยตามบุคลิกพื้นที่ -- ใช้เป็นฐานประมาณการความต้องการบริการ 1 ปีข้างหน้า"
        ),
        sql=(
            f"WITH {PERSONA_CTE} "
            "SELECT per.persona_tag AS `บุคลิกพื้นที่`, ROUND(100*AVG(" + CAGR_EXPR + "),2) AS `CAGR เฉลี่ย (%)` "
            "FROM agg_area_profile a JOIN persona per ON per.ml_cluster_id = a.ml_cluster_id "
            "WHERE a.pop_total_earliest > 0 GROUP BY 1 ORDER BY 2 DESC"
        ),
        viz_settings={"graph.dimensions": ["บุคลิกพื้นที่"], "graph.metrics": ["CAGR เฉลี่ย (%)"]},
    )

    c_projection_top = _create_card(
        session_id, display="table",
        name="10 อันดับหน่วยพื้นที่ที่คาดว่าประชากรเพิ่มมากที่สุดปีหน้า (Top Projected Population Growth, +1yr)",
        description=(
            "ประมาณการแบบ CAGR ง่าย ๆ (ไม่ใช่โมเดลพยากรณ์ขั้นสูง): ประชากรปีหน้า = ประชากรปัจจุบัน x (1+CAGR 2017-2025) "
            "ใช้วางแผนกำลังคน/เตียง/วัคซีนล่วงหน้าในพื้นที่ที่มีแนวโน้มประชากรเพิ่มเร็วที่สุด -- กรองตามบุคลิกพื้นที่ได้"
        ),
        sql=(
            "SELECT province_th AS `จังหวัด`, unit_th AS `ตำบล/แขวง`, pop_total_latest AS `ประชากรปัจจุบัน (2025)`, "
            "ROUND(100*(" + CAGR_EXPR + "),2) AS `CAGR (%)`, "
            "ROUND(pop_total_latest * (1+(" + CAGR_EXPR + "))) AS `ประมาณการประชากรปีหน้า`, "
            "ROUND(pop_total_latest * (" + CAGR_EXPR + ")) AS `ส่วนเพิ่มโดยประมาณ` "
            "FROM agg_area_profile WHERE pop_total_earliest > 0 [[AND {{cluster}}]] "
            "ORDER BY `ส่วนเพิ่มโดยประมาณ` DESC LIMIT 10"
        ),
        template_tags=cluster_tag,
    )

    c_migrant_mom = _create_card(
        session_id, display="table",
        name="แรงงานต่างด้าวรายเดือน: การเปลี่ยนแปลงเทียบเดือนก่อน (Month-over-Month Change)",
        description=(
            "หมายเหตุสำคัญ: นี่ไม่ใช่ผลวิเคราะห์ฤดูกาล -- มีข้อมูลเพียง 4 เดือน ไม่เพียงพอต่อการสรุปรูปแบบตามฤดูกาลทางสถิติ "
            "แสดงเพื่อติดตามการเปลี่ยนแปลงเดือนต่อเดือนเท่านั้น จะมีความหมายเชิงฤดูกาลเมื่อสะสมข้อมูลครบอย่างน้อย 12-24 เดือน"
        ),
        sql=(
            "WITH monthly AS ("
            "  SELECT year_ce, month_num, SUM(total_permits) AS total "
            "  FROM agg_migrant_by_zone_month GROUP BY 1,2"
            ") "
            "SELECT CONCAT(year_ce,'-',LPAD(month_num,2,'0')) AS `เดือน`, total AS `แรงงานรวม`, "
            "ROUND(100*(total - LAG(total) OVER (ORDER BY year_ce, month_num)) / NULLIF(LAG(total) OVER (ORDER BY year_ce, month_num),0),1) AS `เปลี่ยนแปลงจากเดือนก่อน (%)` "
            "FROM monthly ORDER BY year_ce, month_num"
        ),
    )

    c_disease_caveat = _create_card(
        session_id, display="table",
        name="ทำไมไม่มีการพยากรณ์อัตราป่วย (Why No Disease-Burden Forecast)",
        description="คำอธิบายเชิงข้อมูลว่าทำไมแดชบอร์ดนี้ไม่สร้างตัวเลขพยากรณ์อัตราป่วย แม้จะมีแนวโน้มรายปีอยู่แล้วในแดชบอร์ด 16",
        sql=(
            "SELECT 'กรุงเทพมหานคร' AS `จังหวัด`, 2025 AS `ปี`, 15034.17 AS `อัตราป่วยรวม/แสนปชก.`, "
            "'ปีข้อมูลเต็มปี' AS `หมายเหตุ` "
            "UNION ALL SELECT 'กรุงเทพมหานคร', 2026, 3935.99, "
            "'ข้อมูลปี 2026 ยังไม่ครบปี (ปัจจุบัน) -- ตัวเลขลดลงมากน่าจะมาจากข้อมูลไม่ครบ ไม่ใช่แนวโน้มจริง "
            "การคำนวณพยากรณ์เชิงเส้นจาก 2 จุดนี้จะให้ค่าที่เข้าใจผิดอย่างมาก จึงงดสร้างตัวเลขพยากรณ์'"
        ),
    )

    print(f"[metabase] created: cagr_persona={c_cagr_by_persona} top_projection={c_projection_top} "
          f"migrant_mom={c_migrant_mom} disease_caveat={c_disease_caveat}")

    dash18 = _create_dashboard(
        session_id,
        name="18. แนวโน้มและคาดการณ์ความต้องการ (Seasonal Trend & Demand Forecast)",
        description=(
            "ประมาณการความต้องการบริการล่วงหน้า 1 ปี โดยใช้ CAGR ประชากร 2017-2025 (ข้อมูลครบและสม่ำเสมอทั้ง 312 หน่วยพื้นที่) "
            "เป็นฐานที่เชื่อถือได้ -- จงใจไม่สร้างตัวเลขพยากรณ์อัตราป่วยเพราะข้อมูลปีล่าสุดไม่ครบปี (ดูการ์ดคำอธิบาย) "
            "และไม่อ้างว่าพบรูปแบบฤดูกาลในข้อมูลแรงงานต่างด้าวที่มีเพียง 4 เดือน"
        ),
    )
    p_cluster = "d4e5f6a1b2c3"
    _set_dashboard_parameters(session_id, dash18, [_param(p_cluster, "บุคลิกพื้นที่", "cluster")])
    _set_dashboard_cards(session_id, dash18, [
        {"id": -1, "card_id": c_cagr_by_persona, "col": 0, "row": 0, "size_x": 12, "size_y": 9, "parameter_mappings": [], "series": []},
        {"id": -2, "card_id": c_disease_caveat, "col": 12, "row": 0, "size_x": 12, "size_y": 9, "parameter_mappings": [], "series": []},
        {"id": -3, "card_id": c_projection_top, "col": 0, "row": 9, "size_x": 24, "size_y": 10,
         "parameter_mappings": [{"parameter_id": p_cluster, "card_id": c_projection_top, "target": ["dimension", ["template-tag", "cluster"]]}], "series": []},
        {"id": -4, "card_id": c_migrant_mom, "col": 0, "row": 19, "size_x": 24, "size_y": 8, "parameter_mappings": [], "series": []},
    ])
    print(f"[metabase] dashboard 18 (Seasonal Trend & Demand Forecast) id={dash18}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
