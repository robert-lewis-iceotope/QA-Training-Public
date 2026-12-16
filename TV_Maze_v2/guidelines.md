# ShowScout 2 – Project guidelines

How to work on this app so it stays consistent, safe and easy to test. Read [ARCHITECTURE.md](ARCHITECTURE.md) first for a map of the parts.

## 1. Where code belongs

Each layer only calls the layers below it.

| Layer | Files | Put here | Keep out |
|---|---|---|---|
| App shell | `app.py`, `layout.py` | Creating the Dash app, the page frame | Page content, callbacks |
| Callbacks | `callbacks.py` | Every `@callback`: routing, clicks, downloads | Building large layouts (call a view instead) |
| Pages | `views/<page>.py` | One module per page; returns `(title, layout)` | HTTP details, maths, formatting rules |
| UI pieces | `components.py`, `charts.py` | Anything used on two or more pages | Data fetching |
| Logic | `services.py` | Pure functions: formatting, stats, exports | HTTP calls, Dash components |
| Data access | `client.py`, `watch.py`, `cache.py` | The only code that knows API URLs | UI of any kind |
| Settings | `config.py`, `.env` | Constants, limits, labels, secrets | Logic |

Rules of thumb:

- **New page:** add `views/<name>.py`, export it from `views/__init__.py`, add a route in `callbacks.route`, and add a nav link in `layout.py` if it needs one.
- **Repeated markup:** if you copy a block of UI a second time, move it to `components.py`.
- **New calculation:** write it in `services.py` as a pure function (no network, no Dash), so it can be unit tested.
- **New API call:** add a method to `client.py` (TVmaze) or `watch.py` (TMDB). Nothing else calls `requests`.

## 2. Settings and secrets

- Put constants in `config.py`, grouped under the module that uses them. Don't hard-code numbers or labels in modules.
- Put secrets and machine-specific paths in `TV_Maze_v2/.env`, never in code. Git ignores `.env`, and **this repository is public**.
  ```
  TMDB_API_KEY=...
  TEST_RESULTS_DIR=...
  POWER_AUTOMATE_FLOW_URL=...
  ```
- Before committing, check that no secret is staged: `git diff --cached | findstr eyJ` should print nothing.

## 3. Working with the APIs

**TVmaze** (required, no key):
- Stay within the rate limit: `client.py` throttles to 18 calls per 10 seconds. Don't bypass it.
- Fetch a show once with embeds (`get_show`) instead of making separate calls for episodes, cast and so on.
- Errors reach users as `TVMazeError` with a friendly message. Catch it in callbacks and show `ui.error_state` or an inline message, never a traceback.

**TMDB** (optional):
- The app must work without a key. `watch.lookup` never raises; it returns a status (`disabled`, `unmatched`, `unavailable`, `ok`). Handle every status.
- Load slow optional data after the page renders (as the where-to-watch card does), so it can't hold up the page.

**Attribution** (licence requirements, don't remove):
- Every page credits TVmaze (CC BY-SA 4.0) with `ui.tvmaze_credit()`.
- When TMDB is enabled, the footer shows TMDB's notice and the where-to-watch card credits JustWatch and TMDB.

## 4. Code style

- Python 3.10+. Start every module with a docstring saying what it is for, then `from __future__ import annotations`.
- Add type hints to every function signature. Use the `Show` and `Episode` aliases from `services.py`.
- Name private helpers with a leading underscore (`_hero`, `_table`). Keep public names to the ones other modules use.
- Keep functions short: if a page function grows past one screen, split it into named parts (see `views/show.py`).
- Read API data defensively with `.get()` and fallbacks. TVmaze fields are often missing or `null`.
- Run a lint check before committing (install it once with `py -m pip install ruff`):
  ```powershell
  py -m ruff check --select F,E9,B --ignore B904 TV_Maze_v2
  ```

## 5. Dash conventions

- Pattern-matching ids are dicts with a `type` key, such as `{"type": "watch-toggle", "id": 169, "variant": "compact"}`. Reuse the existing types rather than inventing near-duplicates.
- In callbacks fired by pattern-matching buttons, call `_clicked()` first, so a button appearing on the page doesn't count as a click.
- Store only small records in the browser (`svc.watch_entry`). Never store whole API responses.
- Links that leave the app use `ui.external_link` (new tab, no referrer).
- Accessibility: give icon-only buttons a `title`, decorative glyphs `aria-hidden`, and images meaningful `alt` text.
- Styling: use the CSS variables at the top of `assets/styles.css` (`--bg`, `--surface`, …) so both themes keep working. Don't put colours in Python, except chart colours in `config.py`.

## 6. Testing

- Run all tests before every commit:
  ```powershell
  py -m unittest discover -s TV_Maze_v2/tests -v
  ```
- Tests must not use the network. Mock `requests.Session` for clients, and patch `client.client` methods for pages (see `tests/test_pages.py`).
- Every new function in `services.py` gets a unit test. Every new page gets a smoke test in `tests/test_pages.py`. Every bug fix gets a test that would have caught it.
- For the QA checklist run, which saves a dated report to the results folder, use:
  ```powershell
  py TV_Maze_v2/test.py
  ```
- Changes to client-side behaviour (theme, countdowns, episode filter) need a manual check in the browser, because the unit tests can't see them.

## 7. Git and GitHub

- Don't commit straight to `main`. Create a branch named for the work, such as `feature/<name>`, `fix/<name>` or `refactor/<name>`.
- Write commit messages as a one-line summary in the imperative ("Add compare page"), then a blank line and bullet points if needed.
- Open a pull request into `main` and describe what changed and how you tested it.
- Never commit `.env`, test reports or editor settings (`.vscode/`).
- Keep `README.md` (setup and features) and `ARCHITECTURE.md` (the diagram) up to date when you add files or change how they connect.
