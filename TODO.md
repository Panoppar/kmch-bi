# TODO

## Upload page (not moved over on purpose)

csvdyn's `data_platform/upload-web` (FastAPI page with a shared secret) was
not ported. Until it is rebuilt, staff output is put into the landing zone
with `pipeline/land_hospital_file.py` (see the runbook in docs/kmch-bi.html).
When rebuilding it:

- Upload into the landing zone under `hospital/incoming/<rule>/` with the same
  versioned names land_hospital_file.py writes (`<stem>__<YYYYMMDD>_<sha8>`).
- Keep the month field for `requires_report_month` rules (revenue by payor),
  written into the manifest as `report_month`.
- The pipeline already re-validates every file (hospital_pipeline.validate), so
  the page may check the same things for quick feedback, but it is not the
  only gate.
- Per-user login (hospital SSO/AD) and an upload audit log instead of one
  shared secret; internal network or VPN only.

## Carried over from csvdyn

- HTTPS: a reverse proxy (Caddy/nginx) with real certificates in front of
  Metabase (and the upload page, once it exists).
- Backups: mysqldump of bronze/silver/gold/metabase_app plus the landing-zone
  volume, with a retention policy. The landing zone is the only copy of past
  DOE/DDS reports and of every hospital file.
- Ward bed list (no source file yet).
- Gender in the OPD export (outpatientstatistics has no gender column).

Already solved by the clinical-dwh compose file: log size limits (3 MB x 2 per
service) and MySQL binary log retention (3 days).

## Carried over from clinical-dwh

- DIW factory download is down (HTTP 500); industrial data comes from the
  October 2026 snapshot until it recovers (switches back automatically).
- OSRM uses the public demo server (no SLA).
- ML4 cluster numbers can change between runs: refer to clusters by profile
  name.

## Found during the merge

- The public pipeline stops at Silver when DOE returns nothing
  (`transform_silver_doe_migrant_worker: pivoted 0 rows`), so one source
  outage on a cold start blocks every Gold step. Same behaviour as
  clinical-dwh.
- kmch-ml (aad0ece) connects and reads its inputs unchanged, but on the test
  machine it stopped in AUCC-R1 because there was no live DOPA population
  (`pop_ref: 0 rows`); it wrote nothing. Run it after the first real public
  run. Its crash on missing population data is in kmch-ml, not here.
- If the live warehouse still uses the `ChangeMe_...` service passwords that
  were in clinical-dwh's init SQL, change them (ALTER USER + .env).
- Public cards were checked for errors (0) but not for numbers: the cloud
  test machine could not reach DOE, DOPA, HDC, NSO or BMA, and kmch-ml did not
  finish, so 59 public cards were empty there. After the cutover, run
  `python metabase\verify_cards.py` on the real machine; only the DIW factory
  cards should stay empty.
- Hospital tables in gold hold hashed patient/visit ids at row level. Limit
  the Hospital collection to hospital staff with Metabase collection
  permissions if catchment-only viewers use this Metabase.
- `metabase/build_public_dashboards.py` is not idempotent (clinical-dwh's
  scripts create cards every run). Run it only on a Metabase without the
  public dashboards, or archive that collection first.
