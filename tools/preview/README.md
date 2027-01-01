# Preview builder (historical)

Builds a single self-contained HTML page showing the real app for a few cities
(Orlando, Kimball SD, New York City) with every dashboard style, using the
newest NOAA GEFS run. It was used in October 2026, before the app was hosted,
to share previews and was refreshed every 3 hours by a scheduled task (see
`docs/handoff/ai-workspace-record.md`). The live site replaced it.

| File | Purpose |
|---|---|
| `refresh.sh [REF]` | Whole pipeline in a fresh Linux container: finds the newest complete GEFS cycle, sets up an eccodes venv and Postgres (`postgres`/`postgres`), checks out REF as a worktree, serves GEFS data through the app's own API, captures pages, writes `weathernext-style-switcher.html`. Exit 0 built, exit 3 nothing new. `FORCE=1` rebuilds |
| `gefs_fetch.py` | Downloads the needed GEFS fields from the public `noaa-gefs-pds` S3 bucket for the cities |
| `gefs_serve.py` | Runs the API with the mock provider patched to return the GEFS members |
| `gefs_outlook.py` | Retired one-off (per-day spread of highs/lows, before the trust view was in the app; hard-coded /tmp paths) |
| `capture_real.js` | Playwright capture of the running web app |
| `radar_frames.py` | Renders recent NWS N0B radar scans (S3 `unidata-nexrad-level3`) into embedded GIFs; skips truncated scans |
| `build_share.py` | Inlines CSS/captures into the single HTML page |
| `last_cycle` | Last GEFS cycle published (`YYYYMMDDHH`) |

`TOOLS` defaults to this folder and `REPO` to this repository; override with
environment variables. Needs Node 22, uv, Python 3.12, Postgres 16, and the
Playwright Chromium. Don't import eccodes and metpy in one process.
