"""Shared incremental-load helpers (migrated 2026-12-30: the whole warehouse
is now incremental, not only the 6 live-API Silver/Gold paths from
2026-11-03).

Three mechanisms, one per layer:

1. BRONZE -- file-level. bronze.load_log records every landing-zone object
   each Bronze table has loaded. A loader asks pending_keys() which of its
   candidate objects are new, and for each new one calls replace_stem()
   (removes the rows an OLDER version of the same landing-zone stem put
   there) before inserting, then log_load(). Bronze therefore holds exactly
   the newest version of every landed file -- the landing zone keeps the
   history -- and a rerun with no new files touches nothing.

2. SILVER/GOLD -- row-level. Steps that compute a whole table from their
   inputs write into a staging copy (staged()) and sync it into the real
   table by natural key: insert new keys, update rows whose values changed,
   delete keys that disappeared (optionally only within a scope). Unchanged
   rows are not rewritten, and surrogate keys (area_key, zone_key, ...) of
   existing rows never change.

3. GATING. Each derived step has a signature of its inputs (the newest
   bronze.load_log id of its upstream Bronze tables, plus anything else it
   reads, e.g. the latest ML run). should_run() compares it with the value
   stored in gold.pipeline_metadata and the step is skipped when nothing
   upstream changed; mark_done() stores it after the step succeeds.
"""

from __future__ import annotations

import contextlib
import hashlib
import os

import pymysql


def connect(database: str):
    return pymysql.connect(
        host=os.environ["DWH_DB_HOST"], port=int(os.environ["DWH_DB_PORT"]),
        user=os.environ["DWH_DB_USER"], password=os.environ["DWH_DB_PASSWORD"],
        database=database, charset="utf8mb4", cursorclass=pymysql.cursors.Cursor,
        connect_timeout=10, autocommit=False,
    )


# ---------------------------------------------------------------- Bronze ---

def stem_of(key: str) -> str:
    """'hdc/data_x_2570_06__20261218_ab12cd34.json' -> 'hdc/data_x_2570_06'."""
    return key.rsplit("__", 1)[0]


def pending_keys(conn, table: str, keys: list[str]) -> list[str]:
    """Candidate landing-zone keys this Bronze table has not loaded yet."""
    with conn.cursor() as cur:
        cur.execute("SELECT source_key FROM bronze.load_log WHERE table_name = %s", (table,))
        done = {k for (k,) in cur.fetchall()}
    return [k for k in keys if k not in done]


def replace_stem(cur, table: str, key: str, stem_fn=stem_of) -> int:
    """Delete rows an older version of key's stem loaded into bronze.<table>.
    stem_fn lets a source whose 'file' identity isn't the landing stem
    (e.g. one row-set per year) group differently. -> rows deleted."""
    stem = stem_fn(key)
    cur.execute(f"SELECT DISTINCT source_file_name FROM bronze.`{table}`")
    old = [k for (k,) in cur.fetchall() if k and k != key and stem_fn(k) == stem]
    deleted = 0
    for k in old:
        deleted += cur.execute(f"DELETE FROM bronze.`{table}` WHERE source_file_name = %s", (k,))
    return deleted


def log_load(cur, table: str, key: str, file_hash: str | None, row_count: int) -> None:
    cur.execute(
        "INSERT INTO bronze.load_log (table_name, source_key, file_hash, row_count) VALUES (%s,%s,%s,%s) "
        "ON DUPLICATE KEY UPDATE file_hash = VALUES(file_hash), row_count = VALUES(row_count), loaded_at = NOW()",
        (table, key, file_hash, row_count),
    )


# ----------------------------------------------------------- Silver/Gold ---

def _columns(cur, schema: str, table: str) -> list[tuple[str, str]]:
    cur.execute(
        "SELECT column_name, extra FROM information_schema.columns "
        "WHERE table_schema = %s AND table_name = %s ORDER BY ordinal_position", (schema, table))
    return [(c, e or "") for c, e in cur.fetchall()]


# Audit columns: set when a row is written, so they always "differ" -- never
# used to decide whether a row changed, never overwritten on update.
AUDIT_COLUMNS = {"built_at", "loaded_at", "created_at", "processed_at", "ingested_at", "transformed_at",
                 "ingestion_batch_id", "updated_at"}


def sync_table(conn, schema: str, table: str, stage: str, key_cols: list[str],
               scope_sql: str | None = None, keep_cols: set[str] = frozenset(),
               delete_missing: bool = True) -> tuple[int, int, int]:
    """Make schema.table match schema.stage on key_cols. Auto-increment
    columns are never copied (existing rows keep their surrogate key; new
    rows get the next one). keep_cols are never overwritten on update.
    scope_sql (a WHERE fragment on alias t) limits which target rows may be
    deleted, for steps that rebuild only part of a table.
    -> (inserted, updated, deleted)."""
    with conn.cursor() as cur:
        cols = [c for c, extra in _columns(cur, schema, table) if "auto_increment" not in extra.lower()]
        on = " AND ".join(f"t.`{k}` <=> s.`{k}`" for k in key_cols)
        compare = [c for c in cols if c not in key_cols and c not in AUDIT_COLUMNS and c not in keep_cols]
        updated = 0
        if compare:
            diff = " OR ".join(f"NOT (t.`{c}` <=> s.`{c}`)" for c in compare)
            sets = ", ".join(f"t.`{c}` = s.`{c}`" for c in compare)
            updated = cur.execute(
                f"UPDATE `{schema}`.`{table}` t JOIN `{schema}`.`{stage}` s ON {on} SET {sets} WHERE {diff}")
        col_list = ", ".join(f"`{c}`" for c in cols)
        inserted = cur.execute(
            f"INSERT INTO `{schema}`.`{table}` ({col_list}) SELECT {', '.join(f's.`{c}`' for c in cols)} "
            f"FROM `{schema}`.`{stage}` s WHERE NOT EXISTS (SELECT 1 FROM `{schema}`.`{table}` t WHERE {on})")
        deleted = 0
        if delete_missing:
            scope = f" AND ({scope_sql})" if scope_sql else ""
            deleted = cur.execute(
                f"DELETE t FROM `{schema}`.`{table}` t WHERE NOT EXISTS "
                f"(SELECT 1 FROM `{schema}`.`{stage}` s WHERE {on}){scope}")
    conn.commit()
    return inserted, updated, deleted


@contextlib.contextmanager
def staged(conn, schema: str, table: str, key_cols: list[str], label: str | None = None, **sync_kwargs):
    """with staged(conn, 'gold', 'dim_x', ['code']) as stage:
           cur.executemany(f"INSERT INTO {stage} ...", rows)
    Yields the staging table's name (empty copy of the target, same columns
    and indexes, no foreign keys); on success syncs it into the target and
    prints the delta. The stage is dropped either way."""
    stage = f"{table}__stage"
    with conn.cursor() as cur:
        cur.execute(f"DROP TABLE IF EXISTS `{schema}`.`{stage}`")
        cur.execute(f"CREATE TABLE `{schema}`.`{stage}` LIKE `{schema}`.`{table}`")
    try:
        yield f"`{schema}`.`{stage}`"
        conn.commit()
        ins, upd, dele = sync_table(conn, schema, table, stage, key_cols, **sync_kwargs)
        print(f"[incremental] {schema}.{table}: +{ins} inserted, ~{upd} updated, -{dele} deleted"
              + (f" ({label})" if label else ""))
    finally:
        with conn.cursor() as cur:
            cur.execute(f"DROP TABLE IF EXISTS `{schema}`.`{stage}`")
        conn.commit()


def prune_superseded(conn, table: str, current_hashes: set[str]) -> int:
    """For the row-hash Silver transforms: delete silver.<table> rows whose
    row_hash no longer comes out of any current Bronze row -- i.e. rows from
    a file version that a newer version replaced (a changed HDC value, a
    factory gone from DIW's registry). Without this, those tables only ever
    appended, keeping stale values next to current ones. No-op if Bronze
    produced nothing (never empty Silver because a source was down)."""
    if not current_hashes:
        return 0
    with conn.cursor() as cur:
        cur.execute("DROP TEMPORARY TABLE IF EXISTS _current_hash")
        cur.execute("CREATE TEMPORARY TABLE _current_hash (h VARCHAR(16) PRIMARY KEY) ENGINE=InnoDB")
        hashes = list(current_hashes)
        for i in range(0, len(hashes), 5000):
            cur.executemany("INSERT IGNORE INTO _current_hash VALUES (%s)", [(h,) for h in hashes[i:i + 5000]])
        deleted = cur.execute(
            f"DELETE t FROM `{table}` t LEFT JOIN _current_hash c ON c.h = t.row_hash "
            f"WHERE c.h IS NULL AND t.row_hash IS NOT NULL")
        cur.execute("DROP TEMPORARY TABLE _current_hash")
    conn.commit()
    if deleted:
        print(f"[incremental] silver.{table}: -{deleted} superseded row(s) pruned")
    return deleted


@contextlib.contextmanager
def swapped(schema: str, specs: dict[str, list[str]], label: str | None = None, **sync_kwargs):
    """Run a whole-table builder unchanged, but make it incremental:

        with swapped('silver', {'geo_travel_matrix': ['source_unit_code', 'destination_id']}):
            transform.run()          # still does INSERT INTO geo_travel_matrix ...

    Each table is swapped (RENAME, atomic) with an empty staging copy for
    the duration, so the builder writes the full new result into the stage.
    Afterwards the real table is swapped back and synced from the stage by
    natural key (see sync_table). Foreign keys that reference the table
    follow the rename, so they stay valid. Only for tables whose own
    surrogate id is not read back by the builder itself."""
    conn = connect(schema)
    names = list(specs)
    try:
        with conn.cursor() as cur:
            # fail fast instead of waiting (default: 1 year) if another
            # session still holds a metadata lock on one of these tables
            cur.execute("SET SESSION lock_wait_timeout = 60")
            for t in names:
                cur.execute(f"DROP TABLE IF EXISTS `{t}__stage`")
                cur.execute(f"CREATE TABLE `{t}__stage` LIKE `{t}`")
            cur.execute("RENAME TABLE " + ", ".join(f"`{t}` TO `{t}__keep`, `{t}__stage` TO `{t}`" for t in names))
        try:
            yield
        finally:
            with conn.cursor() as cur:
                cur.execute("RENAME TABLE " + ", ".join(f"`{t}` TO `{t}__stage`, `{t}__keep` TO `{t}`" for t in names))
        for t in names:
            ins, upd, dele = sync_table(conn, schema, t, f"{t}__stage", specs[t], **sync_kwargs)
            print(f"[incremental] {schema}.{t}: +{ins} inserted, ~{upd} updated, -{dele} deleted"
                  + (f" ({label})" if label else ""))
    finally:
        with conn.cursor() as cur:
            for t in names:
                cur.execute(f"DROP TABLE IF EXISTS `{t}__stage`")
        conn.commit()
        conn.close()


# ---------------------------------------------------------------- Gating ---

def signature(conn, bronze_tables: list[str] = (), extra_sql: list[str] = ()) -> str:
    """Fingerprint of a step's inputs: the newest load_log id per upstream
    Bronze table, plus the scalar result of each extra_sql query."""
    parts = []
    with conn.cursor() as cur:
        for t in sorted(bronze_tables):
            cur.execute("SELECT COALESCE(MAX(load_id), 0) FROM bronze.load_log WHERE table_name = %s", (t,))
            parts.append(f"{t}={cur.fetchone()[0]}")
        for q in extra_sql:
            cur.execute(q)
            parts.append(f"{q}={cur.fetchone()[0]}")
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:24]


def should_run(conn, step: str, sig: str) -> bool:
    if os.environ.get("FORCE_FULL_REFRESH") == "1":
        return True
    with conn.cursor() as cur:
        cur.execute("SELECT last_batch_id FROM gold.pipeline_metadata WHERE target_table = %s", (f"step:{step}",))
        row = cur.fetchone()
    if row and row[0] == sig:
        print(f"[incremental] {step}: inputs unchanged, skipped")
        return False
    return True


def mark_done(conn, step: str, sig: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO gold.pipeline_metadata (target_table, last_batch_id, last_processed_at) VALUES (%s,%s,NOW()) "
            "ON DUPLICATE KEY UPDATE last_batch_id = VALUES(last_batch_id), last_processed_at = NOW()",
            (f"step:{step}", sig))
    conn.commit()


def gated(step: str, fn, bronze_tables: list[str] = (), extra_sql: list[str] = ()) -> None:
    """Run fn() only if step's inputs changed since its last success."""
    conn = connect("gold")
    try:
        sig = signature(conn, bronze_tables, extra_sql)
        if not should_run(conn, step, sig):
            return
        fn()
        mark_done(conn, step, sig)
    finally:
        conn.close()
