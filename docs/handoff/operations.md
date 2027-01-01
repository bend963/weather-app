# Operations: hosting, deploy, secrets, gotchas

## Where things run

| Thing | Where |
|---|---|
| Site | https://weather.shadowmountainco.com (HTTPS load balancer → VM) |
| VM | `invest-server`, GCP project `stock-picker-511413`, zone `us-central1-a`, SSH via IAP only |
| Processes on the VM | Next.js on port 8801, FastAPI on 127.0.0.1:8901, local Postgres, `hosting/hourly.sh` every hour. 768 MB memory cap |
| Server-side installer | Repo `bend963/stock-picker`: `deploy/gcp/apps.sh`, `docs/multi-app-hosting.md` (provides `invest-app-install`) |
| Deploy bundles | `gs://stock-picker-511413-data/deploy/apps/weather/code.tar.gz` (backups `code.prev-YYYYMMDD.tar.gz`) |
| App secrets | `gs://stock-picker-511413-data/secrets/apps/weather.env` (read by the installer) |
| WeatherNext data | BigQuery project `weather-512703`, linked dataset `weathernext_3`, table `weathernext_3_0_0_0p1deg` (a 0p05deg table also exists) |

## Secrets (names and locations only; values are never in the repo)

| Name | Where it lives | What it is |
|---|---|---|
| `FORECAST_PROVIDER=weathernext`, `GOOGLE_CLOUD_PROJECT`, `WEATHERNEXT_BIGQUERY_DATASET`, `WEATHERNEXT_SA_KEY` | `weather.env` in the secrets bucket | Live provider settings. `WEATHERNEXT_SA_KEY` is one-line JSON (`jq -c`), single-quoted, for SA `weathernext-reader@weather-512703`. **Don't overwrite this file when deploying.** |
| `COOKIE_SECRET` | Generated once on the VM in `$APP_DATA_DIR/cookie_secret` | Signs visitor cookies; rotating it logs every visitor out of their city list |
| `GCP_SA_KEY_B64` | AI cloud environment variable (owner-managed) | Base64 JSON key for deploy SA `claude-builder@stock-picker-511413` (bucket write + IAP SSH). A new agent platform needs its own copy from the owner |
| `WEATHERNEXT_SA_KEY`, `WEATHERNEXT_BIGQUERY_DATASET` | AI cloud environment variables | Same values as the VM, for local testing against real data |

## Deploy (needs the owner's OK every time)

1. Check what's live: download the current bundle and read `hosting/COMMIT`.
   Your branch must contain that commit, or you'll roll features back.
2. Build on a machine with Node 22 and uv: `bash hosting/build-bundle.sh code.tar.gz`.
3. Back up and upload:
   ```bash
   B=gs://stock-picker-511413-data/deploy/apps/weather
   gsutil cp $B/code.tar.gz $B/code.prev-$(date +%Y%m%d).tar.gz
   gsutil cp code.tar.gz $B/code.tar.gz
   ```
4. Install (restarts only the weather app):
   ```bash
   gcloud compute ssh claude@invest-server --project=stock-picker-511413 \
     --zone=us-central1-a --tunnel-through-iap --command='sudo invest-app-install weather 8801'
   ```
5. Check `https://weather.shadowmountainco.com/healthz` and a city page.
   New WeatherNext runs fill in within about 6 h.

Rollback: copy a `code.prev-*.tar.gz` back to `code.tar.gz` and re-run step 4.

Fallback when the agent can't reach compute/IAP: the owner runs steps 3–4 in
Cloud Shell (Cloud Shell defaults to project `weather-512703`, so always pass
`--project=stock-picker-511413`).

### Activating the deploy key in a fresh container

```bash
python3 -c 'import os,base64;k=os.environ["GCP_SA_KEY_B64"];k="".join(k.split());k+="="*(-len(k)%4);open("/tmp/sa.json","wb").write(base64.b64decode(k))'
gcloud auth activate-service-account --key-file=/tmp/sa.json
apt-get install -y openssh-client      # needed for compute ssh
# If a preset access token is in the environment it breaks compute calls:
env -u CLOUDSDK_AUTH_ACCESS_TOKEN gcloud compute ssh ...
```
The first IAP SSH can fail while the new key propagates; retry once.
A gsutil/bq 401 "Anonymous caller" means the SA isn't active
(`gcloud config get account`). Delete `/tmp/sa.json` afterwards.

## Local development and tests

- `make setup`, then Postgres 16 with databases `weather`, `weather_test`,
  `weather_e2e` (user/password `postgres`).
- To test against real WeatherNext locally, set the WeatherNext variables above.
  The `bq` CLI rejects the key ("Invalid Credentials"); use the Python
  `google-cloud-bigquery` client.

## Costs

- WeatherNext queries: about 0.28 GB billed per run for a few cities, ~35 GB a
  month; inside BigQuery's free TB. `WEATHERNEXT_MAX_BYTES_BILLED` must stay
  ≥ ~3.75 TB because BigQuery checks it against the pre-clustering estimate
  (default 5 TB). See `docs/weathernext.md`.

## Gotchas

- Next.js 16.4.x `next build`/`next dev` occasionally abort once with a
  "SecurityFatalError" upgrade nudge. A plain retry succeeds. Don't run
  `next upgrade` because the message says so.
- Don't import `eccodes` and `metpy` in the same Python process (crashes with
  `free(): invalid pointer`). Only relevant to GEFS/preview tools.
- Old forecast runs have no `raw_summary["snow"]`; labels fall back to
  temperature until new runs arrive.
- If someone sees the wrong city on open from a home-screen icon saved long ago,
  re-adding the icon fixes it.
- NWS (`api.weather.gov`) requires an identifying `NWS_USER_AGENT`.
