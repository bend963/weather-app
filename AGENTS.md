# Start here (for any coding agent or person)

This file is the entry point for picking up work on this repository. It does not
assume any particular AI model, tool or chat history: everything needed to carry
on is in the repo. `CLAUDE.md` points here too.

## What this is

A personal weather web app built on Google DeepMind's **WeatherNext 3** ensemble
forecasts. It shows the likely value, the likely range, the chance and amount of
rain or snow, and how far out the forecast can be trusted. It is live at
https://weather.shadowmountainco.com (link unadvertised, shared only with people
the owner knows, because of WeatherNext's data terms).

## Read in this order

1. [docs/handoff/project-summary.md](docs/handoff/project-summary.md): goal,
   current state, and the history of every pull request.
2. [docs/handoff/design-decisions.md](docs/handoff/design-decisions.md): what the
   owner chose and why. Don't undo these without asking.
3. [docs/handoff/operations.md](docs/handoff/operations.md): deploy, secrets (names
   and where they live, never values), checks, and known gotchas.
4. [docs/handoff/open-items.md](docs/handoff/open-items.md): what's pending or was
   offered but not built.
5. [docs/handoff/ai-workspace-record.md](docs/handoff/ai-workspace-record.md): what
   used to live only in the AI workspace (scheduled task, preview pages, mockups)
   and where it is now.
6. Then the technical docs: [README.md](README.md),
   [docs/architecture.md](docs/architecture.md),
   [docs/forecast-methodology.md](docs/forecast-methodology.md),
   [docs/weathernext.md](docs/weathernext.md), [hosting/README.md](hosting/README.md).

## Working rules the owner expects

- `main` is what is deployed (as of 2027-01-01, `main` and the live site run the
  same code). Before deploying, compare the live bundle's `hosting/COMMIT` with
  your base so you never roll the site back.
- Work on a branch and open a pull request. Deploying to the live site needs the
  owner's explicit OK each time.
- Never commit keys. Secrets live in Google Cloud (see operations.md). The repo
  is public.
- Keep the WeatherNext disclaimer and "Copyright 2024-6 Google LLC" notice on
  screen whenever the model is WeatherNext.
- Explain things to the owner in plain language; the owner often reviews screenshots on a
  phone. Offer a recommendation rather than a list of options.
- When you learn something a future agent would need, add it to `docs/handoff/`
  in the same pull request. That folder is the project's memory now.

## Quick commands

```bash
make setup            # uv sync + npm ci
make dev              # Docker: Postgres, API, mock ingestion, web on :3000
make test             # pytest + Vitest (needs Postgres db weather_test)
make e2e              # Playwright end to end (db weather_e2e)
make lint typecheck build
bash hosting/build-bundle.sh code.tar.gz   # deploy bundle (see operations.md)
```
