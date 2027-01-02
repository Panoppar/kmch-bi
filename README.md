# kmch-bi

<!-- kmch-stack:start -->
> Part of the **KMCH stack**. How the repos fit together: [stack overview](https://github.com/Panoppar/kmch-bi/blob/main/docs/stack.md). Related repos are listed at the end of this page.
<!-- kmch-stack:end -->

One Docker-based, incremental Bronze → Silver → Gold warehouse with Metabase,
merged from two projects:

| Domain | From | What |
|---|---|---|
| public | [clinical-dwh](https://github.com/Panoppar/clinical-dwh) @ 4fedc6c | Thai government data for KMCH catchment planning; feeds kmch-ml |
| hospital | [csvdyn](https://github.com/Panoppar/csvdyn) (submodule) | de-identified hospital reports (csvdyn desktop app output) |

Hospital files reach the landing zone through the staff upload page,
[kmch-admin](https://github.com/Panoppar/kmch-admin), a separate app.

csvdyn is a git submodule (`vendor/csvdyn`) for its rules, hash checks and
mock data; it now holds only the desktop app. The reference tables that came
from its old web platform are in `sql/hospital/seeds/`.

Running the stack (dev and production, HTTPS, schedule, backups): **[docs/runbook.html](docs/runbook.html)**,
the runbook for all the repos, including VM_Hardening (front door and monitoring).

Documentation: **[docs/kmch-bi.html](docs/kmch-bi.html)** (merge design,
hospital domain, runbook, cutover, verification, local demo ports). The public domain's own reference is kept
in [docs/clinical-dwh.html](docs/clinical-dwh.html). Open items: [TODO.md](TODO.md).

Quick start:

```
git clone --recurse-submodules https://github.com/Panoppar/kmch-bi
cd kmch-bi
cp .env.example .env                 # then set real passwords; or start from clinical-dwh's .env
cp seaweedfs_s3_config.json.example seaweedfs_s3_config.json
docker compose up -d warehouse-db landing-zone metabase
docker compose build elt-runner
docker compose run --rm elt-runner   # both domains
```

Status (2026-12-31): running on the KMCH machine on clinical-dwh's copied
data, with csvdyn's mock data in the hospital domain for demos (remove it
before real use, see TODO.md). 225 card runs, 0 errors.

<!-- kmch-stack-repos:start -->
## Related repositories

Part of the KMCH stack; see the [stack overview](https://github.com/Panoppar/kmch-bi/blob/main/docs/stack.md) for how they fit together, ports and the order to start them in.

| Repo | What |
|---|---|
| [kmch-screening-frontend](https://github.com/Panoppar/kmch-screening-frontend) | Patient screening app (LINE LIFF) and satisfaction survey |
| [kmch-screening-backend](https://github.com/Panoppar/kmch-screening-backend) | Screening API |
| [kmch-screening-db](https://github.com/Panoppar/kmch-screening-db) | Screening database migrations (golang-migrate) |
| [kmch-screening-engine](https://github.com/Panoppar/kmch-screening-engine) | Shared scoring engine and types for the app and the API |
| [csvdyn](https://github.com/Panoppar/csvdyn) | Desktop app that de-identifies hospital CSV exports on the staff PC |
| [kmch-admin](https://github.com/Panoppar/kmch-admin) | Staff upload page: lands csvdyn output in the warehouse |
| [kmch-bi](https://github.com/Panoppar/kmch-bi) (this repo) | Data warehouse (bronze/silver/gold), pipeline and Metabase dashboards |
| [ML](https://github.com/Panoppar/ML) | Area clustering and priority models on the warehouse |
| [VM_Hardening](https://github.com/Panoppar/VM_Hardening) (private) | Front door (Caddy + Coraza WAF, HTTPS), monitoring and server hardening |
<!-- kmch-stack-repos:end -->
