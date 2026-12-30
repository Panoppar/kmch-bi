"""Put csvdyn output into the landing zone -- the stand-in for the upload
page, which is not rebuilt yet (see TODO.md).

    docker compose run --rm -v "C:/path/to/output:/in:ro" --entrypoint python elt-runner \
        land_hospital_file.py /in/appointmentlist.processed.csv [/in/more.processed.csv ...]

    # revenue-by-payor reports have no date column: give the month, unless the
    # original file name already carries it (revenuebypayoropd_2026-01.csv)
    ... land_hospital_file.py --month 2026-11 /in/revenuebypayoropd.processed.csv

Each <stem>.processed.csv must have its <stem>.manifest.json next to it.
The pair is stored as
    hospital/incoming/<rule>/<stem>__<YYYYMMDD>_<sha8>.{processed.csv,manifest.json}
so every version is kept and identical bytes are stored once. Nothing is
checked here beyond the pairing: the pipeline re-validates every file
(hospital_pipeline.validate) and records failures in
bronze.hospital_rejected_file. Then run the hospital pipeline:

    docker compose run --rm elt-runner python run_pipeline.py --domain hospital
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path

import landing_store

PREFIX = "hospital/incoming"


def land(csv_path: Path, month: str | None) -> str:
    if not csv_path.name.endswith(".processed.csv"):
        raise SystemExit(f"{csv_path.name}: expected a *.processed.csv file from csvdyn")
    stem = csv_path.name[: -len(".processed.csv")]
    if "__" in stem:
        raise SystemExit(f"{csv_path.name}: '__' is reserved for the landing-zone version suffix, rename the file")
    manifest_path = csv_path.with_name(f"{stem}.manifest.json")
    if not manifest_path.exists():
        raise SystemExit(f"{csv_path.name}: {manifest_path.name} not found next to it")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    rule = manifest.get("rule")
    if not rule or not re.fullmatch(r"[a-z0-9_]+", rule):
        raise SystemExit(f"{manifest_path.name}: no valid 'rule' field")
    if month:
        if not re.fullmatch(r"20\d{2}-(0[1-9]|1[0-2])", month):
            raise SystemExit(f"--month {month!r}: expected YYYY-MM")
        # the manifest's output_sha256 covers only the CSV bytes, so this is safe
        manifest["report_month"] = month
    csv_bytes = csv_path.read_bytes()
    manifest_bytes = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
    sha8 = hashlib.sha256(csv_bytes + manifest_bytes).hexdigest()[:8]

    s3, bucket = landing_store._client(), landing_store._bucket()
    existing = s3.list_objects_v2(Bucket=bucket, Prefix=f"{PREFIX}/{rule}/{stem}__").get("Contents", [])
    same = [o["Key"] for o in existing if o["Key"].endswith(f"_{sha8}.processed.csv")]
    if same:
        return f"already landed as {same[0]}"
    base = f"{PREFIX}/{rule}/{stem}__{date.today():%Y%m%d}_{sha8}"
    # manifest last: the pipeline only picks up a pair once both halves exist
    s3.put_object(Bucket=bucket, Key=f"{base}.processed.csv", Body=csv_bytes)
    s3.put_object(Bucket=bucket, Key=f"{base}.manifest.json", Body=manifest_bytes)
    return f"landed {base}.processed.csv"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--month", help="report month YYYY-MM, for reports without a date column")
    ap.add_argument("files", nargs="+", type=Path)
    args = ap.parse_args()
    landing_store.ensure_bucket()
    for f in args.files:
        print(f"{f.name}: {land(f, args.month)}")


if __name__ == "__main__":
    sys.exit(main())
