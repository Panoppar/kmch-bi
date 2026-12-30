"""Dashboard 13: Migrant Worker Deep-Dive -- more angles on
fact_migrant_worker_permit beyond nationality/zone-month already on
dashboards 3/4: permit-category breakdown with gender, overall gender
split, and a month-by-month trend of the 2 largest permit categories.

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_migrant_deepdive.py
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


def _create_card(session_id, *, name, description, sql, display, viz_settings=None):
    payload = {
        "name": name, "description": description, "collection_id": COLLECTION_ID,
        "display": display, "visualization_settings": viz_settings or {},
        "dataset_query": {"type": "native", "native": {"query": sql, "template-tags": {}}, "database": DATABASE_ID},
    }
    r = requests.post(f"{MB_URL}/api/card", headers=_headers(session_id), json=payload)
    r.raise_for_status()
    return r.json()["id"]


def _create_dashboard(session_id, *, name, description):
    r = requests.post(f"{MB_URL}/api/dashboard", headers=_headers(session_id),
                       json={"name": name, "description": description, "collection_id": COLLECTION_ID})
    r.raise_for_status()
    return r.json()["id"]


def _set_dashboard_cards(session_id, dashboard_id, dashcards):
    r = requests.put(f"{MB_URL}/api/dashboard/{dashboard_id}/cards", headers=_headers(session_id), json={"cards": dashcards})
    r.raise_for_status()


def main():
    session_id = _session()

    c_category = _create_card(
        session_id, display="bar",
        name="ใบอนุญาตแรงงานต่างด้าวตามมาตรา พร้อมเพศ (Permits by Category, with Gender)",
        description="ผลรวมใบอนุญาตตามมาตรากฎหมาย (permit_category) แยกชาย/หญิง -- เฉพาะแถวระดับหมวด (nationality IS NULL) เพื่อไม่นับซ้ำกับแถวแยกสัญชาติ",
        sql=(
            "SELECT permit_category AS `มาตรา`, SUM(male) AS `ชาย`, SUM(female) AS `หญิง` "
            "FROM fact_migrant_worker_permit WHERE nationality IS NULL GROUP BY 1 ORDER BY (SUM(male)+SUM(female)) DESC"
        ),
        viz_settings={"graph.dimensions": ["มาตรา"], "graph.metrics": ["ชาย", "หญิง"]},
    )

    c_gender = _create_card(
        session_id, display="pie",
        name="สัดส่วนเพศแรงงานต่างด้าวโดยรวม (Overall Gender Split)",
        description="ผลรวมชาย/หญิง ทุกมาตรา ทุกเขต ทุกเดือนที่มีข้อมูล (nationality IS NULL เพื่อไม่นับซ้ำ)",
        sql="SELECT 'ชาย' AS `เพศ`, SUM(male) AS `จำนวน` FROM fact_migrant_worker_permit WHERE nationality IS NULL UNION ALL SELECT 'หญิง', SUM(female) FROM fact_migrant_worker_permit WHERE nationality IS NULL",
    )

    c_trend = _create_card(
        session_id, display="line",
        name="แนวโน้มรายเดือน 2 มาตราหลัก (Monthly Trend, Top 2 Categories)",
        description="มาตรา 63/2 และมาตรา 59 MOU (2 มาตราที่มีจำนวนมากที่สุด) ตามเดือนที่มีข้อมูล -- ยังมีประวัติสั้น (4 เดือน ณ ตอนสร้าง)",
        sql=(
            "SELECT CONCAT(d.year_ce,'-',LPAD(m.report_month_num,2,'0')) AS `เดือน`, m.permit_category AS `มาตรา`, SUM(m.total) AS `จำนวนรวม` "
            "FROM fact_migrant_worker_permit m JOIN dim_date d ON d.date_key = m.date_key "
            "WHERE m.nationality IS NULL AND m.permit_category IN ('มาตรา 63/2','มาตรา 59 MOU') "
            "GROUP BY 1, 2 ORDER BY 2, 1"
        ),
        viz_settings={"graph.dimensions": ["เดือน", "มาตรา"], "graph.metrics": ["จำนวนรวม"]},
    )

    print(f"[metabase] created: category={c_category} gender={c_gender} trend={c_trend}")

    dash13 = _create_dashboard(
        session_id,
        name="13. แรงงานต่างด้าวเชิงลึก (Migrant Worker Deep-Dive)",
        description="มุมมองเพิ่มเติมของ fact_migrant_worker_permit นอกเหนือจากสัญชาติ/เขต-เดือนในแดชบอร์ด 3/4 -- แยกตามมาตรากฎหมายพร้อมเพศ และแนวโน้มรายเดือนของ 2 มาตราหลัก",
    )
    _set_dashboard_cards(session_id, dash13, [
        {"id": -1, "card_id": c_category, "col": 0, "row": 0, "size_x": 16, "size_y": 9, "parameter_mappings": [], "series": []},
        {"id": -2, "card_id": c_gender, "col": 16, "row": 0, "size_x": 8, "size_y": 9, "parameter_mappings": [], "series": []},
        {"id": -3, "card_id": c_trend, "col": 0, "row": 9, "size_x": 24, "size_y": 8, "parameter_mappings": [], "series": []},
    ])
    print(f"[metabase] dashboard 13 (Migrant Worker Deep-Dive) id={dash13}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
