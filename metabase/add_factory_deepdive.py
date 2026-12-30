"""Dashboard 10: Factory Deep-Dive -- more angles on fact_factory (DIW
registry) beyond the province rollup on dashboard 5. Deliberately never
surfaces factory_name (same PII-hint caution kmch-ml's own load_inputs.py
already applies to this column) -- every card here is an aggregate/bucket.

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_factory_deepdive.py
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

    c_workers = _create_card(
        session_id, display="bar",
        name="การกระจายขนาดโรงงานตามจำนวนแรงงาน (Factory Size by Workers)",
        description="จำนวนโรงงาน (fact_factory) แยกตามช่วงจำนวนแรงงาน",
        sql=(
            "SELECT CASE WHEN workers<10 THEN '< 10 คน' WHEN workers<50 THEN '10-49 คน' "
            "WHEN workers<200 THEN '50-199 คน' WHEN workers<500 THEN '200-499 คน' ELSE '500 คนขึ้นไป' END AS `ช่วงจำนวนแรงงาน`, "
            "CASE WHEN workers<10 THEN 1 WHEN workers<50 THEN 2 WHEN workers<200 THEN 3 WHEN workers<500 THEN 4 ELSE 5 END AS ord, "
            "COUNT(*) AS `จำนวนโรงงาน` FROM fact_factory WHERE workers IS NOT NULL GROUP BY 1, 2 ORDER BY ord"
        ),
        viz_settings={"graph.dimensions": ["ช่วงจำนวนแรงงาน"], "graph.metrics": ["จำนวนโรงงาน"]},
    )

    c_capital = _create_card(
        session_id, display="bar",
        name="การกระจายขนาดโรงงานตามทุนจดทะเบียน (Factory Size by Registered Capital)",
        description="จำนวนโรงงาน แยกตามช่วงทุนจดทะเบียน (บาท)",
        sql=(
            "SELECT CASE WHEN capital<1000000 THEN '< 1 ล้าน' WHEN capital<10000000 THEN '1-10 ล้าน' "
            "WHEN capital<100000000 THEN '10-100 ล้าน' WHEN capital<1000000000 THEN '100 ล้าน-1 พันล้าน' ELSE '1 พันล้านขึ้นไป' END AS `ช่วงทุนจดทะเบียน`, "
            "CASE WHEN capital<1000000 THEN 1 WHEN capital<10000000 THEN 2 WHEN capital<100000000 THEN 3 WHEN capital<1000000000 THEN 4 ELSE 5 END AS ord, "
            "COUNT(*) AS `จำนวนโรงงาน` FROM fact_factory WHERE capital IS NOT NULL GROUP BY 1, 2 ORDER BY ord"
        ),
        viz_settings={"graph.dimensions": ["ช่วงทุนจดทะเบียน"], "graph.metrics": ["จำนวนโรงงาน"]},
    )

    c_resolution = _create_card(
        session_id, display="pie",
        name="อัตราการระบุหน่วยพื้นที่สำเร็จ (Area Resolution Rate)",
        description=(
            "สัดส่วนโรงงานที่ระบุ area_key (หน่วยพื้นที่ย่อย) สำเร็จ จากการจับคู่ชื่อ (amphoe,tambon) กับ dim_tambon_unit_xwalk "
            "-- ทุกแถวมี geo_key (จังหวัด/อำเภอ) เสมอ แต่ area_key ละเอียดกว่าอาจจับคู่ไม่สำเร็จ"
        ),
        sql=(
            "SELECT CASE WHEN area_key IS NOT NULL THEN 'ระบุหน่วยพื้นที่สำเร็จ' ELSE 'ไม่สำเร็จ' END AS `สถานะ`, COUNT(*) AS `จำนวนโรงงาน` "
            "FROM fact_factory GROUP BY 1"
        ),
    )

    c_horsepower = _create_card(
        session_id, display="bar",
        name="การกระจายกำลังแรงม้าเครื่องจักร (Horsepower Distribution)",
        description="จำนวนโรงงาน แยกตามช่วงกำลังแรงม้ารวมของเครื่องจักร",
        sql=(
            "SELECT CASE WHEN horsepower<50 THEN '< 50 แรงม้า' WHEN horsepower<200 THEN '50-199 แรงม้า' "
            "WHEN horsepower<1000 THEN '200-999 แรงม้า' ELSE '1,000 แรงม้าขึ้นไป' END AS `ช่วงกำลังแรงม้า`, "
            "CASE WHEN horsepower<50 THEN 1 WHEN horsepower<200 THEN 2 WHEN horsepower<1000 THEN 3 ELSE 4 END AS ord, "
            "COUNT(*) AS `จำนวนโรงงาน` FROM fact_factory WHERE horsepower IS NOT NULL GROUP BY 1, 2 ORDER BY ord"
        ),
        viz_settings={"graph.dimensions": ["ช่วงกำลังแรงม้า"], "graph.metrics": ["จำนวนโรงงาน"]},
    )

    print(f"[metabase] created: workers={c_workers} capital={c_capital} resolution={c_resolution} horsepower={c_horsepower}")

    dash10 = _create_dashboard(
        session_id,
        name="10. โรงงานเชิงลึก (Factory Deep-Dive)",
        description="มุมมองเพิ่มเติมของ fact_factory (DIW) นอกเหนือจากจำนวนโรงงานรายจังหวัดในแดชบอร์ด 5 -- ขนาดตามแรงงาน/ทุนจดทะเบียน/แรงม้า และคุณภาพการระบุหน่วยพื้นที่ ไม่แสดงชื่อโรงงานรายตัว (ข้อมูลที่อาจสื่อถึงตัวตน)",
    )
    _set_dashboard_cards(session_id, dash10, [
        {"id": -1, "card_id": c_workers, "col": 0, "row": 0, "size_x": 12, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -2, "card_id": c_capital, "col": 12, "row": 0, "size_x": 12, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -3, "card_id": c_resolution, "col": 0, "row": 8, "size_x": 12, "size_y": 8, "parameter_mappings": [], "series": []},
        {"id": -4, "card_id": c_horsepower, "col": 12, "row": 8, "size_x": 12, "size_y": 8, "parameter_mappings": [], "series": []},
    ])
    print(f"[metabase] dashboard 10 (Factory Deep-Dive) id={dash10}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
