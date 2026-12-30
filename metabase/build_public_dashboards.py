"""Build all public-domain dashboards (from clinical-dwh) in dependency order.

clinical-dwh grew its 22 dashboards one script at a time; several scripts
add cards or filters to dashboards an earlier one created, so order matters.
None of them is idempotent at the card level (a re-run adds duplicates), so
run this once on a Metabase whose segmentation collection is empty. To
rebuild, archive that collection first (see build_dashboards.py's docstring).

    MB_URL=http://localhost:3000 MB_EMAIL=... MB_PASSWORD=... python metabase/build_public_dashboards.py
"""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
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

for script in ORDER:
    print(f"\n=== {script}", flush=True)
    rc = subprocess.call([sys.executable, str(HERE / script)])
    if rc:
        sys.exit(f"{script} failed (exit {rc}); later scripts depend on it, stopping")
print("\nall public dashboards built")
