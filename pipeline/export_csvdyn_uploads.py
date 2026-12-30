"""Cutover helper: copy every file pair csvdyn's upload page stored in its own
SeaweedFS bucket (incoming/<rule>/<stem>.processed.csv + .manifest.json) to
a folder, ready for land_hospital_file.py. Reads only; never deletes or
changes anything in the csvdyn bucket.

Run it on csvdyn's compose network while csvdyn's seaweedfs service is up
(keys from csvdyn's data_platform/.env, SEAWEEDFS_PIPELINE_*):

    docker compose run --rm --no-deps --network csvdyn-platform_default -v "%CD%\\csvdyn_export:/out" \
        -e SRC_ACCESS_KEY=... -e SRC_SECRET_KEY=... --entrypoint python elt-runner \
        export_csvdyn_uploads.py --endpoint http://seaweedfs:8333 --bucket csvdyn-uploads /out

Manifests keep their report_month (written by the old upload page), so
revenue reports keep their month.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import boto3
from botocore.client import Config


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", required=True)
    ap.add_argument("--bucket", default="csvdyn-uploads")
    ap.add_argument("--prefix", default="incoming/")
    ap.add_argument("out", type=Path)
    a = ap.parse_args()
    s3 = boto3.client("s3", endpoint_url=a.endpoint, aws_access_key_id=os.environ["SRC_ACCESS_KEY"],
                      aws_secret_access_key=os.environ["SRC_SECRET_KEY"], config=Config(signature_version="s3v4"),
                      region_name="us-east-1")
    a.out.mkdir(parents=True, exist_ok=True)
    n = 0
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=a.bucket, Prefix=a.prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if not key.endswith((".processed.csv", ".manifest.json")):
                continue
            name = key.rsplit("/", 1)[-1]
            target = a.out / name
            if target.exists():
                raise SystemExit(f"two uploads share the file name {name}; export them by rule folder instead")
            target.write_bytes(s3.get_object(Bucket=a.bucket, Key=key)["Body"].read())
            n += 1
    pairs = len(list(a.out.glob("*.processed.csv")))
    print(f"exported {n} files ({pairs} csv) to {a.out}")


if __name__ == "__main__":
    main()
