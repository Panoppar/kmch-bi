# kmch-bi: instructions for AI assistants

This repo is the warehouse (pipeline, landing zone, Metabase) and holds the runbook itself, `docs/runbook.html`. It is part of the KMCH stack (overview: `docs/stack.md`).

## Keep the runbook current

The operations runbook for all eight KMCH repos is kmch-bi's `docs/runbook.html` (https://github.com/Panoppar/kmch-bi/blob/main/docs/runbook.html).
When a change affects how the stack is run, update the runbook in the same piece of work,
including its "Last updated" date. From another repo, make the matching change in kmch-bi too.
In your summary, say which runbook section you updated, or why none needed it.

"How the stack is run" means: commands or start order; ports, domains or networks; services in a
compose file; settings in a `.env.example`; accounts or permissions; the schedule; backups;
Caddy / HTTPS; branch rules; release steps; a new known issue or its fix.

In this repo that includes:

- `docker-compose.yml`, `.env.example`, `seaweedfs_s3_config.json.example` (CI fails if these change without the runbook, unless a commit message says `[runbook: no change]`)
- `run_pipeline.py` domains, flags and steps; `land_hospital_file.py`
- the Metabase scripts (what they rebuild, their settings)
- the csvdyn submodule pin (kmch-admin must pin the same commit)

## Other rules

- `main` is production-ready. Dev-only material (mock data, demo settings, scratch tools) lives under `dev/` on the `dev` branch. Work goes to `main` by pull request, then `main` is merged into `dev`; never the other way.
- Never commit `.env` files or secrets; `.env.example` leaves passwords blank.
- Never wipe the landing-zone volume or run `docker compose down -v`: it is the only copy of past DOE/DDS reports and every uploaded hospital file.
- The dashboard scripts delete and rebuild their own Metabase collection: put any Metabase edit into the script first.
- ML cluster numbers change between runs; refer to clusters by profile name.
