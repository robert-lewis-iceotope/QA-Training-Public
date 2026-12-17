# Automation Definition Worksheet: Cricket Score Monitor

Workshop 2, Part 1. This worksheet defines what the automation does before any feature code is written. Parts 2 to 8 build to it, and Part 6 tests against it. If a later part changes a decision, update this file in the same commit.

| | |
|---|---|
| Automation | Cricket Score Monitor (`cricket_monitor.py`) |
| Requested by | Sports media team |
| Status | Built and tested: all eight workshop parts are complete (see WORKSHOP_NOTES.md). |
| Last updated | 17 December 2026 |

## 1. Problem and purpose

The sports media team follows cricket in several competitions and time zones, and a Test match can run for five days. At the moment someone has to check the scores by hand. The monitor fetches the scores for one competition from ESPN, keeps only the matches the team asked for, and writes a report that people can read and other systems can pick up. Each run is recorded in a log file.

## 2. Scope

In scope:

- One competition (ESPN league ID) per run.
- Live scores, results and fixtures for that competition, as the ESPN scoreboard returns them.
- Filtering by team, by match state and by innings total (section 6).
- A plain-text report and a log file.
- Settings changed in a configuration file, without editing code.

Out of scope for this workshop:

- Running on a schedule. The monitor runs once each time it's started. For regular updates, start it from Windows Task Scheduler.
- Several competitions in one report.
- Ball-by-ball commentary, player statistics and scorecards.
- Sending the report anywhere (email, Teams). Other systems read the file.

## 3. Inputs

The three inputs the brief asks for are the first three rows. The rest are supporting settings with defaults, so a configuration file only needs the first three.

| Setting | Meaning | Example | Required | Checked by | When built |
|---|---|---|---|---|---|
| `league_id` | ESPN competition number | `"24198"` | Yes | Digits only; ESPN must return HTTP 200 | Groundwork |
| `team_filter` | Only report matches involving this team. Empty means every team. | `"England"` | No | Trimmed; compared as in rule R1 | Groundwork (setting), Part 4 (rule) |
| `output_file` | Where the report is written. The extension picks the format. | `"cricket_report.txt"` | No (default shown) | Extension must have a registered writer | Groundwork |
| `match_status` | Which matches to keep by state: `all`, `completed`, `in_progress` or `scheduled_today` | `"in_progress"` | No (default `all`) | Must be one of the four values | Part 4 |
| `min_innings_total` | Keep only matches with an innings of at least this many runs. 0 switches the rule off. | `300` | No (default 0) | Whole number, 0 or more | Part 4 (optional) |
| `timezone` | IANA time zone that defines "today" and the times shown in the report. Empty means this computer's zone. | `"Europe/London"` | No | Must be a known zone | Groundwork |
| `log_file` | Where the log is written | `"automation.log"` | No (default shown) | None | Groundwork |
| `log_level` | `DEBUG`, `INFO`, `WARNING` or `ERROR` | `"INFO"` | No | Must be one of the four | Groundwork |
| `request_timeout` | Seconds to wait for ESPN | `10` | No | Greater than 0 | Groundwork |

Where the values come from, later ones winning:

1. Defaults in `cricscores/settings.py`.
2. `config.json` beside `cricket_monitor.py`, or the file given with `--config` (Part 5). Relative paths in the file are relative to the file's own folder.
3. Command-line options: `--league`, `--team`, `--status`, `--output`.

### Finding a league ID

ESPN identifies each cricket competition by a number, and often issues a new number for each series or tournament, so an ID that worked last month may now return 404.

1. Run `py cricket_monitor.py --list-competitions`. It reads the header feed (`https://site.web.api.espn.com/apis/personalized/v2/scoreboard/header?sport=cricket`) and prints each competition being played now, with its ID and number of matches.
2. Put the ID in `league_id`.
3. The monitor then calls `https://site.api.espn.com/apis/site/v2/sports/cricket/{league_id}/scoreboard`.

On 17 December 2026 the feed listed 15 competitions. The examples in this worksheet use 24198, England tour of South Africa 2026/27, which includes the 1st Test between South Africa and England at Johannesburg. The workshop's example ID, 8048, is the IPL. It still returns HTTP 200 out of season, but with no matches in it.

## 4. Processing

| Step | What happens | Module | Workshop part |
|---|---|---|---|
| 1 | Read the settings from defaults, config file and command line, then check them. Stop with a message if any is wrong. | `settings.py`, `cricket_monitor.py` | Groundwork, Part 5 |
| 2 | Start logging: warnings and errors to the console, everything from `log_level` up to the log file. Log that the script started and which competition was selected. | `log_setup.py` | Groundwork, Part 7 |
| 3 | Call the ESPN scoreboard for the league ID: one HTTP request, with a timeout. | `espn_client.py` | Groundwork |
| 4 | Extract each match into a `Match` record (section 5). Skip empty events; log and skip a match that can't be read. | `parser.py` | Parts 2 and 3 |
| 5 | Apply the enabled business rules (section 6). Log how many matches were found and how many were kept. | `rules.py` | Part 4 |
| 6 | Write the report (section 7). Write to a temporary file, then rename it, so a reader never sees half a report. | `report.py` | Parts 2 and 3 |
| 7 | Log that the output file was created, or log the error. Exit with code 0 on success and 1 on a problem the user can fix. | `cricket_monitor.py` | Part 7 |

Recent results and upcoming fixtures: without a date, the scoreboard returns the competition's current matches. For earlier or later matches, the scoreboard takes `?dates=YYYYMMDD` (one day only; a date range returns 404). The league's `calendar` lists the days with matches. A later part can add `days_back` and `days_ahead` settings that fetch the nearest match days either side. That adds one request per day, so the defaults should stay at 0.

## 5. Data to extract

Paths are within one item of the scoreboard's `events` list, where `c` is `competitions[0]` and `t` is one item of `c.competitors`. They were checked against real responses on 17 December 2026, saved in `tests/fixtures`.

| Field | JSON path | Example | Notes |
|---|---|---|---|
| Competition name | `leagues[0].name` (top level) | `England tour of South Africa 2026/27` | |
| Match days | `leagues[0].calendar` | `["2026-12-09T00:00:00Z", ..., "2026-12-17T00:00:00Z", ...]` | For recent and upcoming matches: here the tour match on 9 December and the 2nd Test from 26 December |
| Match ID | `id` | `1525671` | |
| Match name | `name` | `South Africa v England` | Home side first |
| Description | `c.description` | `1st Test` | |
| Format | `c.class.generalClassCard` | `Test` | Other competitions give `First-class`, `Twenty20` and so on |
| Start time | `c.date` | `2026-12-17T08:00Z` | UTC, with no seconds (10:00 in Johannesburg) |
| State | `c.status.type.state` | `in` | One of `pre`, `in`, `post`, mapped to `MatchState`; anything else is `UNKNOWN` |
| Status | `c.status.type.description` | `Lunch` | Others include `Stumps`, `Result` and `Scheduled` |
| Session | `c.status.session` | `Day 1` | Set during multi-day matches; empty or `null` otherwise |
| Summary or result | `c.status.summary` | `England won toss & batted` | During play this is the situation; when the match ends it holds the result |
| Venue | `c.venue.fullName` | `The Wanderers Stadium, Johannesburg` | |
| Team name | `t.team.displayName`, `t.team.abbreviation` | `South Africa`, `SA` | |
| Home or away | `t.homeAway` | `home` | Used to order the teams |
| Score (text) | `t.score` | `136/0 (28 ov)` (England) | Empty before the team bats: South Africa's is `""` |
| Innings | `t.linescores[]` where `isBatting` is `true`: `runs`, `wickets`, `overs`, `description` | `runs 136, wickets 0, overs 28.0, ""` (England) | See below |
| Winner | `t.winner` | `"false"` (no result yet) | A string here, but a boolean in the header feed |

How a cricket score arrives. The brief asks whether the score comes as text such as "325/7" or as separate fields. It comes as both:

- `score` is ready-made text covering every innings, such as England's `136/0 (28 ov)`. Later innings are added to the same text, joined by `&`. It is the best thing to show people.
- `linescores` holds the numbers. Every team has one row for every innings of the match, including the innings in which it fielded. Only rows with `isBatting: true` are the team's own innings; the others hold zeros. Before South Africa had batted on 17 December, their only row read 0/0 from 28 overs, which were England's overs. Read these rows without the `isBatting` check and the report will be wrong.
- Overs use cricket notation: if England reach `28.4`, that means 28 overs and 4 balls. Don't do arithmetic on overs as decimals.
- `wickets: 10` means all out, and the score is then written without wickets: if England were bowled out for 350, it would read `350`, not `350/10`.

## 6. Business rules

A match goes in the report only if it passes every rule that is switched on (the rules combine with AND). Each rule is switched on by its own setting, and with the defaults none of them filters anything.

| ID | Rule | Workshop option | Switched on by | Keeps a match when |
|---|---|---|---|---|
| R1 | Team | A | `team_filter` is not empty | Either team's `displayName` or `abbreviation` equals `team_filter`, ignoring case and surrounding spaces |
| R2 | Completed only | B | `match_status: "completed"` | State is `post` |
| R3 | In progress only | C | `match_status: "in_progress"` | State is `in` (this includes stumps, lunch, tea and rain breaks) |
| R4 | Fixtures today | Brief example | `match_status: "scheduled_today"` | State is `pre` and the start date, in `timezone`, is today |
| R5 | Big innings | D | `min_innings_total` above 0 | Any innings by either team has `runs` at or above the setting |

Decisions:

- R1 compares whole names, not parts of names, so `England` doesn't also pick up `England Lions` or `England Women`. Abbreviations count, so `ENG` works too.
- R2 to R4 share one setting because they can't apply together: a match can't be both finished and in progress.
- "Today" is worked out once, when the run starts, in the configured time zone. ESPN gives the 1st Test's start as 08:00 UTC on 17 December, which is 08:00 in London and 10:00 in Johannesburg. For a match that starts late in the UTC day, the date itself can differ between zones.
- Part 4 needs at least one rule. Build R1 first, because the workshop's configuration example already has `team_filter`, then R2 to R4 through `match_status`. R5 is optional.

## 7. Outputs

### Score report: `cricket_report.txt`

Rewritten on every run. It follows the layout in the brief. Times are in the configured time zone. Example from the 1st Test between South Africa and England, captured at lunch on day 1 (17 December 2026), with `team_filter` set to England:

```text
Cricket Score Monitor
Competition: England tour of South Africa 2026/27 (league 24198)
Generated:   17 Dec 2026 10:25 GMT
Rules:       Only matches involving England
Matches:     1 of 1

South Africa v England (1st Test, The Wanderers Stadium, Johannesburg, started 17 Dec 2026 08:00)
South Africa (yet to bat) v England 136/0 (28 ov)
Status: Lunch (Day 1)
England won toss & batted
```

Each score is built from the innings numbers, not ESPN's text: `runs/wickets (overs ov)` for each innings, joined by `&`. A side that is all out shows runs only (`303 (102.3 ov)`), a declaration adds `d` (`450/8d`), and a side with no innings shows `(yet to bat)`, or `(did not bat)` once the match is over. A fixture that hasn't started has no score line, and its heading says `starts` instead of `started`.

If there are no matches to report, the report still gets written and says why. When ESPN lists no current matches, it reads `ESPN lists no current matches for Indian Premier League.` When the rules filter out every match (for example, with `team_filter` set to Australia), it reads `No match passed the rules (1 match checked).`, followed by `Teams in this scoreboard: South Africa, England`, which helps spot a misspelt team name. A run that finds nothing still succeeds. An empty report is a valid answer.

Other systems: the format follows the file extension (`report.WRITERS`), so a `.json` or `.csv` writer can be added later without changing anything else.

### Log file: `automation.log`

Added to on every run. The file starts afresh at about 1 MB, keeping three old files. One line per event, in this form (from the runs on 17 December 2026):

```text
2026-12-17 10:47:10,105 INFO    cricket_monitor: Script started (version 0.1.0, config: ...\CricScores\config.json)
2026-12-17 10:47:10,106 INFO    cricket_monitor: Competition selected: league 24198
2026-12-17 10:47:10,505 INFO    cricket_monitor: Matches processed: 1 found in England tour of South Africa 2026/27, 1 kept (rules: team)
2026-12-17 10:47:10,511 INFO    cricket_monitor: Output file created: ...\CricScores\cricket_report.txt
2026-12-17 10:47:10,524 INFO    cricket_monitor: Script finished: success in 0.4 s
2026-12-17 10:47:11,454 ERROR   cricket_monitor: ESPN has no scoreboard for league ID 99999999. League IDs change from one series to the next: run with --list-competitions to see the current ones.
```

These are the five events the brief asks for (script started, competition selected, number of matches processed, output file created, errors encountered), plus a line saying how the run ended. Warnings (a skipped match, a team filter that matches no team) are logged as `WARNING`.

## 8. Errors and edge cases

Each row is a Part 6 test. "Stops" means: message on screen and in the log, exit code 1, and any existing report left as it was. When the configuration itself can't be read (the first three rows), the message goes to `automation.log` in the project folder, because the configured log file isn't known.

| Situation | Behaviour |
|---|---|
| `--config` names a file that doesn't exist | Stops: names the file it looked for |
| No `config.json` and no `--league` | Stops: says to create `config.json` or pass `--league` |
| Configuration file is not valid JSON, or has an unknown key | Stops: names the file and the problem (an unknown key usually means a typo) |
| `league_id` isn't a number | Stops before calling ESPN |
| ESPN returns 404 for the league ID (out of date or wrong) | Stops: suggests `--list-competitions` |
| League ID is valid but has no matches now (e.g. 8048 out of season) | Report written saying there are no matches; exit 0 |
| Team filter matches no team (valid team not playing, or a typo) | Report written saying so and listing the teams in the scoreboard; warning logged; exit 0 |
| No network, or ESPN too slow | Stops: "Could not reach ESPN" or "did not answer within 10 seconds" |
| ESPN sends something that isn't JSON | Stops |
| A match is missing fields | Fallback values (empty text, no innings); a match that can't be read at all is skipped with a warning |
| Report file is open in another program, or the folder is read-only | Stops: names the file |

## 9. Assumptions and known limitations

- The ESPN endpoints are unofficial and undocumented. ESPN can change or remove them without notice. All URLs and field names are kept in `espn_client.py` and `parser.py`, so a change means editing those two files.
- League IDs change from one series to the next, so `config.json` needs updating when a series ends.
- A run without a date only sees the competition's current matches (section 4).
- Team names are ESPN's (`South Africa`, abbreviation `SA`), so a team filter must use the same spelling: `Proteas` or `RSA` won't match.
- ESPN gives times in UTC. The report converts them to the configured time zone.
- One request per run is light use. Don't schedule runs more often than every few minutes.
- The data is public sports results and contains no personal or confidential information, so the report and log can be shared freely.

## 10. Success criteria

The automation is finished when each of these is true and recorded in `test_results.txt` (Part 6):

| Test | Pass when |
|---|---|
| API returned data | A live league ID gives at least one match, in two different competitions |
| Report created | `cricket_report.txt` exists, matches section 7, and is replaced on the next run |
| Team filter worked | A valid team gives only that team's matches; an invalid team gives the "no matches" report |
| Configuration loaded | Changing `config.json` changes the output without a code change; a missing file is reported (section 8) |
| Invalid league ID handled | A 404 ID stops with the advice message and leaves the previous report alone |
| Logged | Each run adds the five events in section 7 to `automation.log` |

`py test.py` checks all of these and writes the results to `test_results.txt`.
| Documented | `README.md` covers purpose, settings, dependencies, inputs, outputs and limitations (Part 8) |
