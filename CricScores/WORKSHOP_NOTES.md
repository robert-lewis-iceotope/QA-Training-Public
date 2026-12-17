# Workshop notes

Working notes for each part of Workshop 2: what was built, how it was checked, and the answers to the review questions. Part 1 has its own file, [AUTOMATION_DEFINITION.md](AUTOMATION_DEFINITION.md).

## Part 2: Use AI to generate a starting script

The brief asks for code that calls the ESPN cricket API, retrieves the JSON and displays basic match information. The code was generated with Claude Code in VS Code rather than Copilot; the review questions apply in the same way.

### What was built

| File | Change |
|---|---|
| `cricscores/parser.py` | `parse_scoreboard` turns the scoreboard JSON into `Match` records: teams, ESPN's score text, format, start time, state, status and summary |
| `cricscores/report.py` | `format_match` shows one match in the layout from the worksheet (section 7) |
| `cricket_monitor.py` | `run()` now shows the matches on the console before writing the report |
| `tests/test_parser.py`, `tests/test_display.py` | 16 new tests, using the saved ESPN responses (51 tests in all) |

The HTTP call itself (`espn_client.get_scoreboard`) was already in the groundwork.

### Run on 17 December 2026

```text
> py cricket_monitor.py --league 24198
England tour of South Africa 2026/27: 1 match

South Africa v England (1st Test)
South Africa (yet to bat) v England 136/0 (28 ov)
Status: Lunch
England won toss & batted

ERROR: Not built yet: Part 3: build the plain-text report
```

The run ends with exit code 3 because the report file is Part 3. The same command with `--league 8828` (Plunket Shield) showed three matches, including four-innings scores such as `Canterbury 303 & 72/1 (17.4 ov, target 72) v Wellington 235 & 139`. With `--league 8048` (the IPL, out of season) it showed `Indian Premier League: 0 matches` without an error.

### Review

#### The API URL, and where the league ID comes from

`https://site.api.espn.com/apis/site/v2/sports/cricket/24198/scoreboard` breaks down like this:

| Part | Meaning |
|---|---|
| `https://site.api.espn.com` | The API behind ESPN's own website. It isn't documented or supported for outside use, so it can change without notice. |
| `/apis/site/v2` | Version 2 of that API |
| `/sports/cricket` | The sport |
| `/24198` | The league ID: ESPN's number for one competition, here the England tour of South Africa 2026/27. Cricket uses a new number for most series, unlike football's fixed codes such as `eng.1`. |
| `/scoreboard` | What we want: the competition's matches with their scores |
| `?dates=20261226` (optional) | One day's matches instead of the current ones |

The league ID comes from the header feed (`https://site.web.api.espn.com/apis/personalized/v2/scoreboard/header?sport=cricket`), which lists every competition being played now. `py cricket_monitor.py --list-competitions` prints it as a table. In the code, the URL template is `SCOREBOARD_URL` in `espn_client.py`, and the ID comes from the settings (`--league` now, `config.json` from Part 5). The settings only accept digits, so a bad ID can't change the rest of the URL.

#### The requests library

`requests` is the standard third-party library for HTTP in Python (listed in the repository's `requirements.txt`). The monitor uses four parts of it:

- `requests.Session()`: keeps the connection open between calls and holds headers sent with every request. The monitor sets a `User-Agent` there so ESPN can see what is calling.
- `session.get(url, params=..., timeout=...)`: sends the request. `params` builds the query string (`?dates=20261226`). `timeout` is the number of seconds to wait; without it, `requests` can wait forever.
- `response.status_code` and `response.json()`: 200 means success and 404 means ESPN doesn't know the league ID. `.json()` turns the body into Python dicts and lists.
- Exceptions: `requests.Timeout` and `requests.ConnectionError`, both under `requests.RequestException`. `EspnClient` turns these and any non-200 status into `ApiError` or `LeagueNotFoundError`, with messages that say what to do.

The session is passed in when the client is created, so tests can hand it a fake and never touch the network.

#### The JSON response

A trimmed copy of the response for the 1st Test, at lunch on day 1:

```json
{
  "leagues": [{ "id": "24198", "name": "England tour of South Africa 2026/27",
                "calendar": ["2026-12-09T00:00:00Z", "2026-12-17T00:00:00Z", "..."] }],
  "events": [{
    "id": "1525671",
    "name": "South Africa v England",
    "competitions": [{
      "description": "1st Test",
      "date": "2026-12-17T08:00Z",
      "class": { "generalClassCard": "Test" },
      "venue": { "fullName": "The Wanderers Stadium, Johannesburg" },
      "status": { "session": "Day 1", "summary": "England won toss & batted",
                  "type": { "state": "in", "description": "Lunch" } },
      "competitors": [
        { "homeAway": "home", "winner": "false", "score": "",
          "team": { "displayName": "South Africa", "abbreviation": "SA" },
          "linescores": [{ "period": 1, "runs": 0, "wickets": 0, "overs": 28.0, "isBatting": false }] },
        { "homeAway": "away", "winner": "false", "score": "136/0 (28 ov)",
          "team": { "displayName": "England", "abbreviation": "ENG" },
          "linescores": [{ "period": 1, "runs": 136, "wickets": 0, "overs": 28.0, "isBatting": true }] }
      ]
    }]
  }]
}
```

The response is a dict with four top-level keys: `leagues`, `teams`, `events` and `provider`. Each item in `events` is a match. The match detail is inside `competitions[0]`, and each side is an item in `competitors`. Things to notice:

- The score comes twice: as ready-made text in `score`, and as numbers in `linescores`. Part 2 uses the text. Part 3 reads the numbers, which need care: South Africa's row of zeros covers the 28 overs they spent fielding, and only `isBatting: true` rows are a team's own innings.
- `winner` is the string `"false"`, not the boolean `false`.
- Times are in UTC and have no seconds.
- Out of season, `events` can be `[{}]`, a list holding one empty object.

#### The generated code

The flow for one run:

1. `EspnClient.get_scoreboard("24198")` fetches the JSON (`espn_client.py`).
2. `parse_scoreboard(data, "24198")` builds a `Scoreboard` holding `Match` records (`parser.py`). `_parse_event` reads one match, `_parse_team` one side, `_parse_state` maps `"in"` to `MatchState.IN_PROGRESS`, and `_parse_time` turns `"2026-12-17T08:00Z"` into a timezone-aware `datetime`.
3. `apply_rules` keeps the matches that pass the business rules. There are none yet, so every match is kept.
4. `show_matches` prints each match with `format_match` (`cricket_monitor.py`, `report.py`).
5. `write_report` is still a stub, so the run stops with exit code 3.

Choices worth knowing about:

- Every field is read with `.get()` and a fallback, so a missing field gives an empty value instead of a crash.
- A match that can't be read at all (no ID, an unreadable start time, a list where an object should be) is skipped and logged as a warning. The rest of the competition is still shown.
- An unknown state, such as a future `"postponed"`, becomes `MatchState.UNKNOWN` rather than an error.
- `"Z"` is replaced with `"+00:00"` before parsing the time, because Python 3.10 can't read `"Z"`.
- A team with no score text is shown as `(yet to bat)`. A fixture that hasn't started shows its start time instead of scores.

Known gaps, left for Part 3:

- Runs, wickets and overs aren't extracted as numbers yet. The display relies on ESPN's text.
- `(yet to bat)` would be wrong for a team that never batted in a finished match, such as one abandoned after one innings.
- The order of the teams is ESPN's list order. It has matched the match name so far, but nothing checks that.
- The winner and venue aren't read, and the report file isn't written.

#### What prompt improvements could produce better code?

The prompt for this part was "Now complete part 2". That worked only because the groundwork, the worksheet and the saved responses were already in the project for the AI to read. A short prompt given cold, such as "write Python to get cricket scores from ESPN", tends to produce code that hard-codes a league ID, sets no timeout, indexes the JSON directly (and so crashes on the empty `{}` event), and guesses at field names such as `runs` on the competitor.

Better prompts:

- Give the exact endpoint, an example ID, and the fact that IDs change between series.
- Paste a real response, or point to one in `tests/fixtures`, so the field names come from the data rather than a guess.
- Show the output wanted, as an example, not a description.
- State the constraints: Python 3.10 or later, `requests` only, a timeout, no hard-coded IDs, small functions with type hints.
- Say how errors should be handled: a 404, no network, an empty event.
- Ask for tests that don't use the network.
- Ask the AI to list the assumptions it made and anything it wasn't sure of.

For example:

```text
In CricScores/cricscores/parser.py, write parse_scoreboard(data, league_id) for
the ESPN cricket scoreboard JSON in tests/fixtures/scoreboard_24198_test_match.json.
Return the Scoreboard and Match records in models.py. For each match, read the
team names, the "score" text, status.type.state and description, and
status.summary. Use .get() with fallbacks, skip empty events ({}), and log and
skip any match you can't read rather than failing. Then write
report.format_match to print a match like this:

  South Africa v England (1st Test)
  South Africa (yet to bat) v England 136/0 (28 ov)
  Status: Lunch
  England won toss & batted

Add unittest tests using the fixtures (no network). Python 3.10+, requests only.
Finish by listing any assumptions about the JSON.
```

## Part 3: Process match data

The brief asks for both teams, the match status, each team's score (runs, wickets and overs) and the result or summary, shown in a readable format such as `England 325/7 (50 ov) v Australia 326/5 (48.2 ov)`.

### What was built

| File | Change |
|---|---|
| `cricscores/parser.py` | Reads each team's innings from `linescores` (runs, wickets, overs), the winner, the venue, the session ("Day 1") and the league's match days. Puts the home side first. |
| `cricscores/models.py` | `Innings.all_out` and `Innings.declared`; a `session` field on `Match` |
| `cricscores/report.py` | `format_match` builds each score from the innings numbers; `format_team`, `format_innings`, `format_overs` and `zone_label` do the pieces. `text_report` writes the report file. |
| `cricket_monitor.py` | The console header says which time zone the times are in; the report lists the teams found when no match passes the rules |
| `tests/test_parser.py`, `tests/test_display.py` | 21 new tests (72 in all), including a full run that writes a real report file |

The monitor now runs end to end: it writes `cricket_report.txt` and exits with code 0.

### Does the score arrive as text or as separate fields?

Both. For England at lunch on day 1 of the 1st Test, the competitor has:

```json
"score": "136/0 (28 ov)",
"linescores": [{ "period": 1, "runs": 136, "wickets": 0, "overs": 28.0, "isBatting": true }]
```

The monitor builds the score from the numbers in `linescores` and keeps the text only as a fallback, for these reasons:

- The numbers can be used by rules. Option D in Part 4 ("innings totals of 300 or more") needs `runs` as a number, not text to pick apart.
- The text isn't consistent between formats. A T20 chase reads `4/0 (1/20 ov, target 158)`, a finished T20 innings reads `157/8` with no overs at all, and a Test reads `127 & 253/7 (96 ov, target 282)`, with overs for the last innings only.
- Built from the numbers, every innings follows one pattern, the one in the brief.

The catch is the one recorded in the worksheet. Every team has a linescore row for every innings of the match, so before South Africa had batted, their only row read 0/0 from 28 overs: England's overs. Only rows with `isBatting: true` belong to the team, and the parser reads only those.

### How scores are shown

| Situation | ESPN's text | Shown as |
|---|---|---|
| Batting now (1st Test) | `136/0 (28 ov)` | `England 136/0 (28 ov)` |
| Not batted yet | `""` | `South Africa (yet to bat)` |
| Finished without batting | `""` | `(did not bat)` |
| All out | `303` | `303 (102.3 ov)` |
| Declared | (no example captured) | `450/8d (130 ov)` |
| Four innings | `303 & 72/1 (17.4 ov, target 72)` | `303 (102.3 ov) & 72/1 (17.4 ov)` |
| T20, completed innings | `157/8` | `157/8 (20 ov)` |
| T20 chase | `4/0 (1/20 ov, target 158)` | `4/0 (1 ov)` |

Overs keep cricket notation: `28.0` is shown as `28`, and `17.4` stays `17.4` (17 overs and 4 balls).

### Run on 17 December 2026

```text
> py cricket_monitor.py --league 24198
England tour of South Africa 2026/27: 1 match (times in UTC+00:00)

South Africa v England (1st Test, The Wanderers Stadium, Johannesburg, started 17 Dec 2026 08:00)
South Africa (yet to bat) v England 136/0 (28 ov)
Status: Lunch (Day 1)
England won toss & batted

Report written to ...\CricScores\cricket_report.txt
```

`cricket_report.txt` holds the same match under a header:

```text
Cricket Score Monitor
Competition: England tour of South Africa 2026/27 (league 24198)
Generated:   17 Dec 2026 10:37 UTC+00:00
Rules:       None (every match)
Matches:     1 of 1
```

With `--league 8048` (the IPL, out of season) the report says `ESPN lists no current matches for Indian Premier League.` and the run still succeeds.

### Decisions

- **Home side first.** The parser orders teams by `homeAway`, so the score line reads in the same order as the match name. Every saved response already lists the home side first, but nothing guaranteed it.
- **All out.** An innings counts as all out when ten wickets fell or ESPN's description says "all out" (which covers a side bowled out with a batter retired hurt).
- **Target dropped.** ESPN's text includes the target (`target 282`), but the summary line already says what's needed (`Central D require 29 runs`), so the numbers-only score leaves it out.
- **Session.** The status line adds the day (`Lunch (Day 1)`) while a multi-day match is in progress; ESPN clears it once the match ends.
- **Time zones.** Times are shown in the configured time zone. With no `timezone` set, Windows names the local zone "GMT Standard Time" (even in summer), so the label falls back to the UTC offset, such as `UTC+00:00`. Setting `timezone` to `Europe/London` gives `GMT` or `BST`; that setting arrives with the config file in Part 5.

### Left for later parts

- No business rules yet, so every match is reported (Part 4). When rules filter out every match, the report already lists the teams in the scoreboard, to help spot a misspelt team name.
- `automation.log` is created but stays empty until Part 7 adds the log messages.
- The winner is extracted but not shown separately, because the summary line states the result. A JSON report for other systems could include it.
- Only the competition's current matches are reported. The league's match days are now extracted (`Scoreboard.match_days`) for a later change that adds recent results and upcoming fixtures.

## Part 4: Add business rules

The brief asks for at least one of four options. All four are built, plus the "fixtures scheduled today" example from Part 1, as rules R1 to R5 in [AUTOMATION_DEFINITION.md](AUTOMATION_DEFINITION.md), section 6.

| Rule | Option | Setting | Keeps a match when |
|---|---|---|---|
| R1 Team | A | `team_filter` | Either side's full name or abbreviation equals the setting, ignoring case |
| R2 Completed | B | `match_status: "completed"` | The match has finished |
| R3 In progress | C | `match_status: "in_progress"` | The match is under way (including breaks and stumps) |
| R4 Fixtures today | Part 1 example | `match_status: "scheduled_today"` | It hasn't started and starts today in the configured time zone |
| R5 Big innings | D | `min_innings_total` | Either side has an innings of at least that many runs |

Each rule is a short function in `cricscores/rules.py`, registered with `@rule(...)` and switched on by its own setting, so with the defaults none of them filters anything. A match must pass every rule that is on. The report's `Rules:` line names the rules applied, such as `Only matches involving England`. `--team` and `--status` set the first two for a single run.

Decisions:

- The team rule compares whole names, so `England` doesn't also match `England Lions` or `England Women`. Abbreviations work (`ENG`, `SA`).
- When a team filter matches no team in the competition, the run still succeeds, but a warning names the teams that are there. This catches typos and the wrong league ID.
- "Today" is decided once per run in the configured time zone. In the tests, a fixture at 21:30 UTC counts as today in London but tomorrow in Auckland.
- R5 needs runs as numbers, which Part 3 extracted from `linescores` for this reason.

Checked against the saved Plunket Shield data: `completed` keeps the two finished matches, `in_progress` keeps the one at stumps, and `min_innings_total: 300` keeps the two matches with innings of 303 and 411.

## Part 5: Add configuration

`config.json` holds the brief's three settings and the six optional ones, using the current Test rather than the brief's example ID 8048, which has no matches in December:

```json
{
    "league_id": "24198",
    "team_filter": "England",
    "output_file": "cricket_report.txt",
    "match_status": "all",
    "min_innings_total": 0,
    "timezone": "Europe/London",
    "log_file": "automation.log",
    "log_level": "INFO",
    "request_timeout": 10
}
```

`load_settings` in `cricscores/settings.py` reads it. Settings are taken from the defaults, then the file, then command-line options. It is strict where mistakes are easy to make:

- A misspelt key (`team_fliter`) is an error that lists the valid names, not a setting silently ignored.
- Each value's type is checked against the setting (`"min_innings_total": "300"` is refused, as is `true` for a timeout). `"league_id": 24198` without quotes is accepted.
- Invalid JSON is reported with its line and column.
- File names are relative to the config file's folder, so the monitor works from any working directory.
- A byte-order mark, which Notepad can add when saving, is accepted.

A file named with `--config` must exist. The default `config.json` is optional, so `py cricket_monitor.py --league 8828` still works without one.

## Part 6: Test and validate

Two layers:

- **Unit tests** (`tests/`, 122 tests, no network). They run on saved ESPN responses and cover every row of the worksheet's error table (section 8), each rule, configuration loading and the log messages. `tests/test_monitor.py` runs the whole monitor in a temporary folder with a fake ESPN.
- **Validation run** (`py test.py`). It runs the unit tests, then runs a copy of the monitor against the live ESPN API for each case in the brief, and writes [test_results.txt](test_results.txt). The league comes from `config.json`; a second competition and a valid team are picked from what ESPN covers that day, so the checks don't go stale when a series ends.

The brief's record, from the run on 17 December 2026 (13 of 13 checks passed):

| Test | Pass/Fail | What was checked |
|---|---|---|
| API returned data | Pass | League 24198 (1 match) and a second competition, 8828 Plunket Shield (3 matches) |
| Report created | Pass | `cricket_report.txt` written with header and match details |
| Team filter worked | Pass | `England`: 1 of 1 matches, all involving England. `Atlantis XI`: 0 matches, the report lists the real teams and a warning is logged |
| Configuration loaded | Pass | League and time zone taken from `config.json`; a missing file and a misspelt key both stop the run with a clear message |
| Invalid league ID handled | Pass | 99999999: exit code 1, advice to run `--list-competitions`, previous report left unchanged. 8048 (out of season): a report saying ESPN lists no current matches |

Running the monitor and `test.py` against the live API turned up three things, all fixed before the final run:

- ESPN's session text has a double space (`Day 1  Session 2`). Text fields now have runs of spaces collapsed.
- Every routine log message was also printed on screen, burying the scores. The console now shows warnings and errors only.
- `test.py` first ran the real monitor, so its broken-configuration checks wrote errors into the project's own `automation.log`. It now runs a copy in a temporary folder.

## Part 7: Add logging

Each run adds these lines to `automation.log`, the five events the brief asks for plus how the run ended:

```text
2026-12-17 10:47:10,105 INFO    cricket_monitor: Script started (version 0.1.0, config: ...\CricScores\config.json)
2026-12-17 10:47:10,106 INFO    cricket_monitor: Competition selected: league 24198
2026-12-17 10:47:10,505 INFO    cricket_monitor: Matches processed: 1 found in England tour of South Africa 2026/27, 1 kept (rules: team)
2026-12-17 10:47:10,511 INFO    cricket_monitor: Output file created: ...\CricScores\cricket_report.txt
2026-12-17 10:47:10,524 INFO    cricket_monitor: Script finished: success in 0.4 s
```

Errors encountered:

- A problem the user can fix (ESPN unreachable, a 404, a report file locked by another program) is logged as one `ERROR` line with the same message shown on screen, followed by `Script finished: failed`.
- A configuration problem is logged to `automation.log` in the project folder, because the configured log file isn't known when the configuration can't be read.
- A skipped match, or a team filter that matches no team, is a `WARNING`.
- Anything unexpected (a bug) is logged with its full traceback before the run stops.

The console shows warnings and errors only, so the screen stays readable; the file has everything from `log_level` up. The log starts a new file at about 1 MB and keeps three old ones, so it can't grow without limit on a scheduled task. The `automation.log` delivered here holds three runs: a success, a deliberate run with the invalid league ID 99999999 to show an error being recorded, and a final success.

## Part 8: Create documentation

[README.md](README.md) covers what the brief lists:

- **Purpose:** the opening paragraph.
- **Configuration settings:** every setting with its default, and the command-line options.
- **Dependencies:** Python 3.10 or later, `requests`, `tzdata` and internet access.
- **Inputs and outputs:** examples of the report and the log, and the exit codes.
- **Known limitations:** league IDs changing between series is the first.

It also has a quick start, how to run the monitor from Task Scheduler, a troubleshooting table keyed on the messages the monitor actually prints, and a file list. `tzdata` was added to [requirements.txt](requirements.txt) while writing the dependencies section: Windows has no time zone database Python can use, so without it `"timezone": "Europe/London"` fails on a fresh machine.

As with the earlier parts, the documentation was drafted with Claude Code, then checked against real runs. Two claims in the first draft were corrected: a sample `--list-competitions` output whose order ESPN never produced, and an unmeasured run time.

## Final deliverables

| Item | File | Confirm (y/n) |
|---|---|---|
| Main automation script | `cricket_monitor.py` (with the `cricscores/` package) | y |
| Configuration settings | `config.json` | y |
| Generated report | `cricket_report.txt` | y |
| Execution log | `automation.log` | y |
| Test results | `test_results.txt` | y |
| Support documentation | `README.md` | y |

Success criteria (brief, section 2.10.1): retrieves cricket data from the ESPN API, applies business rules (five), uses a configuration file, generates a report, records activity in a log, is tested and validated (122 unit tests and 13 live checks), and has supporting documentation. Someone else can change its settings in `config.json`, test it with `py test.py`, and look after it using the README and [guideline.md](guideline.md).
