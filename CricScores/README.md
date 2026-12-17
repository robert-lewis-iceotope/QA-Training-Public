# Cricket Score Monitor

Fetches the scores for one cricket competition from ESPN, keeps the matches you ask for, and writes a plain-text report that people can read and other systems can pick up. Each run is recorded in a log file. Settings live in `config.json`, so changing the competition, team or filters needs no code changes.

It was built for a sports media team that follows several competitions across time zones, where a single Test match can last five days. Built in Workshop 2 of the low-code training course; [AUTOMATION_DEFINITION.md](AUTOMATION_DEFINITION.md) is the full specification.

## Quick start

From the `CricScores` folder, in PowerShell:

```powershell
py -m pip install -r requirements.txt     # once
py cricket_monitor.py --list-competitions # find the league ID you want
notepad config.json                       # set league_id (and team_filter if you like)
py cricket_monitor.py                     # writes cricket_report.txt and adds to automation.log
```

The matches also appear on screen as the report is written.

## Dependencies

| Needed | Why |
|---|---|
| Python 3.10 or later | Runs the monitor. Check with `py --version`. |
| [`requests`](https://pypi.org/project/requests/) | Calls the ESPN API |
| [`tzdata`](https://pypi.org/project/tzdata/) | Time zone names such as `Europe/London`. Windows has no built-in copy that Python can use. |
| Internet access to `site.api.espn.com` and `site.web.api.espn.com` | The data source. No account or API key is needed. |

Both packages are in [requirements.txt](requirements.txt). Everything else is in Python's standard library.

## Configuration

The monitor reads `config.json` beside `cricket_monitor.py`. A different file can be named with `--config`. Only `league_id` is required; any setting left out keeps its default.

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

| Setting | Default | Meaning |
|---|---|---|
| `league_id` | (none, required) | ESPN's number for the competition, such as `"24198"` for the England tour of South Africa 2026/27. See [Finding a league ID](#finding-a-league-id). |
| `team_filter` | `""` (every team) | Only report matches involving this team. Use ESPN's full name (`"South Africa"`) or abbreviation (`"SA"`); case doesn't matter, but whole names only, so `"England"` doesn't match `"England Lions"`. |
| `match_status` | `"all"` | `"all"`, `"completed"` (results only), `"in_progress"` (live, including breaks and stumps) or `"scheduled_today"` (fixtures that start today) |
| `min_innings_total` | `0` (off) | Only report matches in which either side has an innings of at least this many runs, e.g. `300` |
| `output_file` | `"cricket_report.txt"` | Where the report is written. Replaced on every run. |
| `timezone` | `""` (this computer's zone) | Time zone for "today" and for the times in the report, as an IANA name such as `"Europe/London"` or `"Africa/Johannesburg"` |
| `log_file` | `"automation.log"` | Where the log is written. Added to on every run. |
| `log_level` | `"INFO"` | How much goes in the log: `DEBUG`, `INFO`, `WARNING` or `ERROR` |
| `request_timeout` | `10` | Seconds to wait for ESPN before giving up |

Relative file names are relative to the folder holding `config.json`, so the monitor behaves the same whichever folder you run it from. A misspelt setting name is reported as an error, not silently ignored.

### Finding a league ID

ESPN identifies each cricket competition by a number, and usually issues a new number for each series or tournament. When a series ends, its ID stops returning matches or returns "not found", and `config.json` needs the new one.

```text
> py cricket_monitor.py --list-competitions
 League ID  Matches  Competition
     20921        1  International League T20
      8828        3  Plunket Shield
...
     24198        1  England tour of South Africa 2026/27
```

The list comes from ESPN's header feed and shows only competitions being played around today.

## Command-line options

Options override the matching setting in `config.json` for one run.

| Option | Example | Overrides |
|---|---|---|
| `--config FILE` | `--config tests.json` | Which configuration file to read (default `config.json`) |
| `--league ID` | `--league 8828` | `league_id` |
| `--team NAME` | `--team "South Africa"` | `team_filter` |
| `--status STATUS` | `--status completed` | `match_status` |
| `--output FILE` | `--output today.txt` | `output_file` (relative to the current folder) |
| `--list-competitions` | | Lists current league IDs and exits |
| `--version` | | Shows the version and exits |

## Inputs and outputs

**Inputs:** the settings above and ESPN's scoreboard for the chosen competition (`https://site.api.espn.com/apis/site/v2/sports/cricket/{league_id}/scoreboard`). Each run makes one request.

**Report (`cricket_report.txt`).** A header describing the run, then one block per match:

```text
Cricket Score Monitor
Competition: England tour of South Africa 2026/27 (league 24198)
Generated:   17 Dec 2026 10:47 GMT
Rules:       Only matches involving England
Matches:     1 of 1

South Africa v England (1st Test, The Wanderers Stadium, Johannesburg, started 17 Dec 2026 08:00)
South Africa (yet to bat) v England 146/0 (29 ov)
Status: Live (Day 1 Session 2)
England won toss & batted
```

- Scores are `runs/wickets (overs ov)` for each innings, joined by `&`. A side that is all out shows runs only (`303 (102.3 ov)`); a declaration adds `d` (`450/8d`).
- Overs use cricket notation: `17.4` is 17 overs and 4 balls.
- If no match passes the rules, the report says so and lists the teams that are in the scoreboard, which helps spot a misspelt team name. If ESPN lists no current matches, the report says that instead.
- The report is written to a temporary file and then renamed, so another program reading it never sees half a report. If a run fails, the previous report is left as it was.

**Log (`automation.log`).** One line per event, added to on every run. The file starts afresh at about 1 MB, keeping the three previous files as `automation.log.1` to `.3`.

```text
2026-12-17 10:47:10,105 INFO    cricket_monitor: Script started (version 0.1.0, config: ...\CricScores\config.json)
2026-12-17 10:47:10,106 INFO    cricket_monitor: Competition selected: league 24198
2026-12-17 10:47:10,505 INFO    cricket_monitor: Matches processed: 1 found in England tour of South Africa 2026/27, 1 kept (rules: team)
2026-12-17 10:47:10,511 INFO    cricket_monitor: Output file created: ...\CricScores\cricket_report.txt
2026-12-17 10:47:10,524 INFO    cricket_monitor: Script finished: success in 0.4 s
2026-12-17 10:47:11,454 ERROR   cricket_monitor: ESPN has no scoreboard for league ID 99999999. League IDs change from one series to the next: run with --list-competitions to see the current ones.
```

If `config.json` itself can't be read, the error goes to `automation.log` in the project folder, because the configured log file isn't known.

**Screen.** The matches, then `Report written to ...`. Warnings and errors also appear on screen; routine log messages go to the log file only.

**Exit codes**, for scripts and schedulers:

| Code | Meaning |
|---|---|
| 0 | Report written (including a report that says there were no matches) |
| 1 | A problem you can fix; the message on screen and in the log says what |
| 2 | An unknown or badly formed command-line option |

## Running on a schedule

Each run fetches the scores once. For regular updates, start it from Windows Task Scheduler: create a task whose action runs `py` with the argument `cricket_monitor.py`, and "Start in" set to the `CricScores` folder. Every few minutes is plenty during play; one request per run is light use of ESPN's service, and there's no need to go faster.

## Testing

```powershell
py -m unittest discover -s tests -t . -v   # unit tests, no network needed
py test.py                                 # unit tests plus live checks; writes test_results.txt
```

The unit tests use real ESPN responses saved in `tests/fixtures`, so they give the same result every day. `test.py` also runs the monitor against the live API for two competitions, a valid and an invalid team, an invalid and an out-of-date league ID, and a missing or misspelt configuration file. It runs a copy of the monitor in a temporary folder, so your report and log are left alone.

## Troubleshooting

| Message or symptom | What to do |
|---|---|
| `ESPN has no scoreboard for league ID ...` | The series has probably ended. Run `--list-competitions` and update `league_id`. |
| `ESPN lists no current matches for ...` | The ID is valid but nothing is being played now (e.g. the IPL, 8048, in December). Pick a current competition. |
| `No match passed the rules` | Check `team_filter` against the team names listed underneath, and check `match_status`. A warning in the log says if the team isn't in the competition at all. |
| `Configuration file not found` | Run from the `CricScores` folder, or pass `--config` with the full path. |
| `... has unknown setting(s): ...` | A setting name is misspelt; the message lists the valid names. |
| `... is not valid JSON ... at line N` | Look for a missing comma or quote, or a trailing comma, on or just before line N. |
| `Unknown timezone` | Use an IANA name such as `Europe/London`, and install `tzdata` (see Dependencies). |
| `Can't write the report ...` | The report is open in a program that locks it (such as Excel), or the folder is read-only. Close it and run again. |
| `Could not reach ESPN` / `did not answer within 10 seconds` | Check the internet connection, or raise `request_timeout`. |

## Known limitations

- ESPN's cricket endpoints are unofficial and undocumented, and ESPN can change them without notice. If the monitor stops reading scores correctly, `cricscores/espn_client.py` (URLs) and `cricscores/parser.py` (field names) are the only files that should need changing.
- League IDs change from one series to the next, so `config.json` needs updating when a series ends.
- The report covers the competition's current matches only, not its full fixture list or older results.
- One competition per run. To follow two, use two configuration files and run the monitor twice.
- Team names must match ESPN's spelling (`South Africa` or `SA`, not `Proteas`).
- The data is public sports results with no personal or confidential information.

## Project files

| File | Purpose |
|---|---|
| `cricket_monitor.py` | The script to run |
| `config.json` | Settings |
| `requirements.txt` | Python packages needed |
| `cricscores/` | The monitor's modules: ESPN client, parser, rules, report, settings, logging |
| `tests/` | Unit tests and saved ESPN responses (`tests/fixtures/README.md` describes each one) |
| `test.py` | Validation run that writes `test_results.txt` |
| `cricket_report.txt`, `automation.log`, `test_results.txt` | Outputs from the last runs |
| [AUTOMATION_DEFINITION.md](AUTOMATION_DEFINITION.md) | The specification: inputs, processing, outputs, business rules, error handling |
| [guideline.md](guideline.md) | How the code is organised and how to change or extend it |
| [WORKSHOP_NOTES.md](WORKSHOP_NOTES.md) | What each workshop part built, with review answers and test notes |
