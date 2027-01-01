# Roadmap

| Milestone | Status |
| --- | --- |
| 1. Skeleton: monorepo, Next.js, FastAPI, Postgres, Docker, visitor cookie, CI | Done |
| 2. Locations: search, save, delete, default, timezone, grid deduplication | Done |
| 3. Mock weather: provider, ingestion, hourly and daily forecasts | Done |
| 4. Dashboard: current, hourly, daily, rain outlook, confidence, mobile | Done, plus trust view, cities page, radar, day drawer, snow |
| 5. Google WeatherNext provider | Done, live since 2026-10-30. See `docs/weathernext.md` |
| 5a. NOAA GEFS provider (real ensemble data until WeatherNext) | Done: `FORECAST_PROVIDER=gefs` |
| 6. NOAA/NWS alerts (`NWSProvider`), shown above the forecast | Not started. UI state for "alerts unavailable" exists |
| 7. Forecast evolution | Basic page done (`/weather/[id]/history`); richer charts later |

Later, per the spec: accounts and visitor→user migration, alert rules and
notifications, observation-based current conditions, forecast calibration
against observations, Redis once traffic justifies it.

Current open items: [docs/handoff/open-items.md](handoff/open-items.md).
