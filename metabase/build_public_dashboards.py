"""Build all public-domain dashboards in dependency order. Safe to re-run.

The 22 dashboards grew one script at a time; several scripts add cards or
filters to dashboards an earlier one created, so order matters. The scripts
themselves add new cards on every run, so this first deletes every card and
dashboard inside the public collection (_ids.SEGMENTATION_COLLECTION, found
by name; nothing outside it is touched) and then builds them all again.
Running it twice gives the same 22 dashboards. Like the hospital script, it
throws away edits made in Metabase inside that collection: put them into the
scripts first. Dashboard and card ids change on every rebuild.

    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/build_public_dashboards.py
"""

import subprocess
import sys
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _ids  # noqa: E402  (needs HERE on the path)

def clear_public_collection() -> None:
    """Hard-delete every card and dashboard in the public collection (and nothing
    outside it), the same way metabase/hospital/setup_metabase.py clears its own."""
    coll = next((c for c in _ids._get("/api/collection")
                 if c.get("name") == _ids.SEGMENTATION_COLLECTION and not c.get("archived")), None)
    if coll is None:
        print("public collection not there yet: nothing to clear")
        return
    ours = {coll["id"]} | {c["id"] for c in _ids._get("/api/collection")
                           if isinstance(c.get("id"), int) and f"/{coll['id']}/" in (c.get("location") or "")}

    def delete(path: str) -> None:
        r = requests.delete(f"{_ids.MB_URL}{path}", headers=_ids._headers())
        if r.status_code != 404:  # deleting one item can remove another further down the list
            r.raise_for_status()

    cards = [c for c in _ids._get("/api/card") if c.get("collection_id") in ours]
    for card in cards:
        delete(f"/api/card/{card['id']}")
    dashboards = [d for d in _ids._get("/api/dashboard") if d.get("collection_id") in ours]
    for dash in dashboards:
        delete(f"/api/dashboard/{dash['id']}")
    print(f"cleared the public collection: {len(cards)} cards, {len(dashboards)} dashboards deleted")


# The public cards were filed by hand into this sub-collection of the public
# collection; the scripts create cards at its top level, so they are moved back
# after a build (like the hospital script's "Cards" collection).
CARDS_SUBCOLLECTION = "Cards_Segmentation"


def file_cards_into_subcollection() -> None:
    coll = _ids.collection_id()
    sub = next((c for c in _ids._get("/api/collection") if c.get("name") == CARDS_SUBCOLLECTION
                and c.get("location") == f"/{coll}/" and not c.get("archived")), None)
    if sub is None:
        return
    cards = [c for c in _ids._get("/api/card") if c.get("collection_id") == coll]
    for card in cards:
        r = requests.put(f"{_ids.MB_URL}/api/card/{card['id']}", headers=_ids._headers(),
                         json={"collection_id": sub["id"]})
        r.raise_for_status()
    print(f"filed {len(cards)} cards into {CARDS_SUBCOLLECTION}")


ORDER = [
    "build_dashboards.py",                     # 1-3
    "add_enhancements.py",                     # filters + extra cards on 1-3
    "add_segmentation_depth.py",               # cards on 2
    "add_cluster_donut_card.py",               # card on 2
    "add_basic_dashboard.py",                  # 4
    "add_source_data_dashboards.py",           # 5, 6
    "add_adjacency_and_health_dashboards.py",  # 7, 8
    "add_population_deepdive.py",              # 9
    "add_factory_deepdive.py",                 # 10
    "add_income_deepdive.py",                  # 11
    "add_community_disease_deepdive.py",       # 12
    "add_migrant_deepdive.py",                 # 13
    "add_ml_action_dashboard.py",              # 14
    "add_executive_cockpit.py",                # 15
    "add_spatial_intelligence_overview.py",    # 16
    "add_action_matrix.py",                    # 17
    "add_core_tier_ranking_card.py",           # card on 17
    "add_demand_forecast.py",                  # 18
    "add_adjacency_risk_spillover.py",         # 19
    "add_market_outreach_competitor.py",       # 20
    "add_core_catchment_profiles.py",          # 22 (numbered 21 in its own docstring)
    "add_aucc_priority_dashboard.py",          # 23
]

clear_public_collection()

for script in ORDER:
    print(f"\n=== {script}", flush=True)
    rc = subprocess.call([sys.executable, str(HERE / script)])
    if rc:
        sys.exit(f"{script} failed (exit {rc}); later scripts depend on it, stopping")
file_cards_into_subcollection()
print("\nall public dashboards built")
