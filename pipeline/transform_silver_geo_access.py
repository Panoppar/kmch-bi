"""Silver transform for bronze.geo_travel_matrix. Casts duration/distance
to DECIMAL; trims text.

OSM facility discovery (the old run_facility()) was removed entirely
2026-11-19 -- Overpass's public instance never recovered from being
blocked (see sql/bronze/12's header note). KMCH's own fixed destination
never depended on it, so travel_matrix is unaffected."""

import os

import pymysql


def _connect(database):
    return pymysql.connect(
        host=os.environ["DWH_DB_HOST"], port=int(os.environ["DWH_DB_PORT"]),
        user=os.environ["DWH_DB_USER"], password=os.environ["DWH_DB_PASSWORD"],
        database=database, charset="utf8mb4", cursorclass=pymysql.cursors.Cursor,
        connect_timeout=10,
    )


def _to_decimal(s):
    if s is None or s == "":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def run_travel_matrix() -> None:
    read_conn = _connect("bronze")
    write_conn = _connect("silver")

    with read_conn.cursor() as rcur:
        rcur.execute(
            "SELECT raw_source_unit_code, raw_destination_id, raw_duration_s, raw_distance_m, "
            "raw_source_snap_m, raw_destination_snap_m FROM geo_travel_matrix"
        )
        rows = []
        for unit_code, dest_id, duration, distance, src_snap, dest_snap in rcur:
            if not unit_code or not dest_id:
                continue
            rows.append((unit_code, dest_id, _to_decimal(duration), _to_decimal(distance),
                         _to_decimal(src_snap), _to_decimal(dest_snap)))
    with write_conn.cursor() as wcur:
        wcur.executemany(
            "INSERT INTO geo_travel_matrix (source_unit_code, destination_id, duration_s, distance_m, "
            "source_snap_m, destination_snap_m) VALUES (%s,%s,%s,%s,%s,%s)",
            rows,
        )
    write_conn.commit()
    print(f"[silver_geo_access] geo_travel_matrix: loaded {len(rows)} rows")
    read_conn.close()
    write_conn.close()


def run() -> None:
    run_travel_matrix()


if __name__ == "__main__":
    run()
