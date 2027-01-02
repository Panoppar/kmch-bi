# KMCH stack overview

Eight repositories make up the KMCH Digital Healthcare Platform's screening
app and data warehouse. All use `main` as their default branch.

## How they fit together

```
Patients (LINE)                         Staff PC                       Government sources
     │                                      │                          (DOE, DOPA, HDC, NSO,
     ▼                                      ▼                           BMA, DDS, DIW, OSRM)
KMCH-Screening-PoC ──▶ kmch-screening-   csvdyn (desktop,                   │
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
| [KMCH-Screening-PoC](https://github.com/Panoppar/KMCH-Screening-PoC) | Patient screening app (LINE LIFF) and satisfaction survey (React + Vite) | README |
| [kmch-screening-backend](https://github.com/Panoppar/kmch-screening-backend) | Screening API (Express + TypeScript); its compose file starts the whole screening stack for local testing | README, `docker-compose.yml` |
| [kmch-screening-db](https://github.com/Panoppar/kmch-screening-db) | Screening MySQL schema (golang-migrate) | README, `migrations/` |
| [kmch-screening-engine](https://github.com/Panoppar/kmch-screening-engine) | Scoring engine, rule data and shared types, used by the app and the API as a sibling package | README |
| [csvdyn](https://github.com/Panoppar/csvdyn) | Desktop app: de-identifies hospital CSV exports on the staff PC, offline | README, SECURITY.md |
| [kmch-admin](https://github.com/Panoppar/kmch-admin) | Staff upload page: checks csvdyn output and lands it in the warehouse | README |
| [kmch-bi](https://github.com/Panoppar/kmch-bi) | Data warehouse: landing zone, incremental pipeline (public + hospital), Metabase | [docs/kmch-bi.html](kmch-bi.html), TODO.md |
| [ML](https://github.com/Panoppar/ML) | Area clustering (ML4-R4) and priority (AUCC-R1) on the warehouse; writes 3 tables back | README, DEPLOY.md |

## Running everything on one machine

Check out all eight as sibling folders (the frontend in a folder named
`kmch-screening-frontend`, which the backend's compose file expects), then:

| Order | Where | Command |
|---|---|---|
| 1 | `kmch-bi` | `docker compose up -d warehouse-db landing-zone metabase` |
| 2 | `kmch-admin` | `docker compose up -d --build` |
| 3 | `kmch-screening-backend` | `docker compose up -d --build` (database, migrations, API, app) |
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

The screening stack's local compose file skips LINE login and uses fixed test
passwords: for local testing only.

## Schedule (recommended)

| Job | When |
|---|---|
| Warehouse public run | daily 01:00 |
| ML | daily 02:00 |
| Dashboard aggregates | daily 02:30 |
| Warehouse hospital run | every 15 min, 06:00–22:00 |

## Security settings

Every repository has GitHub secret scanning, push protection, and Dependabot
alerts and security updates turned on. Secrets live in each repo's `.env`,
which is never committed.
