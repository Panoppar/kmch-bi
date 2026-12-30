"""Adds one donut-chart card to Dashboard 2 (Segmentation & ML): how many
of the 312 units fall into each raw ML cluster C1-C5.

Run this AFTER build_dashboards.py has created Dashboard 2 (hardcodes
dashboard_id=2).

Usage:
    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/add_cluster_donut_card.py
"""

import os

import requests

import _ids  # kmch-bi: Metabase ids by name, see _ids.py

MB_URL = os.environ.get("MB_URL", "http://localhost:3000")
MB_EMAIL = os.environ["MB_EMAIL"]
MB_PASSWORD = os.environ["MB_PASSWORD"]
DATABASE_ID = _ids.database_id()  # kmch-bi: looked up by name (was 2)
COLLECTION_ID = _ids.collection_id()  # kmch-bi: looked up by name (was 3)
DASH_SEG = _ids.dashboard_id(_ids.DASH_SEG_NAME)  # kmch-bi: looked up by name (was 2)


def _headers(session_id):
    return {"X-Metabase-Session": session_id, "Content-Type": "application/json"}


def _session():
    r = requests.post(f"{MB_URL}/api/session", json={"username": MB_EMAIL, "password": MB_PASSWORD})
    r.raise_for_status()
    return r.json()["id"]


def main():
    session_id = _session()
    headers = _headers(session_id)

    sql = (
        "SELECT ml_cluster_id AS `กลุ่ม ML`, COUNT(*) AS `จำนวนหน่วยพื้นที่` "
        "FROM agg_area_profile WHERE ml_cluster_id IS NOT NULL GROUP BY 1 ORDER BY 1"
    )
    payload = {
        "name": "สัดส่วนหน่วยพื้นที่ตามกลุ่ม ML C1-C5 (Units by ML Cluster)",
        "description": "จำนวนหน่วยพื้นที่ (ตำบล/แขวง) ในแต่ละกลุ่ม ML ดิบ C1-C5 จาก agg_area_profile -- รวม 312 หน่วย",
        "collection_id": COLLECTION_ID,
        "display": "pie",
        "visualization_settings": {"pie.show_total": True, "pie.show_labels": True},
        "dataset_query": {"type": "native", "native": {"query": sql, "template-tags": {}}, "database": DATABASE_ID},
    }
    r = requests.post(f"{MB_URL}/api/card", headers=headers, json=payload)
    r.raise_for_status()
    card_id = r.json()["id"]
    print(f"[metabase] created card {card_id}")

    dash = requests.get(f"{MB_URL}/api/dashboard/{DASH_SEG}", headers=headers).json()
    existing = [
        {"id": dc["id"], "card_id": dc["card_id"], "col": dc["col"], "row": dc["row"],
         "size_x": dc["size_x"], "size_y": dc["size_y"],
         "parameter_mappings": dc.get("parameter_mappings", []), "series": dc.get("series", []),
         "visualization_settings": dc.get("visualization_settings", {})}
        for dc in dash["dashcards"]
    ]
    max_row = max(dc["row"] + dc["size_y"] for dc in existing)
    new_card = {"id": -1, "card_id": card_id, "col": 0, "row": max_row, "size_x": 10, "size_y": 9,
                "parameter_mappings": [], "series": []}
    r2 = requests.put(f"{MB_URL}/api/dashboard/{DASH_SEG}/cards", headers=headers, json={"cards": existing + [new_card]})
    r2.raise_for_status()
    print(f"[metabase] added card {card_id} to dashboard {DASH_SEG}")
    print("[metabase] done")


if __name__ == "__main__":
    main()
