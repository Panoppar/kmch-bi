"""kmch-bi: Metabase ids looked up by name instead of hardcoded.

clinical-dwh's dashboard scripts hardcoded ids that only held on its own
Metabase (database 2, collection 3, dashboards 1/2/3/17, card 8). In the
shared kmch-bi Metabase the hospital dashboards take ids too, so a
hardcoded id could point at the wrong object -- and add_enhancements.py
would then rewrite a hospital dashboard. Every script now imports these.
"""

from __future__ import annotations

import functools
import os

import requests

MB_URL = os.environ.get("MB_URL", "http://localhost:3000")
SEGMENTATION_COLLECTION = "แดชบอร์ดกลุ่มลูกค้าโรงพยาบาล (Segmentation)"

DASH_EXEC_NAME = "1. ภาพรวมผู้บริหาร (Executive Overview)"
DASH_SEG_NAME = "2. กลุ่มลูกค้าและผล ML (Segmentation & ML)"
DASH_OPS_NAME = "3. ปฏิบัติการและพื้นที่ (Operational / Outreach)"
DASH_ACTION_MATRIX_NAME = "17. ตารางปฏิบัติการเชิงพื้นที่ (Action Matrix)"
WORKLIST_CARD_NAME = "รายการพื้นที่ที่ควรพิจารณาก่อน (Worklist)"  # was card 8

# the 10 cards build_dashboards.py creates, in order: clinical-dwh referred to them as cards 1-10
BASE_CARD_NAMES = {
    1: "ประชากรรวมในพื้นที่ให้บริการ",
    2: "จำนวนหน่วยพื้นที่ในเขตให้บริการ",
    3: "เปรียบเทียบกลุ่มลูกค้า (ML Segment)",
    4: "แนวโน้มประชากรตามระดับพื้นที่ (Catchment Tier)",
    5: "รายละเอียดการแบ่งกลุ่มรายหน่วยพื้นที่",
    6: "เทียบป้ายกำกับตามกฎ (CL-G1) กับกลุ่ม ML",
    7: "หน่วยพื้นที่ที่กลุ่ม ML ไม่เสถียร",
    8: "รายการพื้นที่ที่ควรพิจารณาก่อน (Worklist)",
    9: "สรุปใบอนุญาตแรงงานต่างด้าวรายเขต/เดือน",
    10: "แนวโน้มใบอนุญาตแรงงานต่างด้าวรายเดือน (รวมทุกเขต)",
}


@functools.lru_cache(maxsize=None)
def _headers() -> dict:
    r = requests.post(f"{MB_URL}/api/session",
                      json={"username": os.environ["MB_EMAIL"], "password": os.environ["MB_PASSWORD"]})
    r.raise_for_status()
    return {"X-Metabase-Session": r.json()["id"], "Content-Type": "application/json"}


def _get(path: str):
    r = requests.get(f"{MB_URL}{path}", headers=_headers())
    r.raise_for_status()
    return r.json()


@functools.lru_cache(maxsize=None)
def database_id() -> int:
    name = os.environ.get("MB_DATABASE_NAME", "gold")
    data = _get("/api/database")
    for db in data.get("data", data if isinstance(data, list) else []):
        if db["name"] == name:
            return db["id"]
    raise RuntimeError(f"no Metabase database connection named {name!r}")


@functools.lru_cache(maxsize=None)
def collection_id() -> int:
    for c in _get("/api/collection"):
        if c.get("name") == SEGMENTATION_COLLECTION and not c.get("archived"):
            return c["id"]
    raise RuntimeError(f"collection {SEGMENTATION_COLLECTION!r} not found -- run build_dashboards.py first")


def dashboard_id(name: str) -> int:
    """The newest non-archived dashboard with this exact name, inside the segmentation collection."""
    coll = collection_id()
    found = [d["id"] for d in _get("/api/dashboard")
             if d["name"] == name and d.get("collection_id") == coll and not d.get("archived")]
    if not found:
        raise RuntimeError(f"dashboard {name!r} not found in collection {SEGMENTATION_COLLECTION!r}")
    return max(found)


def card_id(name: str) -> int:
    coll = collection_id()
    found = [c["id"] for c in _get("/api/card")
             if c["name"] == name and c.get("collection_id") == coll and not c.get("archived")]
    if not found:
        raise RuntimeError(f"card {name!r} not found in collection {SEGMENTATION_COLLECTION!r}")
    return max(found)


def base_card(n: int) -> int:
    """Card n (1-10) of build_dashboards.py, by name."""
    return card_id(BASE_CARD_NAMES[n])


@functools.lru_cache(maxsize=None)
def _fields() -> dict[tuple[str, str], int]:
    meta = _get(f"/api/database/{database_id()}/metadata")
    return {(t["name"], f["name"]): f["id"] for t in meta.get("tables", []) for f in t.get("fields", [])}


def field_id(table: str, column: str) -> int:
    """Metabase field id of gold.<table>.<column> (clinical-dwh hardcoded these, e.g. 534)."""
    try:
        return _fields()[(table, column)]
    except KeyError:
        raise RuntimeError(f"Metabase has no field {table}.{column} -- sync the gold database first") from None
