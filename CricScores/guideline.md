# CricScores: project guidelines

How to work on the Cricket Score Monitor so it stays consistent, testable and easy to hand over. [AUTOMATION_DEFINITION.md](AUTOMATION_DEFINITION.md) says what the monitor must do (Part 1 of the workshop). This file says how the code is organised and how to extend it.

The workshop's closing point applies to everything here: someone else should be able to change the settings, test the monitor and look after it without asking you how it works.

## 1. How the parts fit together

One run is a straight line of stages. Each stage takes plain data from the stage before and hands plain data to the next:

```text
cricket_monitor.py   parse options -> build settings -> configure logging -> run()
                                                                             |
settings.py   Settings (defaults <- config.json <- command line), validated  |
espn_client.py   GET scoreboard JSON  <--------------------------------------+
parser.py        JSON -> Scoreboard(matches: tuple[Match, ...])
rules.py         keep the matches that pass every enabled rule
report.py        write the report file (format chosen by its extension)
log_setup.py     where log messages go (console + automation.log)
```

| File | Put here | Keep out |
|---|---|---|
| `cricket_monitor.py` | Command-line options, the order of stages, exit codes, top-level error handling | Any real work: call the package instead |
| `cricscores/settings.py` | The `Settings` record, loading the config file, validation | Network, report formatting |
| `cricscores/espn_client.py` | Every ESPN URL and HTTP detail; turning HTTP failures into `ApiError` | JSON field names, `Match` records |
| `cricscores/parser.py` | Every ESPN JSON field name; building `Match` records | HTTP, filtering, formatting |
| `cricscores/models.py` | The frozen records passed between stages | Logic beyond tiny derived properties |
| `cricscores/rules.py` | Business rules and the rule registry | Formatting, network |
| `cricscores/report.py` | Report formats and writing the file safely | Filtering, network |
| `cricscores/log_setup.py` | Log handlers and formats | Log messages (those belong in the module doing the work) |
| `cricscores/errors.py` | Exceptions with messages written for the user | |
| `tests/` | Unit tests, helpers and saved ESPN responses | Network calls |

Two rules keep the stages independent:

- Only `espn_client.py` knows URLs, and only `parser.py` knows JSON field names. When ESPN changes something, the fix is in one of those two files.
- Rules and reports work on `Match` records, never on raw JSON. A new rule or format never needs to read the API.

## 2. Where each workshop part went

All eight parts are built. When you change a behaviour, this shows where its code lives. `WORKSHOP_NOTES.md` records what each part built and why.

| Part | What it built | Where |
|---|---|---|
| 1 Define | The worksheet | `AUTOMATION_DEFINITION.md` |
| 2 Starting script | Fetching the scoreboard and showing basic match details | `espn_client.py`, `parser.py`, `report.py`, `cricket_monitor.py` |
| 3 Process data | Innings (runs, wickets, overs), winner, venue, home side first; readable scores; the text report | `parser.py`, `report.py` |
| 4 Business rules | Rules R1 to R5 and their settings | `rules.py`, `settings.py` |
| 5 Configuration | `load_settings` and `config.json` | `settings.py`, `config.json` |
| 6 Test and validate | Unit tests for every case in worksheet section 8; `test.py` writing `test_results.txt` | `tests/`, `test.py` |
| 7 Logging | The run's log events; errors logged even when the configuration can't be read | `cricket_monitor.py`, `log_setup.py` |
| 8 Documentation | Full `README.md` | `README.md` |

## 3. Extending the monitor

### Add a business rule

1. If the rule needs a setting, add it to `Settings` with a default that switches the rule off, and check it in `validate()`.
2. Write the rule at the end of `rules.py`. For example, a rule that keeps only one format, switched on by a new `match_format` setting:

   ```python
   @rule("format", "Only {s.match_format} matches", enabled=lambda s: bool(s.match_format))
   def is_format(match: Match, ctx: RuleContext) -> bool:
       return match.match_format.casefold() == ctx.settings.match_format.casefold()
   ```

   The description may use `{s.<setting>}`; the report's `Rules:` line fills it in.

3. Use `ctx.now` and `ctx.today`, never `datetime.now()`, so all rules agree on the time and tests can fix it.
4. Add tests: one where the rule keeps a match, one where it drops one, and one with the rule switched off.
5. Add the rule to worksheet section 6 and to the README.

Nothing else changes: `apply_rules` and the report header pick up registered rules automatically.

### Add a setting

Add a field with a default to `Settings`, check it in `validate()`, add a row to worksheet section 3 and to the README, and add a test for a bad value. If it's a path, resolve it in `resolve_paths()`. If people will want to change it for a single run, add a command-line option in `parse_args()` and pass it through `with_overrides()`.

### Add a report format

Write a function `(matches, info) -> str` in `report.py` and decorate it with `@writer(".json")`. Setting `output_file` to `cricket_report.json` then uses it. `write_report` already handles folders and safe replacement.

### Add an API call

Add a method to `EspnClient` that calls `self._get_json(...)`, so it gets the timeout, the User-Agent and the error handling. Add a parser function for its JSON, and save a real response in `tests/fixtures` (see its README) before writing the parser.

### Add a field to a match

Add it to the record in `models.py` with a default, fill it in `parser.py`, and add a row to worksheet section 5 with its JSON path.

## 4. Working with the ESPN API

- The endpoints are unofficial. Expect fields to go missing: read with `.get()` and a fallback, and never index JSON directly in a way that can crash on one odd match. Skip a bad match with a warning; don't fail the whole run.
- League IDs change between series. Run `py cricket_monitor.py --list-competitions` for current IDs before deciding a 404 is a bug.
- The header feed and the scoreboard describe the same thing in different shapes (see `tests/fixtures/README.md`). Write a separate parser for each.
- Use `score` text for display and `linescores` for numbers. Only linescores with `isBatting: true` belong to that team.
- Overs are cricket notation, not decimals: England's 28 overs at lunch arrive as `28.0`, and `28.4` would mean 28 overs and 4 balls.
- `?dates=YYYYMMDD` takes one day; a range returns 404.
- Be a light user: one scoreboard call per run is normal. Don't loop or retry rapidly.
- Times from ESPN are UTC (`2026-12-17T08:00Z`, sometimes without seconds). Store them timezone-aware, and convert to the configured zone only for display and for "today".

## 5. Errors and logging

- Raise a `MonitorError` subclass (`ConfigError`, `ApiError`, `LeagueNotFoundError`) for anything the user can fix. Its message should say what's wrong and what to do: "league_id must be a number such as 24198", not "invalid value". `main()` logs it and exits with code 1, without a traceback.
- Anything else is a bug, and its traceback should show.
- Each module logs through `log = logging.getLogger(__name__)`. Only `log_setup.py` configures handlers: the console shows warnings and errors, and the log file shows everything from `log_level` up.
- When the configuration can't be read, `main()` logs the problem to `automation.log` in the project folder, because the configured log file isn't known.
- Levels: `INFO` for the events in worksheet section 7, `WARNING` for something skipped or surprising (a bad match, a team filter that matched nothing), `ERROR` for a failed run, `DEBUG` for detail such as URLs.
- Don't log whole API responses. Log counts, IDs and short descriptions.

## 6. Code style

- Python 3.10 or later. Start each module with a docstring saying what it's for, then `from __future__ import annotations`.
- Type hints on every function signature. Pass `Match` and the other records between stages, not dicts.
- Settings and records are frozen dataclasses. Make changed copies with `dataclasses.replace()`.
- Keep functions short and pure where possible: the parser, rules and formatters take data and return data, which makes them easy to test.
- Name private helpers with a leading underscore.
- No hard-coded league IDs, team names or file names in code. They belong in `Settings` defaults or `config.json`.
- Dependencies: `requests` only (already in the repository's `requirements.txt`). Ask before adding another.
- Lint before committing (install once with `py -m pip install ruff`):

  ```powershell
  py -m ruff check --select F,E9,B,I --ignore B904 CricScores
  ```

## 7. Testing

Run from the `CricScores` folder before every commit:

```powershell
py -m unittest discover -s tests -t . -v
```

- Tests never use the network. Use `tests/helpers.py`: `load_fixture()` for saved ESPN responses and `fake_session()` for a stand-in HTTP session.
- Use the fixtures to cover the awkward cases: a team yet to bat, four innings, a chase with a target, an empty out-of-season event and a 404.
- Fix the time in tests with a `RuleContext` built from a fixed `datetime`, so tests about "today" pass on any day.
- Every new rule, setting, format or parser field gets a test. Every bug fix gets a test that would have caught it.
- Tests that change a registry (`RULES`, `WRITERS`) must restore it afterwards (see `tests/test_framework.py`).
- `py test.py` runs the unit tests and then live checks against ESPN for the checklist in worksheet section 10, and writes `test_results.txt`. It runs a copy of the monitor in a temporary folder, so it never touches the project's own report or log. Run it before handing over a change, and whenever ESPN may have changed something.

## 8. Files the monitor creates

`cricket_report.txt`, `automation.log` and `test_results.txt` are outputs. They are workshop deliverables, so commit one good example of each at the end of the workshop, but don't commit the ones from everyday development runs. They contain only public sports data.

## 9. Git

- Work on a branch, not `main`: `feature/<name>`, `fix/<name>`. One workshop part per commit (or more) keeps the history easy to follow.
- Commit messages: a one-line summary in the imperative ("Add team filter rule"), then a blank line and detail if needed.
- When a change alters behaviour, update `AUTOMATION_DEFINITION.md`, this file and `README.md` in the same commit.
- Never commit `.env` files, credentials or editor settings. The monitor needs no API key; if a future data source does, read it from an environment variable.
