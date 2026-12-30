# kmch-bi

One Docker-based, incremental Bronze → Silver → Gold warehouse with Metabase,
merged from two projects:

| Domain | From | What |
|---|---|---|
| public | [clinical-dwh](https://github.com/Panoppar/clinical-dwh) @ 4fedc6c | Thai government data for KMCH catchment planning; feeds kmch-ml |
| hospital | [csvdyn](https://github.com/Panoppar/csvdyn) @ e96113f | de-identified hospital reports (csvdyn desktop app output) |

Both old repositories are left as they were. csvdyn is pinned here as a git
submodule (`vendor/csvdyn`) for its rules, hash checks and reference seeds.

Documentation: **[docs/kmch-bi.html](docs/kmch-bi.html)** (merge design,
hospital domain, runbook, cutover). The public domain's own reference is kept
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
