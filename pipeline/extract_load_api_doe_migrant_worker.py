"""Loads bronze.doe_migrant_worker_monthly from every DOE PDF landed by
ingest_api_doe_migrant_worker.py (one row set per report month -- see
module-level HISTORY note below). Walks every table in each report's
"คงเหลือ" (remaining-permits) section -- stops once the "ได้รับอนุญาตทำงาน
ใหม่" (newly-permitted) section begins, confirmed live to start right
after the remaining-permits section's own table numbering resets to 1
again with a different title. Any table that has no matching area rows
(e.g. table 3's by-business-sector breakdown) is silently skipped -- this
makes the extraction robust to next month's exact table count/order
changing, since nothing here is hardcoded to a specific table number.

PROVINCE SCOPE (added 2026-11-04): this report is explicitly nationwide
("...ทั่วราชอาณาจักร") -- every table carries a "ปริมณฑล" (greater-Bangkok)
section with its own "สำนักงานจัดหางานจังหวัด<province>" row per province,
confirmed live to include both Samut Prakan and Chachoengsao (this
project's other 2 catchment provinces) with the exact same มาตรา-category
column structure as Bangkok's own 10 zones. Only those 2 are captured
here (PROVINCE_LABELS below) -- every other province's row is left
unextracted, this isn't a general nationwide ingest.

HISTORY (added 2026-11-04): processes every PDF currently landed (see
ingest_api_doe_migrant_worker.py's own history-window note for why that's
a ~20-month rolling window, not the 10 years this project would otherwise
target -- a real limit of what DOE's own listing page publishes, not a
scope cut made here).
"""

import hashlib
import io
import multiprocessing
import os
import re
from datetime import datetime, timezone

import pdfplumber
import pymysql

import incremental
import landing_store

# Parsing each landed PDF via pdfplumber is pure-CPU, single-threaded work
# (confirmed live: this step pegs one core at ~100% for 15-20+ minutes
# across 24 PDFs when run sequentially) -- no live external network call
# per PDF (landing_store.read_bytes reads from the LOCAL SeaweedFS landing
# zone, not doe.go.th), so unlike ingest_api_hdc.py's deliberately
# throttled live-API crawl, there is no external-courtesy reason to keep
# this sequential.
#
# EXTRACT_POOL_SIZE=4 was tried first and crashed the whole Docker Desktop
# VM (WSL2 VM capped at 7.42GiB total, shared by every container -- 4
# concurrent workers could demand 8-12GB+, more than the VM had; confirmed
# live, the daemon itself went down). That RAM ceiling is no longer the
# binding constraint: each worker's per-page parsing state is now released
# via page.flush_cache() (see the per-page loop below) instead of
# accumulating for the whole document, which dropped a real measured run
# from 6.13-6.24GB peak to ~700MB (confirmed live 2026-12-24) -- pool=4
# would likely be RAM-safe again today.
#
# EXTRACT_POOL_SIZE stays at 2 anyway: this warehouse's deliberately
# provisioned CPU budget is 2 vCPU (see docker-compose.yml's elt-runner
# cpus limit), and this extraction is confirmed pure-CPU, single-threaded,
# no-I/O-wait work -- one worker per physical core is the actual ceiling
# for throughput here. A 3rd+ worker on a 2-core box would only add
# context-switching overhead for zero additional parallelism, not go
# faster. If the provisioned vCPU budget is ever raised, raise this to
# match it (not higher), and re-check RAM headroom isn't the new limit.
EXTRACT_POOL_SIZE = 2

BATCH_SIZE = 2000
_ZONE_LABEL_PREFIX = "สำนักงานจัดหางานกรุงเทพมหานครพื้นที่"
_PROVINCE_OFFICE_PREFIX = "สำนักงานจัดหางานจังหวัด"
# Only this project's other 2 catchment provinces -- not a general
# nationwide capture, see module docstring's PROVINCE SCOPE note.
PROVINCE_LABELS = {"สมุทรปราการ", "ฉะเชิงเทรา"}
# Tolerates up to 6 junk characters between "ตารางท" and the number: older
# reports (2567-09 .. 2568-11) extract "ตารางที่" as e.g. "ตารางท� ี1" or
# "ตารางท ี� 2" (U+FFFD replacement chars plus misplaced marks/spaces),
# which the strict "ตารางที่\s*" form never matched -- the reason those 15
# reports produced 0 rows. Newer reports' clean "ตารางที่ 1" still matches.
TABLE_HEADER_RE = re.compile(r"ตารางท[^\d\n]{0,6}?(\d+)\s*(.+)")
# Confirmed live: the cover-page title string doe.go.th shows on its listing
# page ("สถิติการทำงานของคนต่างด้าวประจำเดือน...") does not actually appear
# verbatim inside the PDF body -- the PDF instead stamps every table page
# with "ข้อมูล ณ เดือน <month> <year(BE)>", which is what we key off of.
# Month captured up to the year (not \S+): older reports split month names
# with stray spaces ("กมุ ภาพนั ธ์"), which \S+ truncated to a fragment.
REPORT_DATE_RE = re.compile(r"เดือน\s*([^\d\n]+?)\s*(\d{4})")
_THAI_MONTH_NAMES = ["มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน",
                     "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม"]
_KEY_PERIOD_RE = re.compile(r"/(\d{4})_(\d{2})__")
BKK_TOTAL_ZONE = "กรุงเทพมหานคร"
SEX_LABELS = {"รวม", "ชาย", "หญิง"}

# This PDF's embedded Thai font subsets reassign combining vowels/tone marks
# to Private Use Area codepoints, inconsistently per subset (confirmed live:
# mai ek alone shows up as both U+F70A and U+F705 in different tables of the
# same file). Stripping every combining mark -- real Unicode range (U+0E31,
# U+0E34-U+0E3A, U+0E47-U+0E4E) or PUA (U+F700-U+F7FF) -- from both sides
# before substring-matching sidesteps needing an exact per-codepoint table,
# and is safe here because none of the words being matched differ only by a
# combining mark.
_THAI_MARK_RE = re.compile("[ัิ-ฺ็-๎-]")


def _strip_marks(s: str) -> str:
    # Separately (not a font bug): this PDF spells SARA AM using the legacy
    # decomposed form NIKHAHIT+SARA AA instead of the precomposed U+0E33
    # used in ordinary typed Thai -- confirmed live ("thamngan" always
    # extracts with the decomposed vowel). Decomposing it the same way in
    # our own literals before stripping marks puts both sides on equal
    # footing (the nikhahit then strips out like any other mark).
    s = (s or "").replace("ำ", "ํา")
    return _THAI_MARK_RE.sub("", s)


def _norm(s: str) -> str:
    """_strip_marks plus U+FFFD and all whitespace removed -- older reports'
    text layer replaces some marks with U+FFFD and inserts spaces mid-word
    ("พืน� ท �ี1"), so label matching has to ignore both."""
    return re.sub(r"\s+", "", _strip_marks(s).replace("\ufffd", ""))


def _strip_continuation_suffix(title: str) -> str:
    """A multi-page table's continuation pages repeat the same title with a
    trailing "(ต่อ)" ("continued") -- confirmed live that it's appended to
    the FULL title (e.g. "...ทั่วราชอาณาจักร (ต่อ)"), not a bare "(ต่อ)" on
    its own, so a prefix/equality check against the whole title can't
    detect it; a suffix-window search independent of exact length handles
    this PDF's per-subset PUA re-encoding of "่" the same way _strip_marks
    does elsewhere."""
    target = _strip_marks("(ต่อ)")
    t = (title or "").rstrip()
    for n in range(4, 8):
        if len(t) < n:
            break
        if _strip_marks(t[-n:]) == target:
            return t[:-n].rstrip()
    return t


# ZONE_RE/PROVINCE_RE are built from already-mark-stripped literals so
# matching can compare like-for-like against zone_label after it too goes
# through _strip_marks (see the .match calls below) -- the raw literals
# above use composed "ำ", but this PDF's text layer always extracts the
# decomposed form, so a direct match against the raw literal silently
# matches nothing.
# Matched against _norm(label) (no whitespace). The province-office prefix is
# optional: newer reports label the row "สำนักงานจัดหางานจังหวัดสมุทรปราการ",
# older ones just "สมุทรปราการ".
ZONE_RE = re.compile(_norm(_ZONE_LABEL_PREFIX) + r"(\d+)$")
PROVINCE_RE = re.compile(
    r"^(?:" + _norm(_PROVINCE_OFFICE_PREFIX) + r")?(" + "|".join(_norm(p) for p in PROVINCE_LABELS) + r")$"
)
_SEX_BY_NORM = {_norm(x): x for x in SEX_LABELS}
_TITLE_ROW_MARKERS = (_norm("ตาราง"), _norm("จำแนก"))


def _connect():
    return pymysql.connect(
        host=os.environ["DWH_DB_HOST"], port=int(os.environ["DWH_DB_PORT"]),
        user=os.environ["DWH_DB_USER"], password=os.environ["DWH_DB_PASSWORD"],
        database="bronze", charset="utf8mb4", cursorclass=pymysql.cursors.Cursor,
        connect_timeout=10,
    )


# No single category/zone/sex cell in this report plausibly exceeds this --
# the largest real figure seen live is the nationwide grand total column
# (~4.2 million, itself excluded upstream) -- confirmed live a value this
# large (one cell: 2,810,251,410) is a pdfplumber column-extraction glitch
# on a specific province row/table combination, not a real count.
_MAX_PLAUSIBLE_VALUE = 10_000_000


def _clean_number(s: str) -> str | None:
    """Strips thousands-commas AND any stray internal whitespace -- confirmed
    live that pdfplumber occasionally splits one number across two text
    fragments on this PDF's narrower columns (e.g. "3 9,405" -> "39405"),
    never a legitimate feature of these comma-grouped figures. -> None (not
    "0") for a value outside _MAX_PLAUSIBLE_VALUE, so the caller can skip
    the cell and warn rather than silently writing 0 or a huge garbage
    number into a real worker-count column."""
    s = (s or "").strip()
    if s in ("", "-"):
        return "0"
    cleaned = re.sub(r"\s+", "", s).replace(",", "")
    try:
        if abs(int(cleaned)) > _MAX_PLAUSIBLE_VALUE:
            return None
    except ValueError:
        return None
    return cleaned


def _is_sex_row(row: list) -> bool:
    non_null = [_norm(c) for c in row[1:] if c and c.strip()]
    return len(non_null) >= 2 and all(c in _SEX_BY_NORM for c in non_null)


def _find_header(rows: list[list]) -> tuple[int, int] | None:
    """-> (first_group_row_idx, sex_row_idx), or None if this table isn't
    zone/group/sex-shaped. Newer reports: 1 group row then the sex row.
    Older reports: a parent row (e.g. "มาตรา 59") and a sub-group row
    (e.g. "นำเข้าตาม MOU") above the sex row, and the first page of a
    table also embeds the title/subtitle as leading rows -- skipped."""
    start = 0
    while start < len(rows) and rows[start] and rows[start][0] and \
            any(m in _norm(rows[start][0]) for m in _TITLE_ROW_MARKERS):
        start += 1
    for i in range(start + 1, min(start + 4, len(rows))):
        if _is_sex_row(rows[i]):
            return start, i
    return None


def _build_column_map(group_rows: list[list], sex_row: list) -> list[tuple[str, str]]:
    """-> [(group_label, sex_label), ...] aligned 1:1 with every data column
    after the first (zone-label) column. Each group row's merged cells come
    through as None and are carried forward, but a lower level's carry
    resets wherever a higher level starts a new group, so a sub-label never
    leaks into the next parent's columns. Levels are joined with a space
    ("มาตรา 59" + "นำเข้าตาม MOU")."""
    n = len(sex_row) - 1
    levels: list[list] = []
    for gi, grow in enumerate(group_rows):
        cells = list(grow[1:]) + [None] * max(0, n - (len(grow) - 1))
        out, last = [], None
        for ci in range(n):
            parent_starts = any(levels[pi][ci][1] for pi in range(gi))
            cell = cells[ci].strip().replace("\n", " ") if cells[ci] and cells[ci].strip() else None
            if cell:
                last = cell
            elif parent_starts:
                last = None
            out.append((last, bool(cell)))
        levels.append(out)
    groups = []
    for ci in range(n):
        parts = [levels[li][ci][0] for li in range(len(levels)) if levels[li][ci][0]]
        groups.append(" ".join(dict.fromkeys(parts)) or None)
    sexes = [_SEX_BY_NORM.get(_norm(c)) if c else None for c in sex_row[1:]]
    return list(zip(groups, sexes))


def _extract_pdf(key: str, batch_id: str) -> tuple[list[tuple], list[str]]:
    """-> (bronze row tuples, log lines) for one landed PDF.

    Returns log lines instead of printing directly (and takes no DB/shared
    state) so this can run under multiprocessing.Pool.starmap in run() --
    each worker process reads its own PDF independently via its own fresh
    landing_store S3 client (landing_store._client() builds a new one per
    call, never shared/cached, so this is fork-safe with zero changes
    needed there). The main process prints each result's log lines in
    sorted-key order after the pool returns (Pool.starmap preserves input
    order in its results even though workers finish out of order), so the
    log reads identically to the old sequential version -- parallelism is
    invisible in the output, only in the wall-clock time."""
    log_lines = []
    content = landing_store.read_bytes(key)
    file_hash = hashlib.sha256(content).hexdigest()

    rows_out = []
    report_title = None
    current_table_num, current_table_title = None, None
    max_table_num_seen = 0
    stopped = False
    seen: set[tuple] = set()

    with pdfplumber.open(io.BytesIO(content)) as pdf:
        for page in pdf.pages:
            if stopped:
                break
            # pdfplumber caches every parsed structure (chars, lines, tables)
            # on each Page object for the life of the `with` block above --
            # across a 20-30 page report, with pool=2 processing 2 PDFs at
            # once, this is what drove elt-runner to a measured 6+GB peak
            # (confirmed live 2026-12-24). flush_cache() in the finally below
            # releases this page's parsed data immediately after use instead
            # of holding every page's cache until the whole PDF closes --
            # covers every early-exit `continue` below too, not just the
            # normal fall-through case.
            try:
                text = page.extract_text() or ""
                if report_title is None:
                    date_m = REPORT_DATE_RE.search(text)
                    if date_m:
                        report_title = f"เดือน {date_m.group(1)} {date_m.group(2)}"

                tables = page.extract_tables()
                # Header state only advances on pages that carry a table: the
                # table-of-contents pages (no tables) list "ตารางที่ 1..18",
                # which would otherwise trip the section-reset stop below
                # before the first real table is ever read -- now that the
                # tolerant TABLE_HEADER_RE can match older reports' TOC text.
                m = TABLE_HEADER_RE.search(text) if tables else None
                if m:
                    table_num = m.group(1)
                    raw_title = m.group(2).strip()
                    # The "คงเหลือ" (remaining-permits) section numbers its tables
                    # 1..20 contiguously; the following "ได้รับอนุญาตทำงานใหม่"
                    # (newly-permitted) section restarts at 1. Table 1 itself is
                    # a dual overview that cycles between both framings on pages
                    # 10-12 (before 2..20 even start), so a number *reset* -- not
                    # a title-text match -- is the only boundary signal immune to
                    # that overview and to this PDF's font-level Thai mangling.
                    if table_num == "1" and max_table_num_seen > 1:
                        stopped = True
                        break
                    # A multi-page table's continuation pages repeat the same
                    # "ตารางที่ N" header with a trailing "(ต่อ)" ("continued")
                    # appended to the title -- confirmed live (table 2 spans
                    # pages 15 and 17). Strip it so downstream Silver parsing
                    # doesn't misread the suffix as a real category name (it's
                    # parenthesized, just like "(มาตรา 59 MOU)" is).
                    current_table_title = _strip_continuation_suffix(raw_title)
                    current_table_num = table_num
                    try:
                        max_table_num_seen = max(max_table_num_seen, int(table_num))
                    except ValueError:
                        pass

                if not tables:
                    continue
                table = tables[0]
                header = _find_header(table)
                if header is None:
                    continue  # this page's table isn't zone/group/sex-shaped (e.g. by-business-sector)
                group_start, sex_idx = header

                col_map = _build_column_map(table[group_start:sex_idx], table[sex_idx])
                for row in table[sex_idx + 1:]:
                    if not row or not row[0]:
                        continue
                    zone_label = row[0].strip().replace("\n", "")
                    normed_label = _norm(zone_label)
                    is_area = (
                        ZONE_RE.match(normed_label) or PROVINCE_RE.match(normed_label)
                        or normed_label == _norm(BKK_TOTAL_ZONE)
                    )
                    if not is_area:
                        continue
                    for col_idx, (group_label, sex_label) in enumerate(col_map, start=1):
                        if col_idx >= len(row) or group_label is None or sex_label is None:
                            continue
                        dedupe_key = (current_table_num, normed_label, group_label, sex_label)
                        if dedupe_key in seen:
                            continue
                        seen.add(dedupe_key)
                        value = row[col_idx]
                        if value is None:
                            continue
                        cleaned = _clean_number(value)
                        if cleaned is None:
                            log_lines.append(f"[extract_load_api_doe_migrant_worker] {key}: WARNING: implausible value "
                                              f"{value!r} for zone={zone_label!r} group={group_label!r} sex={sex_label!r} "
                                              f"(table {current_table_num}), skipping this cell")
                            continue
                        rows_out.append((
                            "doe_migrant_worker", key, len(rows_out) + 1, file_hash, batch_id, "DOE_MIGRANT_WORKER",
                            report_title, current_table_num, current_table_title, zone_label, group_label, sex_label,
                            cleaned,
                        ))
            finally:
                page.flush_cache()

    key_period = _KEY_PERIOD_RE.search(key)
    if report_title is None and key_period:
        # The landing-zone object name carries the report's own BE year/month
        # (set by ingest from DOE's listing page) -- a reliable fallback when
        # the body text's date stamp is too mangled to parse.
        report_title = f"เดือน {_THAI_MONTH_NAMES[int(key_period.group(2)) - 1]} {key_period.group(1)}"
    # Rows read before the date stamp was first seen carry None -- stamp them all.
    rows_out = [r[:6] + (report_title,) + r[7:] for r in rows_out]

    if not rows_out:
        # Older reports in the history window can use a layout this
        # extraction doesn't recognize at all (confirmed live: the oldest
        # available report, 2567-06, yields 0 rows -- a real source-side
        # format difference, not a bug in a specific row's data). Warn and
        # skip that one report rather than losing every other month over
        # it -- see run()'s own "zero PDFs succeeded" check for the actual
        # hard-failure condition.
        log_lines.append(f"[extract_load_api_doe_migrant_worker] {key}: WARNING: extracted 0 rows -- "
                          f"this report's PDF layout may differ from newer ones, skipping it")
        return [], log_lines
    log_lines.append(f"[extract_load_api_doe_migrant_worker] {key}: {len(rows_out)} rows (report: {report_title!r})")
    return rows_out, log_lines


def run() -> None:
    keys = landing_store.list_prefix("doe_migrant_worker")
    if not keys:
        print("[extract_load_api_doe_migrant_worker] no landed objects found, skipping "
              "(run ingest_api_doe_migrant_worker first)")
        return

    loaded_at = datetime.now(timezone.utc)
    batch_id = f"doe_migrant_worker_load_{loaded_at:%Y%m%dT%H%M%S}"

    conn = _connect()
    sorted_keys = sorted(incremental.pending_keys(conn, "doe_migrant_worker_monthly", keys))
    if not sorted_keys:
        conn.close()
        print(f"[extract_load_api_doe_migrant_worker] doe_migrant_worker_monthly: all {len(keys)} report(s) "
              f"already loaded, skipped")
        return
    all_rows: list[tuple] = []
    n_ok = 0
    # starmap preserves input order in its results list even though the
    # pool's workers finish out of order -- so printing results in this
    # same order after the pool returns reproduces the old sequential
    # version's log output exactly, just computed in parallel.
    with multiprocessing.Pool(processes=EXTRACT_POOL_SIZE) as pool:
        results = pool.starmap(_extract_pdf, [(key, batch_id) for key in sorted_keys])
    rows_by_key = {key: rows for key, (rows, _) in zip(sorted_keys, results)}
    for rows, log_lines in results:
        for line in log_lines:
            print(line)
        if rows:
            n_ok += 1
        all_rows.extend(rows)

    if n_ok == 0:
        raise RuntimeError("extract_load_api_doe_migrant_worker: every landed PDF extracted 0 rows -- "
                            "PDF layout may have changed, check manually before trusting this run")

    insert_sql = (
        "INSERT INTO doe_migrant_worker_monthly "
        "(source_folder, source_file_name, source_row_number, file_hash, ingestion_batch_id, source_system, "
        "raw_report_title, raw_table_number, raw_table_title, raw_zone_label, raw_group_label, raw_sex_label, raw_value) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
    )
    n = 0
    with conn.cursor() as cur:
        # Per report: replace an older version's rows, insert, log -- a
        # 0-row report is logged too, so it isn't re-parsed (the slow part)
        # on every run until a new version of it lands.
        for key, rows in rows_by_key.items():
            incremental.replace_stem(cur, "doe_migrant_worker_monthly", key)
            for i in range(0, len(rows), BATCH_SIZE):
                cur.executemany(insert_sql, rows[i:i + BATCH_SIZE])
            incremental.log_load(cur, "doe_migrant_worker_monthly", key, None, len(rows))
            n += len(rows)
    conn.commit()
    conn.close()
    print(f"[extract_load_api_doe_migrant_worker] doe_migrant_worker_monthly: loaded {n} rows "
          f"from {n_ok}/{len(sorted_keys)} new report(s) ({len(sorted_keys) - n_ok} gave 0 rows; "
          f"{len(keys) - len(sorted_keys)} unchanged report(s) skipped)")


if __name__ == "__main__":
    run()
