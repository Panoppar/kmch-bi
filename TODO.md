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

Cutover step 5 (csvdyn's old uploads) was skipped: they were test data.

## Upload page: done in kmch-admin

Rebuilt as a separate app, https://github.com/Panoppar/kmch-admin (staff
username/password, one card per report, lands files only). It has its own
landing-zone login, `kmch_admin` (list the bucket, write only under
`hospital/incoming/`, no read; done 2027-01-02). Still open there:

- HTTPS: Caddy + Coraza WAF + Let's Encrypt in VM_Hardening's
  `reverse-proxy-waf` (runbook, section 10); tested in dev mode, not yet live:
  needs the server, the domains and DNS.
- Hospital SSO/AD instead of local accounts, if wanted later.
- Run the hospital pipeline on a schedule (e.g. every 15 min) so uploads show
  up without a manual run.

## Screening data

The screening app's database (screenings, satisfaction survey answers) is not
loaded into the warehouse. It runs on the same machine for demos
(kmch-screening-backend's local test stack, ports 8081/8090/3306).

## Carried over from csvdyn

- HTTPS: VM_Hardening's `reverse-proxy-waf` (Caddy + Coraza WAF + Let's
  Encrypt), one subdomain each for the screening app, API, Metabase, kmch-admin
  and Grafana (runbook, section 10). Tested on the dev PC in dev mode. To do:
  choose the five subdomains, DNS records, open 80/443, start it, then the app
  settings listed there; after a week of logs, switch the WAF from
  DetectionOnly to On.
- Monitoring: VM_Hardening's `observability` (Prometheus, Loki/Alloy,
  Grafana) runs on the dev PC. To do on the server: start it first, add the
  ufw rule for node-exporter, change the Grafana admin password.
- VM_Hardening has no GitHub remote: put it on GitHub (private) so the server
  can clone it and the runbook can link to it.
- Backups: the script and restore steps are in the runbook (section 14), not
  yet installed or tested: mysqldump of bronze/silver/gold/metabase_app and the
  screening DB, plus the landing-zone, kmch-admin and Caddy volumes, 14 days
  kept, copied off the server. The landing zone is the only copy of past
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
