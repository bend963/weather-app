# Open items

_As of 2027-01-01. Remove items when done._

## Waiting on someone

- **Raw WeatherNext 3 members for snow and joint probabilities.** The 64-member
  ensemble is in GCS `gs://weathernext_3_0_0_ensembles` (Requester Pays,
  us-east1). `weathernext-reader@weather-512703` gets 403 on it. The owner was
  asked to submit Google's WeatherNext Data Request Form. Requester Pays also
  needs `serviceusage.services.use` on the billing project (unchecked: the
  Cloud Resource Manager API is disabled). Estimated $1–3/month egress for a
  few cities, not measured. Once access works, write a member-based provider so
  temperature and precipitation stay paired (removes the independence
  assumption in `snow.py`).

## Not started (from the original spec and roadmap)

- NWS alerts shown above the forecast (`NWSProvider`; the UI already has an
  "alerts unavailable" state).
- Per-style "layer 2" chart variants (ensemble lines, box plots, written-out
  days, "pretty sure" wording), only for the styles the owner actually uses.
- Richer forecast-evolution charts on the history page.
- Later per spec: accounts and visitor→user migration, alert rules and
  notifications, calibration against observations, Redis if traffic grows.

## Things to keep an eye on

- WeatherNext terms: experimental, not for consumer use, share only with known
  people, disclaimer and copyright notice required. Any wider sharing needs a
  different data source or Google's permission.
- The old "Manage locations" list at the bottom of a city page duplicates the
  Cities page edit mode; could be removed if the owner agrees.
- Radar mosaic and base map are lower-48 only.
