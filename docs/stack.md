# KMCH stack overview

Eight repositories make up the KMCH Digital Healthcare Platform's screening
app and data warehouse. All use `main` as their default branch.

How to run all of it, in development and in production (HTTPS with Caddy and
Let's Encrypt, monitoring, schedule, backups): the [runbook](runbook.html).

The front door and monitoring come from
[**VM_Hardening**](https://github.com/Panoppar/VM_Hardening) (private repo): `reverse-proxy-waf/` is Caddy + Coraza WAF with one subdomain per
app (screening app, API, Metabase, kmch-admin, Grafana), and `observability/` is
Prometheus, Loki/Alloy and Grafana. It also holds the VM hardening scripts.

## How they fit together

```
Patients (LINE)                         Staff PC                       Government sources
     │                                      │                          (DOE, DOPA, HDC, NSO,
     ▼                                      ▼                           BMA, DDS, DIW, OSRM)
screening-frontend ──▶ kmch-screening-   csvdyn (desktop,                   │
  patient app,          backend (API)     de-identifies CSV)                │
  satisfaction survey      │  ▲               │                             │
                           │  └ kmch-screening-engine (scoring,            │
                           │    shared by app and API)                      │
                           ▼                  ▼                             ▼
                   kmch-screening-db     kmch-admin ──▶ kmch-bi landing zone ◀──┘
                   (MySQL migrations)    (upload page)        │
                                                              ▼
                                                  bronze → silver → gold ──▶ Metabase
                                                              │  ▲
                                                              ▼  │
                                                              ML (clusters, priority)
```

Screening data (screenings, survey answers) is not loaded into the warehouse yet.

## Repositories

| Repo | What | Start here |
|---|---|---|
| [kmch-screening-frontend](https://github.com/Panoppar/kmch-screening-frontend) | Patient screening app (LINE LIFF) and satisfaction survey (React + Vite) | README |
| [kmch-screening-backend](https://github.com/Panoppar/kmch-screening-backend) | Screening API (Express + TypeScript); its compose file starts the whole screening stack for local testing | README, `docker-compose.yml` |
| [kmch-screening-db](https://github.com/Panoppar/kmch-screening-db) | Screening MySQL schema (golang-migrate) | README, `migrations/` |
| [kmch-screening-engine](https://github.com/Panoppar/kmch-screening-engine) | Scoring engine, rule data and shared types, used by the app and the API as a sibling package | README |
| [csvdyn](https://github.com/Panoppar/csvdyn) | Desktop app: de-identifies hospital CSV exports on the staff PC, offline | README, SECURITY.md |
| [kmch-admin](https://github.com/Panoppar/kmch-admin) | Staff upload page: checks csvdyn output and lands it in the warehouse | README |
| [kmch-bi](https://github.com/Panoppar/kmch-bi) | Data warehouse: landing zone, incremental pipeline (public + hospital), Metabase | [docs/kmch-bi.html](kmch-bi.html), TODO.md |
| [ML](https://github.com/Panoppar/ML) | Area clustering (ML4-R4) and priority (AUCC-R1) on the warehouse; writes 3 tables back | README, DEPLOY.md |

## Running everything on one machine

Check out the repos as sibling folders (the frontend in a folder named
`kmch-screening-frontend`, which the backend's compose file expects). The
scoring engine doesn't need to be checked out: the backend and frontend
install the same tagged version from GitHub (`#v0.1.0`; see the engine's
README, "Versioning"). Then:

| Order | Where | Command |
|---|---|---|
| 1 | `kmch-bi` | `docker compose up -d warehouse-db landing-zone metabase` |
| 2 | `kmch-admin` | `docker compose up -d --build` |
| 3 | `kmch-screening-backend` | `docker compose up -d --build` (database, migrations, API, app; production settings from `.env`). For a local demo use the `dev` branch's `docker compose -f docker-compose.dev.yml up -d --build` |
| 4 | `kmch-bi` | `docker compose run --rm elt-runner` (pipeline, both domains) |
| 5 | `ML` | `docker compose run --rm ml-runner` (after a public run) |

Ports (all on localhost):

| Port | Service |
|---|---|
| 8081 | Patient app and satisfaction survey (`/satisfaction`) |
| 8090 | Screening API |
| 3306 | Screening MySQL |
| 8091 | Upload page (kmch-admin) |
| 3000 | Metabase |
| 3308 | Warehouse MySQL |
| 8333 / 8888 | Landing zone S3 / file browser |

The screening backend refuses to start in production with the LINE-login
bypass, a placeholder secret or an open CORS setting. The demo stack that skips
LINE login lives only on the backend's `dev` branch.

## Branches: main is production, dev is for development

Every repository follows the same rule:

- `main` is deployment-ready. No mock data, demo accounts, dev bypasses or
  secrets. Each repo's CI fails if dev-only files (`dev/`, mock data) reach
  `main`.
- `dev` is `main` plus development material, kept under `dev/` with a
  `dev/README.md` saying what it is for: mock data (csvdyn), the mock hospital
  loader (kmch-bi), the demo compose stack (kmch-screening-backend), the mock
  API (frontend), dev database settings (kmch-screening-db), scratch scripts
  (ML).
- New work goes to `main` through a feature branch and pull request. `main` is
  then merged into `dev`; never merge `dev` into `main`.
- Tests and their small synthetic fixtures stay on `main`; they never ship in a
  build.

csvdyn's `config/rules.yaml` is the only copy of the report rules. kmch-bi and
kmch-admin both pin csvdyn as a `vendor/csvdyn` submodule at the same commit
(kmch-admin's CI checks this), and Dependabot opens a pull request in both when
csvdyn's `main` moves.

## Schedule (recommended)

| Job | When |
|---|---|
| Warehouse public run | daily 01:00 |
| ML | daily 02:00 |
| Dashboard aggregates | daily 02:30 |
| Warehouse hospital run | every 15 min, 06:00–22:00 |

## Security settings

Every repository has Dependabot alerts and security updates turned on, and the
eight public ones also have GitHub secret scanning and push protection
(GitHub doesn't offer those for the private VM_Hardening on this plan, so
check it for secrets by hand before each push). Secrets live in each repo's `.env`,
which is never committed; every `.env.example` leaves passwords blank.

The landing zone has two logins (kmch-bi's `seaweedfs_s3_config.json`):
`dwh_landing` for the pipeline (full access), and `kmch_admin` for the upload
page, which may list the bucket and write only under `hospital/incoming/`; it
cannot read files or touch the public reports.
