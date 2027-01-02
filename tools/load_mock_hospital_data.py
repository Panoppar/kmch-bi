"""Development only: de-identify csvdyn's mock hospital reports and land them.

Refuses to run when .env says ENVIRONMENT=production (same one-way rule as
csvdyn's mock_data/_env_guard.py, but reading kmch-bi's own .env).

Needs a Python with csvdyn's requirements (vendor/csvdyn/requirements.lock)
on the host, and the stack up (landing-zone). Then:

    python tools/load_mock_hospital_data.py
    docker compose run --rm elt-runner python run_pipeline.py --domain hospital

Hashing is Argon2id per identifier, so the full mock set takes about half
an hour.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "vendor" / "csvdyn"


def environment() -> str:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("ENVIRONMENT"):
                return line.split("=", 1)[1].strip().strip("'\"")
    return "development"


def main() -> int:
    if environment().lower() == "production":
        print(f"REFUSING TO RUN: {ROOT / '.env'} has ENVIRONMENT=production. Mock data never goes into a "
              "production warehouse.", file=sys.stderr)
        return 2
    sys.path.insert(0, str(VENDOR))
    from csvdyn.config import load_ruleset
    from csvdyn.controller import process_file

    rs = load_ruleset(VENDOR / "config" / "rules.yaml")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        for src in sorted((VENDOR / "mock_data").glob("*.csv")):
            outcome = process_file(src, rs, output_dir=out)
            print(f"{src.name}: {'ok' if outcome.success else 'FAILED ' + str(outcome.error_code)}", flush=True)
        # revenue reports take their month from the original file name (revenuebypayoropd_2026-01.csv)
        return subprocess.call(
            ["docker", "compose", "run", "--rm", "-v", f"{out}:/in:ro", "--entrypoint", "sh", "elt-runner",
             "-c", "python land_hospital_file.py /in/*.processed.csv"], cwd=ROOT)


if __name__ == "__main__":
    sys.exit(main())
