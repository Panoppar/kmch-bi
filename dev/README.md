# dev branch: development tools for kmch-bi

This branch is `main` plus development-only material. **Never deploy from it.**
`main` is merged into `dev` (never the other way); new work goes to `main`
through a feature branch and pull request.

| File | What |
|---|---|
| `tools/load_mock_hospital_data.py` | lands csvdyn's mock hospital files (csvdyn `dev` branch, `mock_data/`) in the landing zone for demos. Refuses to run when `ENVIRONMENT=production`. |
| `pipeline/test_incremental_pipeline.py` | integration test that writes into a running warehouse: run it only against a throwaway stack, never the live one. |

The KMCH demo machine's hospital data is this mock data (39 files); see
`TODO.md` on `main` for what to remove before real use.
