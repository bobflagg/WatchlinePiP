# Tech stack: local verification app

## Principles
Small, local, read-only against the databases, no new dependencies unless unavoidable, and one
source of truth for saved results (`data/verified_clusters.json` via `scripts/verify_cluster.py`).

## Stack
| Layer | Choice | Notes |
|---|---|---|
| Runtime | Python 3.13, `uv` | Matches `pyproject.toml`; run with `uv run python -m verify_app` |
| Server | stdlib `http.server` (`ThreadingHTTPServer`) | Bind to `127.0.0.1` only; small JSON API plus static files |
| Frontend | One HTML page, vanilla JS, plain CSS | No build step, no framework, no CDN needed |
| Snapshot data | `data/snapshots/ad86.json` (`baseline.json`: all districts) | `districts[ad][pid] = {rank, score, score_mean, portfolio, core, anchor, bbls, units, open_c, nodes}`; `score` = weakest core building, `score_mean` = pooled |
| Static data | `data/programs/program_flags.json`, `data/boundary/`, `artifacts/` | Program flags, boundaries, AEP list, district names |
| Live relational | Postgres via `psycopg2` | Already a dependency; `hpd_violations`, `hpd_registrations`, `hpd_contacts`, `hpd_litigations`, PLUTO |
| Live graph | Neo4j via `neo4j` driver | Already a dependency; portfolio membership and `CONNECTED_BY_*` Landlord edges |
| Config | `python-dotenv` | Neo4j: `NEO4J_URI/USER/PASSWORD[/DATABASE]` (as `map.py`). Postgres: **`JUSTFIX_DATABASE_URL`** in `.env`. `map.py` and `build_programs.py` read `DATABASE_URL`/`POSTGRES_DSN` instead, so the app should read `JUSTFIX_DATABASE_URL` first and fall back to those |
| Persistence | `scripts/verify_cluster.py` -> `data/verified_clusters.json` | Import or call it; no second store |
| Re-check flags | `scripts/diff_snapshots.py --verified` | Surface its output in the UI |
| Tests | `unittest` | `python3 -m unittest discover -s scripts -p 'test_*.py'` plus app tests |

## Proposed layout
```
verify_app/
  __main__.py      # starts the server on 127.0.0.1
  server.py        # routes: list clusters, cluster detail, save, remove, diff status
  data.py          # snapshot loading, district rate, score arithmetic
  live.py          # read-only Postgres and Neo4j lookups; each returns data or "unavailable"
  static/          # index.html, app.js, style.css
tests/ or verify_app/test_*.py
```

## Key design points
- **Live from day one, fail soft.** Each live lookup returns a value or an explicit unavailable
  reason. The UI shows that reason rather than an empty field, and the snapshot list still loads.
- **Read-only.** Sessions are read-only; queries are parameterized; no writes to either database.
- **Reuse, don't reimplement.** Program test, district rate, and distance logic come from `scripts/map.py`.
  If that needs a small refactor to be importable, keep `map.py` output unchanged and say so.
- **Matching.** Clusters are matched by BBL sets, never by portfolio id alone.
- **Rate arithmetic.** Use exact count/unit fractions for comparisons; show rounded values only for display.
- **Credentials.** `.env` is read by the app at runtime only. Never print, log, or send connection strings to the browser.
- **Local trust model.** Localhost only, no auth. Reject requests with a non-local `Host` header; saves require POST.
- **Saving.** The reviewer name is entered by the user, not defaulted. Notes require a "not checked" statement.

## Considered and not chosen
Flask, FastAPI and Streamlit would be faster for some pieces but add dependencies and, for Streamlit,
reduce layout control. Revisit only if the stdlib server becomes a drag (for example, if more than one reviewer is needed).

## Open items
- Confirm the exact Postgres table and column names for PLUTO units and year built against `map.py`'s queries.
- `CLAUDE.md` still says snapshot-only mode must work offline; with live-first chosen, update it to "snapshot list works offline, lookups degrade gracefully".
- `compare_methods.py` and `preview_comparison.py` are documented in the README but absent from the repo; do not depend on them.
