# TODO

## Demo data: remove before real use

Since 2026-12-31 the KMCH machine's hospital domain holds csvdyn's mock data
(39 files), kept on purpose for demos. Before loading real files, remove:

- the 39 mock pairs under `hospital/incoming/` in the landing zone (only
  those: never wipe the landing-zone volume, it holds the public reports);
- the hospital bronze tables built from them, their `bronze.load_log` rows and
  `bronze.hospital_rejected_file`, then rebuild hospital silver/gold
  (`FORCE_FULL_REFRESH=1 ... --domain hospital`);
- kmch-admin's demo account `mock.test` (`... user.js disable mock.test`);
- the demo passwords (Metabase admin and `staff@kmch-bi.local`), which were
  shared in a chat: change them under Admin -> People, and the admin one in `.env`.

Then do cutover step 5 (rebuild from csvdyn's uploads) in docs/kmch-bi.html.

## Upload page: done in kmch-admin

Rebuilt as a separate app, https://github.com/Panoppar/kmch-admin (staff
username/password, one card per report, lands files only). Still open there:

- HTTPS in front of it before anyone uses it from another PC (it is bound to
  127.0.0.1:8091), with `COOKIE_SECURE=true`.
- A SeaweedFS identity for it with only Write and List on the bucket, instead
  of kmch-bi's `LANDING_*` account.
- Hospital SSO/AD instead of local accounts, if wanted later.
- Run the hospital pipeline on a schedule (e.g. every 15 min) so uploads show
  up without a manual run.

## Screening data

The screening app's database (screenings, satisfaction survey answers) is not
loaded into the warehouse. It runs on the same machine for demos
(kmch-screening-backend's local test stack, ports 8081/8090/3306).

## Carried over from csvdyn

- HTTPS: a reverse proxy (Caddy/nginx) with real certificates in front of
  Metabase and kmch-admin.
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
- kmch-ml (aad0ece) runs unchanged against kmch-bi (checked on the KMCH machine).
  It needs a public run that loaded DOPA first: without population it stops
  in AUCC-R1 and writes nothing.
- If the live warehouse still uses the `ChangeMe_...` service passwords that
  were in clinical-dwh's init SQL, change them (ALTER USER + .env).
- Cards on the KMCH machine: 225 runs, 0 errors; only the 5 DIW factory
  cards are empty until DIW recovers.
- Hospital tables in gold hold hashed patient/visit ids at row level. Limit
  the Hospital collection to hospital staff with Metabase collection
  permissions if catchment-only viewers use this Metabase.
- `metabase/build_public_dashboards.py` is not idempotent (clinical-dwh's
  scripts create cards every run). Run it only on a Metabase without the
  public dashboards, or archive that collection first.
