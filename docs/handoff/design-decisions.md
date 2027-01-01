# Design decisions

Decisions the owner made (or approved) during the build, with the reasons.
Dates are when they were made. Screenshots and mockups are in
[`docs/design/`](../design/).

## Product and forecast

- **Probabilistic, not single-number.** Every value shows a likely value and a
  range; rain shows chance and amount. Forecast rows are never updated, one set
  per model run, so history and accuracy tracking are possible.
- **"How far out can you trust it?" is core** (2026-10-09). Daily highs/lows of
  every ensemble path over 15 days, a per-day spread, and agree / spreading /
  scattered zones using the thresholds in `confidence.py`. Toggles for highs,
  lows, dewpoint and feels-like (`localStorage` key `trust-lines`).
- **Spread lines, not bands** (2026-10-25). WeatherNext 3 in BigQuery publishes
  only the mean and 10/25/50/75/90th percentiles of 64 members, so the app
  builds 41 "spread paths" from the percentiles (`spread_paths.py`). The UI says
  "spread", never "runs" or "members", for this data.
- **WeatherNext 3 is the live source** (2026-10-30), chosen by the owner knowing
  the terms limit sharing to known people. The site is unadvertised. Revisit if
  it gets outside traffic. NOAA GEFS (`FORECAST_PROVIDER=gefs`) remains as a
  free fallback; `mock` is for development.
- **Daily rain icon threshold** (2026-11-25). A rain/showers icon on a day needs
  a ≥30% chance of ≥0.05 in. The displayed chance of rain stays the NWS-style
  ≥0.01 in. Hourly icons unchanged. Reason: Orlando showed rain icons on 11 of
  15 days, which looked too wet.
- **Day drawer times** (2026-12-11). 8 AM, noon, 4 PM, 8 PM with temperature,
  median rain (total over the four hours around each time), humidity (Magnus
  formula on median temp/dewpoint), dew point and sky.
- **Snow** (2026-12-29). Temperature-based totals: wet-bulb split (all snow at
  Tw ≤ 0 °C, all rain at ≥ 1.5 °C), Kuchera-style snow ratio on 2 m temperature
  clamped to 5:1–25:1. Temperature and precipitation percentile paths are
  crossed as independent (41×41) because pairing same-rank paths made warm =
  wet and biased snow low. Labels: snow share of expected precip ≥0.7 snow,
  ≤0.3 rain, otherwise "Rain and snow" / "Chance of rain or snow". The strip
  shows the P25–P75 snow range when chance ≥50% or P75 ≥0.5 in. A better
  version needs raw members (see open-items.md).
- **Current conditions** from the nearest NWS station observation
  (`CURRENT_CONDITIONS_SOURCE=nws`), falling back to the forecast hour.

## Look and navigation

- **Styles** (2026-10-08). The owner disliked the original generic card look,
  liked all six mockup directions (Timetable, Letter, Dusk, Chart recorder,
  Poster, Annotated) and asked to flip between them. Implemented as CSS tokens
  re-pointed by `data-style` on `<html>`, light and dark for each. Original is
  the default. "Layer 2" (per-style chart forms and wording) waits until the
  owner says which styles they actually use.
- **City switching, option C** (2026-10-30). A floating pill with the city name
  and ‹ › arrows plus a grid button to a Cities page of tiles, similar in spirit
  to phone weather apps' bottom controls. Hold and drag reorders tiles; the
  first is the default city. A gear on the Cities page opens Settings (style,
  Auto/Light/Dark, units). Edit mode adds a minus on each tile with a confirm
  card. The old top bar was removed. Mockups: `docs/design/city-switching/`.
- **Home-screen web app**: `viewport-fit=cover`, safe-area padding, manifest and
  icons. A city page opened from outside the site, or a home-screen app resumed
  after 30+ minutes, goes to the default city (PR #9).
- **Radar**: Leaflet map, Esri World Light Gray base (keyless; CARTO required an
  API key), Iowa Environmental Mesonet NEXRAD n0q mosaic, 11 frames over the
  last 50 minutes, lower 48 only, NWS loop GIF as fallback. The map has its own
  stacking context so it doesn't cover the city pill.

## Architecture

- Saved location (private, per visitor) is separate from weather grid point
  (shared 0.1° cell); forecasts are computed once per cell per run.
- Browser calls the API through Next.js rewrites so the HMAC-signed visitor
  cookie stays first-party.
- Providers return raw ensemble paths in SI units; all statistics are shared
  code. A new forecast model means a new provider class, not UI changes.
- Hosting is a single small VM shared with another app, not Cloud Run/Vercel
  (the README's Cloud Run/Vercel path still works but is not what runs).
