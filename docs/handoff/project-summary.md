# Project summary

_Last updated 2027-01-01._

## Goal

A personal weather app for the owner (Ben) and people the owner chooses to share it
with, built on Google DeepMind's WeatherNext forecasts. The point is honesty
about uncertainty: show the most likely value, the likely range, the chance of
rain or snow, and how the forecast changes from run to run. The owner called the
"How far out can you trust it?" view "probably the thing I've most wanted from
an app", so treat it as a core feature.

## Current state

- **Live:** https://weather.shadowmountainco.com, on WeatherNext 3 (BigQuery),
  hosted on the owner's Google Cloud VM `invest-server` alongside another app.
  See [operations.md](operations.md).
- **Code:** `main` contains everything that is live. The last feature deployed
  was PR #12 (commit `b8c6b58`, deployed 2026-12-30). PRs #8–#12 were merged to
  `main` on 2027-01-01 with no code changes, so `main`'s tree equals the live
  bundle.
- **Data:** WeatherNext 3 ingests hourly (new runs every 6 h, about 8 h after
  init time). Current conditions come from the nearest NWS station, falling back
  to the forecast. Radar is the Iowa Environmental Mesonet NEXRAD mosaic.
- **Users:** visitors are identified by a signed cookie, no accounts. Each
  visitor has an ordered list of cities; the first is the default.

## Feature tour

| Area | Where in the code |
|---|---|
| City page: now, hourly, 15-day strip, rain/snow outlook, confidence | `Dashboard.tsx`, `CurrentHeader.tsx`, `HourlyStrip.tsx`, `DailyStrip.tsx`, `RainOutlookCard.tsx`, `ConfidencePanel.tsx`; API `weather_api/forecast/presenter.py` |
| "How far out can you trust it?" (each ensemble path's highs/lows, spread zones, line toggles) | `TrustView.tsx`, `confidence.py` |
| "How sure is the rain?" per-path daily rain | `RainSpread.tsx` |
| Day drawer with 8 AM / noon / 4 PM / 8 PM table | `DetailDrawer.tsx`, `DayPeriods`; API `DailyForecast.periods` |
| Snowfall totals and ranges, rain/snow/mix labels | `forecast/snow.py`, stored in `raw_summary["snow"]` |
| Cities page (tiles, drag to reorder, edit mode to delete), floating city pill | `app/cities`, `CitiesView.tsx`, `CityDock.tsx` |
| Settings: six visual styles, Auto/Light/Dark, units | `SettingsSheet.tsx`, `app/styles.css` (`data-style` on `<html>`) |
| Radar map (Leaflet, Esri gray base, IEM mosaic loop) | `RadarMap.tsx` (NWS GIF fallback `RadarLoop.tsx`), `lib/radar.ts` |
| Forecast history page | `app/weather/[locationId]/history`, `HistoryView.tsx` |
| Opening on the default city from old links / home-screen resume | `apps/web/src/lib/launch.ts` |

## History of pull requests

| PR | Merged | What it did |
|---|---|---|
| #1 | 2026-10-08 | Monorepo scaffold: Next.js web, FastAPI API, ingestion worker, mock 50-member ensemble, dashboard, CI |
| #2 | 2026-10-08 | Switchable dashboard styles (six directions plus Original) |
| #3 | 2026-10-09 | "How far out can you trust it?" view |
| #4 | 2026-10-25 | Rain spread chart, line toggles, radar loop, NOAA GEFS and WeatherNext 3 providers, 0.1° grid |
| #5 | 2026-10-25 | Hosting on `invest-server` at weather.shadowmountainco.com (`hosting/`) |
| #6 | 2026-10-30 | WeatherNext bytes cap fix (5 TB) and cheap run check; site switched to WeatherNext |
| #7 | 2026-10-30 | Cities page, floating city pill, home-screen safe-area spacing, IEM radar map |
| #8 | 2027-01-01 | Esri base map (CARTO needed a key), radar stacking fix, delete cities, live NWS current conditions |
| #9 | 2027-01-01 | Open on the default city even from an old city link |
| #10 | 2027-01-01 | Daily rain icon needs a 30% chance of ≥0.05 in |
| #11 | 2027-01-01 | Day drawer hourly table (8/12/4/8) |
| #12 | 2027-01-01 | Snowfall totals with likely range; rain/snow labels from when precipitation falls |

PRs #8–#12 were deployed one by one between 2026-10-30 and 2026-12-30 while
still open (each was stacked on the previous one's branch), then merged together.

## How the work was done

The app was built by AI coding agents (Claude Code) working in a project with
separate threads per feature, with the owner approving designs from mockups and
screenshots and OK'ing each deploy. Notes those agents kept are now in this
folder; see [ai-workspace-record.md](ai-workspace-record.md) for what else
lived only in that workspace.
