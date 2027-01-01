# What lived only in the AI workspace, and where it is now

Until 2027-01-01 some project state lived only inside a Claude project
(agent notes, shared files, a scheduled task, private preview pages). This page
records all of it so the repo stands alone.

## Agent notes (project memory)

Every fact still relevant from those notes has been moved into this folder
(project-summary, design-decisions, operations, open-items). Superseded notes
(deploy steps that were later automated, "waiting on merge" states) were
dropped. Nothing else is needed from them.

## Shared files

| Was | Now |
|---|---|
| `preview-tools/*` (GEFS preview builder) | [`tools/preview/`](../../tools/preview/), see its README |
| Mockups and screenshots (styles, city switching, day drawer, delete cities, snowfall, early dashboard) | [`docs/design/`](../design/) |
| `deploy-*/code.tar.gz` bundles | Not copied: rebuild any of them with `hosting/build-bundle.sh` at the matching commit. Live and backup bundles are in the GCS bucket (operations.md) |
| `weather-app.bundle` (git bundle of the first commit) | Not needed: it's commit history on GitHub |
| `preview-tools/weathernext-style-switcher.html` (built preview page, 2.4 MB) | Not copied: it's output. `tools/preview/refresh.sh` rebuilds it |

## Scheduled task (disabled)

"Refresh WeatherNext preview with newest GEFS run", cron `34 */3 * * *` (UTC),
ran 2026-10-09 to 2026-10-16 and has been disabled since 2026-10-17. It kept a
shareable preview page fresh before the real site existed. It's obsolete now
that the live site ingests WeatherNext hourly. Its steps, for reference:

1. Stop after the end date or on the owner's word.
2. Pick the git ref to render (`origin/main`, or an open preview branch).
3. Run `bash tools/preview/refresh.sh REF > ~/refresh.log 2>&1` (about 3 min).
   Exit 3: no newer GEFS run, do nothing. Exit 0: publish
   `weathernext-style-switcher.html` to the same preview URL, then copy
   `built_cycle` to `last_cycle`. "radar loops failed" is not fatal.

To run something like it without Claude, use cron or a GitHub Actions schedule
calling `refresh.sh` and host the HTML anywhere private.

## Private preview pages (claude.ai artifacts)

These were viewable only by the owner's account and are superseded by the live site:

- Six style mockups (2026-10-08); screenshots in `docs/design/styles/`.
- Real-data style switcher preview (GEFS, Oct 2026).
- City switching options A–D (2026-10-30); the HTML is in
  `docs/design/city-switching/city-switching.html`, screenshots alongside.

## Google Cloud (not in the repo on purpose)

Keys and the live `weather.env` stay in Google Cloud. See operations.md for
names and locations.
