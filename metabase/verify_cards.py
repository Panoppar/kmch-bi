"""Run every Metabase card and report the ones that fail or come back empty.

Each card on a dashboard is run the way the dashboard runs it (through the
dashboard's own endpoint, with the dashboard filters' default values), so
broken filter wiring shows up too. Cards on no dashboard are run on their
own. Standard library only.

    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/verify_cards.py
    ... python metabase/verify_cards.py --collection "โรงพยาบาล (Hospital)"   # one collection tree
    ... python metabase/verify_cards.py --json report.json                 # also write the results

Exit code 1 if any card errors. An empty result is reported, not failed:
some cards are empty by design until their source has data (e.g. factory
lists while DIW is down).
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
import urllib.error
import urllib.request

if sys.stdout.encoding is None or sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

MB_URL = os.environ.get("MB_URL", "http://localhost:3000")


def api(method: str, path: str, body: dict | None = None, session: str | None = None, timeout: int = 300):
    req = urllib.request.Request(f"{MB_URL}{path}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    if session:
        req.add_header("X-Metabase-Session", session)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        return {"status": "failed", "error": f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}"}


def _outcome(result: dict) -> tuple[str, int, str]:
    """-> (ok|empty|error, rows, error text)"""
    if result.get("status") != "completed" or result.get("error"):
        err = result.get("error") or result.get("error_type") or json.dumps(result)[:300]
        return "error", 0, str(err).replace("\n", " ")[:300]
    rows = result.get("row_count")
    if rows is None:
        rows = len(result.get("data", {}).get("rows", []))
    return ("ok" if rows else "empty"), rows, ""


def _collections_under(session: str, name: str) -> set[int]:
    cols = api("GET", "/api/collection", session=session)
    roots = [c["id"] for c in cols if c.get("name") == name and not c.get("archived")]
    if not roots:
        sys.exit(f"collection {name!r} not found")
    ids = set(roots)
    for c in cols:
        if isinstance(c.get("id"), int) and any(f"/{r}/" in (c.get("location") or "") for r in roots):
            ids.add(c["id"])
    return ids


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--collection", help="only dashboards/cards in this collection and its sub-collections")
    ap.add_argument("--json", help="write the results to this file")
    args = ap.parse_args()

    session = api("POST", "/api/session", {"username": os.environ["MB_EMAIL"],
                                           "password": os.environ["MB_PASSWORD"]})["id"]
    scope = _collections_under(session, args.collection) if args.collection else None
    in_scope = (lambda cid: True) if scope is None else (lambda cid: cid in scope)

    results = []
    seen_cards: set[int] = set()
    for d in sorted(api("GET", "/api/dashboard", session=session), key=lambda d: d["id"]):
        if d.get("archived") or not in_scope(d.get("collection_id")):
            continue
        dash = api("GET", f"/api/dashboard/{d['id']}", session=session)
        params = {p["id"]: p for p in dash.get("parameters", [])}
        tabs = {t["id"]: t["name"] for t in dash.get("tabs", [])}
        for dc in sorted(dash.get("dashcards", []), key=lambda x: (x.get("dashboard_tab_id") or 0, x["row"], x["col"])):
            card = dc.get("card") or {}
            if not dc.get("card_id") or card.get("display") in (None, "text", "heading", "link"):
                continue
            seen_cards.add(dc["card_id"])
            body = {"parameters": [
                {"id": m["parameter_id"], "type": params[m["parameter_id"]]["type"], "target": m["target"],
                 "value": params[m["parameter_id"]]["default"]}
                for m in dc.get("parameter_mappings", [])
                if m.get("parameter_id") in params and params[m["parameter_id"]].get("default") is not None]}
            res = api("POST", f"/api/dashboard/{d['id']}/dashcard/{dc['id']}/card/{dc['card_id']}/query",
                      body, session=session)
            status, rows, err = _outcome(res)
            results.append({"dashboard": d["name"], "tab": tabs.get(dc.get("dashboard_tab_id"), ""),
                            "card_id": dc["card_id"], "card": card.get("name"), "status": status, "rows": rows,
                            "error": err})

    for c in api("GET", "/api/card", session=session):
        if c["id"] in seen_cards or c.get("archived") or not in_scope(c.get("collection_id")):
            continue
        status, rows, err = _outcome(api("POST", f"/api/card/{c['id']}/query", {}, session=session))
        results.append({"dashboard": "(on no dashboard)", "tab": "", "card_id": c["id"], "card": c["name"],
                        "status": status, "rows": rows, "error": err})

    current = None
    for r in results:
        if r["dashboard"] != current:
            current = r["dashboard"]
            print(f"\n== {current}")
        mark = {"ok": "OK   ", "empty": "EMPTY", "error": "ERROR"}[r["status"]]
        tab = f"[{r['tab']}] " if r["tab"] else ""
        print(f"  {mark} {r['rows']:>6}  {tab}{r['card']}" + (f"\n         -> {r['error']}" if r["error"] else ""))
    counts = {s: sum(1 for r in results if r["status"] == s) for s in ("ok", "empty", "error")}
    print(f"\n{len(results)} card runs: {counts['ok']} ok, {counts['empty']} empty, {counts['error']} error")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=1)
    return 1 if counts["error"] else 0


if __name__ == "__main__":
    sys.exit(main())
