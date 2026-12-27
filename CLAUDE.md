# CLAUDE.md

## Project
WatchlinePiP: a map of high-violation multi-family landlord **clusters** per NYC Assembly district
(`scripts/map.py` -> `docs/index.html`). See `README.md` for the method and `docs/problem.html` for the goals.
Clusters are algorithmic leads, not determinations of legal ownership. Never word UI text or docs as if they were.

## Current task: local verification web app
Build a simple web app, run locally, that helps a human check the map's results by following the
checklist in `VERIFICATION.md` (building, violations, program basis, ownership, spatial rule, other flags).
`VERIFICATION.md` is the spec. If the app and that file disagree, ask rather than choose silently.

### Shape of the app
- Local only (bind to 127.0.0.1), small, no auth, no deployment. Prefer the standard library or
  one light dependency; keep it runnable with `uv run`. Put it under `scripts/` or a new `verify_app/`
  directory, not in `map.py` or `docs/`.
- Input: a ranked snapshot (default `data/snapshots/ad86.json`; `baseline.json` is the frozen all-districts reference), a district (default 86).
  Snapshot shape: `districts[<ad>][<pid>] = {rank, score, score_mean, portfolio, core, anchor, bbls, units, open_c, nodes}`;
  `score` is the weakest core building's open Class C / units (the rank key), `score_mean` the pooled rate (comparison only).
- Flow: list a district's ranked clusters (weaker ownership links first, as VERIFICATION.md suggests)
  -> open one cluster -> show one checklist section per topic, per BBL, with our data beside the
  public source to compare against (links to HPD Online, NYC Open Data `wvxf-dwi5`, ZoLa, Who Owns What,
  ACRIS) -> reviewer marks each item (ok / differs / not checked) and writes notes -> save.
- Show the district rate and the cluster's score arithmetic (weakest building's open Class C / units)
  so the rate and rank claims can be checked at a glance.
- Saving must go through the existing record format: reuse `scripts/verify_cluster.py` (import it or call
  it) so entries in `data/verified_clusters.json` stay identical in shape. Do not invent a second store.
  Notes must say what was *not* checked. Support `--remove`-style undo.
- Surface `scripts/diff_snapshots.py --verified` results (verified clusters whose buildings changed need re-checking).

### Data access
- The snapshot cluster list works offline (no credentials, no network); live lookups degrade
  gracefully and say "not available" when a source is unreachable. Live lookups (Postgres/PLUTO/HPD tables `hpd_violations`, `hpd_registrations`,
  `hpd_contacts`, `hpd_litigations`; Neo4j for portfolio and Landlord links) are part of the app from the
  start and read-only. Neo4j uses the same env vars as `map.py`
   (`NEO4J_URI/USER/PASSWORD`); Postgres comes from `JUSTFIX_DATABASE_URL` in `.env`
  (the only Postgres variable; `DATABASE_URL`/`POSTGRES_DSN` are no longer read). Fail soft with a clear "not available" message.
- Program flags per BBL are in `data/programs/program_flags.json`; district boundaries in
  `data/boundary/`; the AEP list and district names in `artifacts/`.
- Our database is a snapshot (inspections through 2026-11-26). Small differences from live open data are
  normal; label them as such rather than flagging errors. Large ones need an explanation.
- Reuse logic from `map.py` (program test, rate, distance) instead of reimplementing it. If something
  needs to be importable, make a minimal refactor and say so.

### Domain rules to keep straight
- Building score = open HPD Class C per unit (6+ unit buildings). Cluster score = its weakest building.
  District rate = total open Class C / total units over all 6+ unit buildings in the district (per district).
- Spatial rule: each core building within 400 m of the **anchor**; not a pairwise rule.
- Program test (any one): pre-1974 and >50% rent stabilized (2024 tax-bill counts); DOF exemption
  (Article XI, 420-c, Mitchell-Lama, NYCHA, UDAAP, HDFC); open 7A; AEP; ERP since 2024-12-09
  (flag buildings that qualify *only* via ERP as weakest); HPD-financed.
- Ownership is the most important check. Order of evidence strength: one Landlord node covers all;
  same name and address; probabilistic Splink match only; shared business address only. The last two
  need a human decision. The UI should make "could not confirm" an explicit, easy answer.
- Portfolio ids are reassigned when the graph is rebuilt. Match clusters by their BBL sets, never by id alone.
- Known gaps to display, not hide: 32 of 250 AEP addresses unmatched; ERP is broad; fixture mode has no 7A;
  rent stabilization is not DHCR-based.

## Commands
```bash
uv sync                                   # Python 3.13
uv run python scripts/map.py --districts 86 --out output/ad86.html
uv run python scripts/diff_snapshots.py OLD.json NEW.json --district 86 --verified data/verified_clusters.json
uv run python scripts/verify_cluster.py SNAPSHOT --district 86 --pid 2061-1 --reviewer "Name" --notes "..."
python3 -m unittest discover -s scripts -p 'test_*.py'
```

## Working rules
- Never read, edit or print `.env` (denied by settings). Use `.env.example` for variable names.
- Ignore `./ignore-this-directory` entirely.
- Do not modify `docs/index.html` (the published map) or the committed baseline snapshots.
  Generated output goes in `output/` (git-ignored).
- Do not run `map.py` in live mode or any capture against the databases without asking; it needs credentials.
- `data/verified_clusters.json` is a human record: the app may append through `verify_cluster.py`, but never
  bulk-edit or fabricate entries. Reviewer name comes from the user, not a default.
- Add `unittest` tests for any logic that touches snapshots or the verified-record format.
- The README mentions `compare_methods.py` / `preview_comparison.py`; they are not in the repo right now.
  Do not assume they exist.
- Keep answers and UI copy concise.
