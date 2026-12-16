# ShowScout 2

A TV discovery app built with Dash and the free [TVmaze API](https://www.tvmaze.com/api) (no key needed).
It replaces the single-file `TV_Maze/showscout.py` with a layered app and a lot more to do.

## Run it

```powershell
python -m pip install -r requirements.txt     # dash, plotly, requests (from the repo root)
python TV_Maze_v2/app.py
```

Open <http://localhost:8052>. Set the `PORT` environment variable to use another port.

### Optional: where to watch

The show page can list the services that stream, rent or sell a show in the UK. TVmaze doesn't have
that data, so it comes from [TMDB](https://www.themoviedb.org/) (powered by JustWatch). Get a free key at
<https://www.themoviedb.org/settings/api> and set it before starting the app:

```powershell
$env:TMDB_API_KEY = "your key or API read access token"
python TV_Maze_v2/app.py
```

Or put `TMDB_API_KEY=your-token` in `TV_Maze_v2/.env`. Git ignores that file, so the token stays out of the
public repo. A real environment variable takes priority over the file.

Without a key the app works as before. Shows made by a streaming service still show that service as their original home.
The card loads after the rest of the page, so a slow TMDB never holds the page up. After a TMDB error it
isn't called again for 5 minutes.

## What's in it

| Page | What you get |
| --- | --- |
| **Discover** `/` | Full-bleed hero search, a "Spotlight" show from today's UK schedule, rails for your watchlist (with live countdowns), popular UK TV today, streaming today, and recently viewed |
| **Search** `/search?q=` | Fuzzy search with a featured top match, posters, status, genres, rating, match strength and one-click watchlist. Paste an IMDb link or `tt…` id to jump straight to a show. A single match opens directly |
| **Show** `/show/<id>` | Cinematic backdrop hero, then tabs: **Overview** (stats, next or final episode with a live countdown, best and worst episodes, ratings trend chart, season × episode heatmap, binge calculator, where to watch in the UK, details, top cast, alternative titles), **Episodes** (season pills, instant filter, stills, ratings, "Upcoming" tags), **Cast & crew**, and **Gallery** |
| **Person** `/person/<id>` | Cast explorer: bio facts and every show they've appeared in, with character names |
| **Tonight** `/tonight` | TV guide by country (10 countries) or worldwide streaming, from yesterday to 6 days ahead, grouped by local time |
| **Watchlist** `/watchlist` | Saved shows grouped into *Airing this week*, *Coming later* and *No upcoming episodes*, with an `.ics` calendar export |
| **Charts** `/charts` | Every rated show on TVmaze ranked five ways (top rated, most popular, hidden gems, long runners, fresh picks), filtered by mood, genre, region and status. Top-three podium, a reason to watch on every show, episode counts and binge time, and a *Surprise me* button |
| **Compare** `/compare?a=&b=` | Head-to-head table (winners highlighted, shared genres marked) and both shows' episode ratings on one chart |

Also:

- Every view has its own URL, so the back button works and links can be shared.
- Dark and light themes. It follows your system setting on first visit and remembers your choice.
- Press `/` to search and `Esc` to leave the search box.
- Export an episode guide (`.csv`), a show profile (`.md`) or upcoming episodes (`.ics`).
- The watchlist, recent searches and history are stored in browser `localStorage`. There's no account.

## Architecture

See [ARCHITECTURE.md](ARCHITECTURE.md) for a diagram of how the parts connect.

```
TV_Maze_v2/
├── app.py          Creates the Dash app and runs it
├── layout.py       Page shell: top bar, main area, footer, theme-before-paint script
├── callbacks.py    Every callback: URL router, search, watchlist, exports, binge, compare
├── views/          One module per page; each page function returns (title, layout)
│   ├── home.py, search.py, show.py, person.py, tonight.py, watchlist.py, compare.py, rankings.py (the charts)
│   └── watch_card.py   The where-to-watch card on the show page
├── components.py   Reusable UI pieces: cards, rails, badges, page header, links
├── charts.py       Plotly figures (ratings trend, heatmap, comparison)
├── services.py     Pure helpers: formatting, stats, binge maths, watchlist records, CSV/MD/ICS export
├── client.py       The only module that knows TVmaze URLs
├── watch.py        Optional TMDB client for UK where-to-watch data (fails soft)
├── catalogue.py    Builds the charts from TVmaze's full show index in the background; saved in .cache/
├── cache.py        Thread-safe in-memory cache with expiry, shared by both clients
├── config.py       All constants and settings in one place (secrets come from .env)
├── test.py         QA checklist run that saves a dated results file
├── assets/         styles.css (design tokens + both themes), app.js (shortcuts, countdowns, filter)
└── tests/          unittest suites for services, cache, clients, pages and callbacks (no network needed)
```

`client.py` follows the TVmaze rules from the brief:

- One shared `requests.Session` with a descriptive User-Agent.
- A 1-hour in-memory cache.
- A rolling rate limiter that stays under 20 calls per 10 s.
- Retries with exponential back-off on 429 and 5xx responses.
- Friendly `TVMazeError` messages instead of tracebacks.

A show page is built from **one** request that embeds episodes, cast, crew, seasons, images, AKAs and the next and previous episodes.

## The charts catalogue

TVmaze has no "top rated" endpoint, so the charts are built from its full show index (about 390 pages).
The first time the app starts, a background thread reads the index at TVmaze's rate limit (about 4 minutes and
130 MB of downloads), keeps the roughly 12,000 rated shows, and saves them to `TV_Maze_v2/.cache/catalogue.json`
(about 8 MB, ignored by git). The charts page fills in while this runs. After that the catalogue loads instantly and
is rebuilt in the background once a week. Delete the file to force a rebuild.

## Tests

```powershell
python -m unittest discover -s TV_Maze_v2/tests -v
```

## Data licence

Show data comes from TVmaze under CC BY-SA 4.0. Every page links back to TVmaze.
Where-to-watch data comes from JustWatch via TMDB. The card credits both, and when a TMDB key is set the footer shows
TMDB's required notice: "This product uses the TMDB API but is not endorsed or certified by TMDB."
