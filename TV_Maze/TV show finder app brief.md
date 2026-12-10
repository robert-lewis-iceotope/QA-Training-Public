# TV show finder app brief

Dec 10, 2026 · @Robert Lewis

## Overview and objectives

Build a Python app, working name **ShowScout**, where a user types a TV show name and gets everything worth knowing about it on one screen: summary, status, network, schedule, ratings, seasons, episodes, cast and crew. All data comes from the free [TVmaze API](https://www.tvmaze.com/api), which needs no API key.

The project doubles as a learning exercise: it is built in PyCharm, version-controlled on GitHub, and written with GitHub Copilot as a pair programmer. Code quality, tests and a clean repo matter as much as the features.

**Objectives**

- Return a complete show profile within 2 seconds of a search on a normal connection.
- Handle typos, ambiguous titles and shows with missing data without crashing.
- Keep the TVmaze client separate from the UI so the front end can be swapped later.
- Reach at least 80% test coverage on the API client and data layer.
- Ship a public GitHub repo with a README, setup steps and a short demo GIF.

## Users and user stories

The primary user is a casual viewer deciding what to watch or checking when the next episode airs. A secondary user is a fan who wants deeper detail on episodes and cast.

| ID | As a… | I want to… | So that… | Priority |
| --- | --- | --- | --- | --- |
| US1 | viewer | search a show by name, even with a typo | I find it without the exact title | Must |
| US2 | viewer | pick the right show when several match | I don't get the wrong "The Office" | Must |
| US3 | viewer | see summary, genres, status, network, rating and poster | I can judge it at a glance | Must |
| US4 | viewer | see when the next episode airs, in my time zone | I know when to tune in | Must |
| US5 | fan | browse seasons and episodes with air dates and summaries | I can catch up or check what I missed | Must |
| US6 | fan | see the main cast and the characters they play | I know who is in it | Should |
| US7 | viewer | save shows to a watchlist | I can track them between sessions | Should |
| US8 | viewer | see what's airing today | I find something to watch tonight | Could |
| US9 | fan | compare two shows side by side | I can choose between them | Could |

## Tech stack and development environment

The recommended front end is **Streamlit**: it gives a clean, image-rich web UI in pure Python with very little layout code, which suits a first structured project. A command-line version can sit alongside it using the same API client.

| Area | Choice | Why |
| --- | --- | --- |
| Language | Python 3.12 or later | Current, well supported by all libraries below |
| IDE | PyCharm (Community or Professional) | Debugger, test runner, virtual env and Git built in |
| AI assistant | GitHub Copilot plugin for PyCharm | Code completion and chat inside the IDE |
| Version control | Git + GitHub repo | Branches per feature, pull requests, issues as a backlog |
| HTTP client | `requests` with a shared `Session` | Simple, reuses connections as TVmaze asks |
| Caching | `requests-cache` (SQLite backend) | Cuts repeat calls and keeps within rate limits |
| Data models | `pydantic` | Validates API JSON and handles missing fields cleanly |
| UI | `streamlit` | Fast to build, shows images and tabs natively |
| CLI (optional) | `rich` + `typer` | Tidy tables in the terminal |
| HTML cleaning | `beautifulsoup4` | TVmaze summaries contain HTML tags |
| Testing | `pytest`, `pytest-cov`, `responses` | Unit tests with mocked HTTP, coverage report |
| Code quality | `ruff` (lint + format), `mypy` | Consistent style and type checks |
| CI | GitHub Actions | Runs lint and tests on every push and pull request |

**Environment setup**

1. Create the GitHub repo with a Python `.gitignore`, MIT licence and README, then clone it in PyCharm (File > Project from Version Control).
2. Create a virtual environment in PyCharm and add dependencies to `pyproject.toml` (or `requirements.txt`).
3. Install the GitHub Copilot plugin from the JetBrains Marketplace and sign in.
4. Add a run configuration for `streamlit run src/showscout/app.py` and one for `pytest`.
5. Protect the `main` branch so changes arrive through pull requests with passing CI.

## Data source: TVmaze API

The app uses the public TVmaze REST API at `https://api.tvmaze.com`. It returns JSON, needs no key, and allows CORS, so no back-end server is needed. A single show page can be built from one embedded call, which keeps the app fast and well inside the rate limit.

**Endpoints the app uses**

| Purpose | Endpoint | Used for |
| --- | --- | --- |
| Fuzzy search | `/search/shows?q=:query` | Results list with match scores when a name is ambiguous |
| Best single match | `/singlesearch/shows?q=:query` | "I'm feeling lucky" lookup; supports `embed` |
| Full show profile | `/shows/:id?embed[]=episodes&embed[]=cast&embed[]=nextepisode` | Main show page in one request |
| Seasons | `/shows/:id/seasons` | Season list with episode counts and dates |
| Episodes | `/shows/:id/episodes?specials=1` | Episode guide, optionally with specials |
| Single episode | `/shows/:id/episodebynumber?season=:s&number=:n` | Jump straight to an episode |
| Crew | `/shows/:id/crew` | Creators, producers, writers |
| Alternative titles | `/shows/:id/akas` | Titles used in other countries |
| Images | `/shows/:id/images` | Posters, banners and backgrounds for a gallery |
| External ID lookup | `/lookup/shows?imdb=:id` (or `thetvdb`, `tvrage`) | Find a show from an IMDb link |
| Person | `/people/:id` and `/people/:id/castcredits?embed=show` | Actor pages and "also appeared in" |
| Schedule | `/schedule?country=GB&date=YYYY-MM-DD` and `/schedule/web` | "On tonight" view for broadcast and streaming |

**Key show fields to display:** name, image, summary, genres, status (Running, Ended, To Be Determined), premiered and ended dates, runtime, language, type, network or web channel, schedule (days and time), rating average, official site, and external IDs (IMDb, TheTVDB).

**Rules the app must follow**

- **Rate limit:** at least 20 calls per 10 seconds per IP. On HTTP 429, wait briefly and retry with back-off.
- **Connections:** reuse one `requests.Session` and set a descriptive User-Agent, e.g. `ShowScout/1.0 (github.com/<user>/showscout)`.
- **Caching:** TVmaze responses are cached server-side for up to 60 minutes, so a local cache of around an hour loses nothing. Image URLs change when the image changes, so images can be cached indefinitely.
- **Missing data:** `image`, `rating.average`, `network` and `summary` can all be `null`. Every field must have a fallback.
- **Licence:** data is CC BY-SA 4.0. Show a visible "Data from TVmaze" credit linking back to the show's TVmaze page on every result.
- **Out of scope:** the user-level API (watchlists, votes) needs a TVmaze Premium account, so the app keeps its own watchlist locally instead.

## Core features (MVP)

The MVP is one search box and one show page. Everything below must work before any extra feature is started.

1. **Search**
   - Text box with search on Enter; trims whitespace and rejects empty input.
   - Calls `/search/shows` and lists up to 10 matches with poster thumbnail, name, premiere year, network and match score.
   - If only one strong match comes back, open it directly.
   - Friendly message when nothing matches, with a suggestion to check spelling.
2. **Show overview**
   - Poster, title, genres as tags, status badge, rating out of 10, runtime, language and premiere and end dates.
   - Network or streaming service with country, and the airing schedule (for example "Tuesdays at 21:00").
   - Summary with HTML tags stripped.
   - Links to the official site, IMDb and the TVmaze page.
3. **Next and previous episode**
   - Shows the next episode's title, season and episode number, and air date converted to the user's local time zone.
   - For ended shows, shows the final episode instead.
4. **Seasons and episodes**
   - One expandable section per season with episode count and date range.
   - Each episode shows number, title, air date, runtime, rating and summary.
5. **Cast**
   - Grid of the main cast: actor photo, actor name and character name.
6. **Attribution and errors**
   - "Data from TVmaze" credit on every page.
   - Clear messages for no network, timeouts and rate limiting, never a raw stack trace.

## Extra features

These go beyond the basic lookup and are ranked by value against effort. Phase 2 items are recommended for the first release after the MVP; Phase 3 items are stretch goals.

| Feature | What it does | TVmaze source | Phase | Effort |
| --- | --- | --- | --- | --- |
| Episode ratings chart | Line chart of rating per episode, coloured by season, to show where a show peaks or dips | Episodes list (`rating.average`) | 2 | Low |
| Watchlist | Save shows locally; list shows next air date for each and flags new episodes | Show + `nextepisode` embed | 2 | Medium |
| Show stats panel | Total episodes, seasons, total runtime in hours, average rating, years on air | Episodes + seasons | 2 | Low |
| "Binge time" calculator | Hours to watch the whole show, or from a chosen episode to the latest | Episode runtimes | 2 | Low |
| Recent searches | Last 10 searches as one-click chips | Local session state | 2 | Low |
| On tonight | Today's schedule for a chosen country, split into broadcast and streaming | `/schedule`, `/schedule/web` | 2 | Medium |
| Cast explorer | Click an actor to see their other shows | `/people/:id/castcredits` | 3 | Medium |
| Image gallery | Posters, banners and backgrounds in a carousel | `/shows/:id/images` | 3 | Low |
| Compare shows | Two shows side by side: rating, seasons, runtime, status, genres | Two show calls | 3 | Medium |
| IMDb link lookup | Paste an IMDb URL or ID to open the show | `/lookup/shows?imdb=` | 3 | Low |
| Export | Download the episode guide as CSV or the show profile as Markdown | Data already loaded | 3 | Low |
| Calendar export | Add upcoming episodes of watchlist shows to an `.ics` calendar file | `nextepisode`, episodes | 3 | Medium |
| Dark and light theme | Follow the system theme with a manual toggle | None | 3 | Low |
| Offline mode | Serve recently viewed shows from the local cache with an "offline" banner | Local cache | 3 | Medium |

## Architecture and project structure

The app is split into layers so the UI can change (Streamlit, CLI or later a desktop app) without touching the API code, and so each layer can be tested on its own.

&#91;embedded content: ShowScout architecture · 4 layers, cache and storage\]

Requests flow left to right: the UI asks the service layer for a show, the service layer asks the single TVmaze client, and the client checks the cache before calling the API. Only `client.py` knows TVmaze URLs.

**Project structure**

```
showscout/
├── .github/
│   ├── workflows/ci.yml          # lint, type check, tests
│   └── copilot-instructions.md   # conventions for Copilot
├── src/showscout/
│   ├── __init__.py
│   ├── app.py                    # Streamlit UI
│   ├── cli.py                    # optional terminal UI
│   ├── client.py                 # TVmaze HTTP client
│   ├── models.py                 # pydantic models
│   ├── services.py               # show profile, stats, binge time
│   ├── storage.py                # watchlist persistence
│   └── utils.py                  # HTML stripping, time zones
├── tests/
│   ├── fixtures/                 # saved TVmaze JSON responses
│   ├── test_client.py
│   ├── test_models.py
│   └── test_services.py
├── pyproject.toml
├── README.md
└── LICENSE
```

**Client interface** (the functions the rest of the app calls)

- `search_shows(query) -> list[SearchResult]`
- `get_show(show_id, embed=("episodes", "cast", "nextepisode")) -> Show`
- `get_seasons(show_id) -> list[Season]`
- `get_crew(show_id) -> list[CrewCredit]`
- `get_schedule(country, date, web=False) -> list[ScheduleItem]`
- `lookup_by_imdb(imdb_id) -> Show | None`

## Non-functional requirements and testing

| Area | Requirement |
| --- | --- |
| Performance | Show page loads in under 2 seconds uncached and under 0.5 seconds cached |
| Resilience | 5-second request timeout; up to 3 retries with exponential back-off on 429 and 5xx |
| Rate limiting | Client-side throttle keeps calls under 20 per 10 seconds |
| Data handling | Every optional field has a fallback (placeholder poster, "Not rated", "Unknown network") |
| Security | No secrets in the repo; user input is URL-encoded, never built into URLs by string concatenation |
| Accessibility | Images carry alt text; status is shown as text, not colour alone |
| Maintainability | Type hints throughout; docstrings on public functions; ruff and mypy pass in CI |
| Logging | `logging` module at INFO, with API errors at WARNING; no `print` debugging left in |

**Testing approach**

- **Unit tests** for the API client using `responses` to mock TVmaze, covering success, 404, 429 with retry, timeout and malformed JSON.
- **Model tests** feeding saved JSON fixtures (a running show, an ended show, a show with no image or rating) through the pydantic models.
- **Service tests** for calculated values such as binge time, average rating and time-zone conversion.
- **Smoke test** marked `@pytest.mark.live` that hits the real API for one known show; excluded from CI by default.
- **Manual test script** in the README listing searches to try: a typo ("breking bad"), an ambiguous title ("The Office"), a show with specials, and a show with no next episode.

## Working with GitHub Copilot

Copilot speeds up the build most when it is given context first and its output is checked against tests. Treat it as a fast junior pair: good at boilerplate, models and tests; weaker at API details it has not seen.

- **Give it the contract first.** Paste a trimmed sample of real TVmaze JSON into a fixtures file before asking Copilot to write the pydantic models, so it matches the actual field names.
- **Write the docstring, then let it complete.** A clear function signature and docstring (inputs, outputs, errors raised) produces far better suggestions than a vague comment.
- **Add a repo instructions file.** Create `.github/copilot-instructions.md` stating the conventions: Python 3.12, type hints, pydantic models, `requests.Session` from `client.py` only, pytest with `responses`, ruff formatting.
- **Use Copilot Chat for tests.** Ask it to generate edge-case tests for each client method (null image, 404, 429), then read and keep the ones that test real behaviour.
- **Check every endpoint it writes** against the TVmaze docs; it may invent parameters or field names.
- **Small commits.** Commit after each working feature with a clear message so a bad suggestion is easy to roll back.
- **Review in pull requests.** Open a PR per feature, even when working alone, and use Copilot's PR summary as a starting point for the description.

## Milestones, acceptance criteria and risks

The build runs in five stages of roughly one week each part-time; each ends with a merged pull request and passing CI.

1. **Set-up:** repo, virtual env, Copilot, CI pipeline, project skeleton, saved JSON fixtures.
2. **Data layer:** API client with session, cache, retries and throttle; pydantic models; unit tests at 80% coverage.
3. **MVP UI:** search, results list, show overview, next episode, seasons and episodes, cast, attribution.
4. **Phase 2 features:** ratings chart, stats panel, binge time, watchlist, recent searches, on tonight.
5. **Polish and release:** error states, README with screenshots and demo GIF, tagged `v1.0` release, optional deploy to Streamlit Community Cloud.

**Acceptance criteria for v1.0**

- [ ] Searching "breking bad" returns Breaking Bad as the top result.
- [ ] Searching "The Office" lists both the UK and US versions with years and networks.
- [ ] A running show displays its next episode with a local air time.
- [ ] An ended show displays its final episode and "Ended" status.
- [ ] A show with no poster or rating displays placeholders and no errors.
- [ ] Pulling the network cable shows a friendly error, not a traceback.
- [ ] Every result page shows a working TVmaze credit link.
- [ ] CI passes ruff, mypy and pytest with at least 80% coverage on `client.py` and `models.py`.
- [ ] A new developer can clone, install and run the app from the README in under 10 minutes.

**Risks**

| Risk | Impact | Mitigation |
| --- | --- | --- |
| TVmaze changes or removes a field | Page sections break | Pydantic models with optional fields; fixture tests flag changes |
| Rate limiting during heavy use (e.g. watchlist refresh) | Missing data, HTTP 429 | Cache, throttle, back-off; refresh watchlist sequentially |
| Copilot suggests wrong endpoints or fields | Silent bugs | Fixtures from real responses; tests for every client method |
| Licence attribution missed | Breach of CC BY-SA terms | Credit built into the shared page footer component |
| Scope creep from extra features | MVP delayed | Phase 2 and 3 tracked as GitHub issues, started only after MVP sign-off |
