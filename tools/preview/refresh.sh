#!/usr/bin/env bash
# Rebuild the shared WeatherNext preview from the newest complete NOAA GEFS run.
#
#   refresh.sh [REF]      REF: git ref of bend963/weather-app to render (default origin/main)
#   FORCE=1 refresh.sh    rebuild even if the newest run was already published
#
# Exit 0: new HTML at $TOOLS/weathernext-style-switcher.html. After publishing it,
#         copy $TOOLS/built_cycle to $TOOLS/last_cycle.
# Exit 0 also when there's no new GEFS run but this container still has the last
#         capture: only the radar loops are rebuilt (they go stale fastest).
# Exit 3: no newer GEFS run and no earlier capture to reuse; nothing to do.
# Works in a fresh container: sets up the eccodes venv, Postgres DB, a git
# worktree of REF with its dependencies, then runs the app's own API and web
# app against the GEFS members and captures Orlando, Kimball and New York City.
set -euo pipefail

# TOOLS was /mnt/project-files/weather-app/preview-tools in the Claude project; now this folder.
TOOLS=${TOOLS:-$(cd "$(dirname "$0")" && pwd)}
REPO=${REPO:-$(cd "$(dirname "$0")/../.." && pwd)}
WORK=${WORK:-$HOME/preview-work}
REF=${1:-origin/main}
DB=weather_preview_auto
DBURL=postgresql+psycopg://postgres:postgres@localhost:5432/$DB
mkdir -p "$WORK"
log() { echo "[refresh $(date -u +%H:%M:%S)] $*"; }

# 1. Newest cycle whose last member and step are on S3.
cycle=""
for back in 0 6 12 18 24 30; do
  stamp=$(date -u -d "-$back hours" +%Y%m%d%H)
  d=${stamp:0:8}; h=$(( 10#${stamp:8:2} / 6 * 6 )); c=$(printf %02d $h)
  url="https://noaa-gefs-pds.s3.amazonaws.com/gefs.$d/$c/atmos/pgrb2ap5/gep30.t${c}z.pgrb2a.0p50.f384.idx"
  if [ "$(curl -s -o /dev/null -w '%{http_code}' "$url")" = 200 ]; then cycle="$d $c"; break; fi
done
[ -n "$cycle" ] || { log "no complete GEFS cycle found in the last 30 hours"; exit 1; }
read -r DATE CYC <<<"$cycle"
log "newest complete GEFS run: $DATE ${CYC}Z"

# Python for GEFS decoding and radar rendering.
# (Separate checks: importing eccodes and metpy in one process crashes.)
if ! { "$WORK/gv/bin/python" -c "import eccodes" && "$WORK/gv/bin/python" -c "import metpy, shapefile, shapely, mpl_toolkits.basemap_data"; } 2>/dev/null; then
  log "setting up the eccodes / radar venv"
  [ -x "$WORK/gv/bin/pip" ] || python3 -m venv "$WORK/gv"
  "$WORK/gv/bin/pip" -q install eccodes numpy metpy matplotlib pillow shapely pyshp basemap-data
fi
# Radar loops for the three cities from NOAA's S3 copy of the NWS scans. Not fatal:
# without them the page shows a link to radar.weather.gov instead.
radar() {
  rm -f "$WORK/radar.json"
  "$WORK/gv/bin/python" -I "$TOOLS/radar_frames.py" "$WORK" >"$WORK/radar.log" 2>&1 \
    || { log "radar loops failed; the page will link to radar.weather.gov"; tail -3 "$WORK/radar.log"; }
}

if [ -z "${FORCE:-}" ] && [ "$(cat "$TOOLS/last_cycle" 2>/dev/null)" = "$DATE$CYC" ]; then
  if [ -f "$WORK/cap_real.json" ] && [ -f "$WORK/run_label" ]; then
    log "no new GEFS run since $DATE${CYC}Z; refreshing the radar loops only"
    RUN_LABEL=$(cat "$WORK/run_label"); export RUN_LABEL
    radar
    python3 "$TOOLS/build_share.py" "$WORK" >/dev/null
    cp "$WORK/weathernext-style-switcher.html" "$TOOLS/weathernext-style-switcher.html"
    echo "$DATE$CYC" >"$TOOLS/built_cycle"
    log "rebuilt radar for run $RUN_LABEL"; exit 0
  fi
  log "already published $DATE${CYC}Z"; exit 3
fi
export RUN_LABEL="${CYC}Z $(date -u -d "$DATE" '+%B %-d, %Y')"

# 2. GEFS members for the three cities (about 1.5 minutes).
log "fetching GEFS members"
"$WORK/gv/bin/python" "$TOOLS/gefs_fetch.py" "$DATE" "$CYC" "$WORK/raw.json" >"$WORK/fetch.log" 2>&1 \
  || { tail -5 "$WORK/fetch.log"; exit 1; }

# 3. A fresh database (forecasts are stored at ingest, so old rows would mask the new run).
service postgresql start >/dev/null
su postgres -c "psql -qc \"alter user postgres password 'postgres'\"" >/dev/null
su postgres -c "dropdb --if-exists $DB" >/dev/null 2>&1; su postgres -c "createdb $DB"

# 4. The app at REF, in its own worktree so the main checkout is left alone.
git -C "$REPO" fetch -q origin
APP="$WORK/app"
if [ -d "$APP" ]; then git -C "$APP" checkout -q --detach "$REF"; else git -C "$REPO" worktree add -q --detach "$APP" "$REF"; fi
log "rendering $(git -C "$APP" log --oneline -1)"
(cd "$APP" && npm ci --silent >/dev/null 2>&1 && uv sync -q --frozen 2>/dev/null)
(cd "$APP/apps/api" && DATABASE_URL=$DBURL uv run -q alembic upgrade head >/dev/null 2>&1)

# 5. Run the API (fed by GEFS) and the web app, then capture each city.
# Each server runs in its own process group so stop() can take down npm/uv and their children.
PIDS=()
stop() {
  for pid in "${PIDS[@]}"; do kill -TERM -- "-$pid" 2>/dev/null || true; done
  sleep 2
  for pid in "${PIDS[@]}"; do kill -KILL -- "-$pid" 2>/dev/null || true; done
  for port in 8000 3100; do for p in $(lsof -ti:$port 2>/dev/null); do kill -KILL "$p" 2>/dev/null || true; done; done
}
trap stop EXIT
for port in 8000 3100; do for p in $(lsof -ti:$port 2>/dev/null); do kill -KILL "$p" 2>/dev/null || true; done; done
sleep 1
cd "$APP/apps/api"
DATABASE_URL=$DBURL INGESTION_BACKFILL_RUNS=1 GEOCODER_PROVIDER=static \
  setsid uv run python "$TOOLS/gefs_serve.py" "$WORK/raw.json" >"$WORK/api.log" 2>&1 </dev/null &
PIDS+=($!)
cd - >/dev/null
(cd "$APP/apps/web" && API_ORIGIN=http://localhost:8000 npx next build >"$WORK/build.log" 2>&1) \
  || { tail -20 "$WORK/build.log"; exit 1; }
cd "$APP/apps/web"; setsid npx next start -p 3100 >"$WORK/web.log" 2>&1 </dev/null & PIDS+=($!); cd - >/dev/null
for _ in $(seq 60); do curl -sf localhost:8000/health >/dev/null && curl -sf -o /dev/null localhost:3100/ && break; sleep 2; done
cp "$TOOLS/capture_real.js" "$APP/apps/web/cap_tmp.cjs"
ok=""
for attempt in 1 2 3; do
  if (cd "$APP/apps/web" && node cap_tmp.cjs "$WORK" >"$WORK/capture.log" 2>&1); then ok=1; break; fi
  log "capture attempt $attempt failed; retrying"; sleep 10
done
rm -f "$APP/apps/web/cap_tmp.cjs"
stop
[ -n "$ok" ] || { tail -8 "$WORK/capture.log"; exit 1; }

# 6. Radar loops, then assemble the single-file preview.
radar
echo "$RUN_LABEL" >"$WORK/run_label"
python3 "$TOOLS/build_share.py" "$WORK" >/dev/null
cp "$WORK/weathernext-style-switcher.html" "$TOOLS/weathernext-style-switcher.html"
# Whoever publishes the page records it in last_cycle, so a failed publish is retried next time.
echo "$DATE$CYC" >"$TOOLS/built_cycle"
log "built preview for run $RUN_LABEL"
