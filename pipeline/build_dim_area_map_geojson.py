"""Builds the unit-level GeoJSON backing Metabase's "kmch_dim_area" custom
region map (see docs/clinical-dwh.html / the Metabase Admin > Maps >
Custom Maps setting) and uploads it to the SeaweedFS landing zone at
maps/dim_area_units.geojson, served anonymously via the Filer (port 8888,
no S3 auth needed -- confirmed live).

Not part of run_pipeline.py's normal flow -- this is a Metabase
presentation-layer asset, not warehouse data, so it doesn't need to
regenerate on every ETL run. Re-run it by hand after a bronze/gold schema
wipe, or if dim_area/geo_boundary_polygon's content changes:
    docker compose run --rm -T elt-runner python - < pipeline/build_dim_area_map_geojson.py

One polygon per gold.dim_area.unit_code, resolved as:
  1. A direct polygon for 'TH' + unit_code, if one exists. Covers every
     post-2019 Bangkok khwaeng-split unit whose original PRE-split tambon
     code (= this unit_code) still has its own complete polygon in this
     boundary snapshot -- confirmed live this covers all 7 merged units,
     including the 2 (104701 บางนา, 105001 บางบอน) that a naive "union
     the split siblings' own polygons" approach misses entirely, since
     those two units' specific split siblings (104702/104703,
     105002-105005) have NO individual polygon rows in this snapshot at
     all (14 such post-2019-split tambons total, a known gap -- see
     geo_boundary_subdistrict's raw_centroid_lat column comment).
  2. Else, the union (shapely) of every tambon polygon the xwalk maps to
     this unit_code that DOES have its own polygon.
  3. Else, skipped (prints a warning) -- confirmed this no longer leaves
     any unit out as of the fix above (was 2/312 missing before it).
"""

import json
import os

import boto3
import pymysql
from shapely.geometry import mapping, shape
from shapely.ops import unary_union


def _connect(db):
    return pymysql.connect(
        host=os.environ["DWH_DB_HOST"], port=int(os.environ["DWH_DB_PORT"]),
        user=os.environ["DWH_DB_USER"], password=os.environ["DWH_DB_PASSWORD"],
        database=db, charset="utf8mb4", cursorclass=pymysql.cursors.Cursor,
    )


def run() -> None:
    bronze = _connect("bronze")
    gold = _connect("gold")

    with bronze.cursor() as cur:
        cur.execute("SELECT raw_adm3_pcode, raw_geometry_geojson FROM geo_boundary_polygon WHERE raw_geometry_geojson IS NOT NULL")
        poly_by_adm3 = {adm3: shape(json.loads(geom)) for adm3, geom in cur.fetchall()}

    with gold.cursor() as cur:
        cur.execute("SELECT adm3_pcode, unit_code FROM dim_tambon_unit_xwalk")
        xwalk_rows = cur.fetchall()
        cur.execute("SELECT unit_code, unit_th, province_code, amphoe_code FROM dim_area")
        area_rows = cur.fetchall()

    unit_tambons: dict[str, list[str]] = {}
    for adm3_pcode, unit_code in xwalk_rows:
        unit_tambons.setdefault(unit_code, []).append(adm3_pcode)

    features = []
    missing = []
    direct_hits = 0
    for unit_code, unit_th, province_code, amphoe_code in area_rows:
        own_polygon = poly_by_adm3.get(f"TH{unit_code}")
        if own_polygon is not None:
            merged = own_polygon
            direct_hits += 1
        else:
            adm3_codes = unit_tambons.get(unit_code, [])
            geoms = [poly_by_adm3[c] for c in adm3_codes if c in poly_by_adm3]
            if not geoms:
                missing.append(unit_code)
                continue
            merged = geoms[0] if len(geoms) == 1 else unary_union(geoms)

        features.append({
            "type": "Feature",
            "properties": {"unit_code": unit_code, "unit_th": unit_th, "province_code": province_code, "amphoe_code": amphoe_code},
            "geometry": mapping(merged),
        })

    print(f"[build_dim_area_map_geojson] built {len(features)}/{len(area_rows)} unit features "
          f"({direct_hits} via direct unit-code polygon), {len(missing)} missing: {missing}")

    fc = {"type": "FeatureCollection", "features": features}
    out_bytes = json.dumps(fc).encode("utf-8")
    print(f"[build_dim_area_map_geojson] geojson size: {len(out_bytes)} bytes")

    s3 = boto3.client(
        "s3", endpoint_url=f"http://{os.environ['LANDING_ENDPOINT']}",
        aws_access_key_id=os.environ["LANDING_ACCESS_KEY"],
        aws_secret_access_key=os.environ["LANDING_SECRET_KEY"], region_name="us-east-1",
    )
    bucket = os.environ["LANDING_BUCKET"]
    key = "maps/dim_area_units.geojson"
    s3.put_object(Bucket=bucket, Key=key, Body=out_bytes, ContentType="application/geo+json")
    print(f"[build_dim_area_map_geojson] uploaded to s3://{bucket}/{key}")


if __name__ == "__main__":
    run()
