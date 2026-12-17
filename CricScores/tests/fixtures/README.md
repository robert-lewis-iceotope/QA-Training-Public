# Test fixtures

Real ESPN responses captured on 17 December 2026, so tests run without the network and keep working after the matches finish.

| File | What it shows |
|---|---|
| `header_cricket.json` | The cricket header feed (15 competitions). Commentary notes, logos and links were removed to keep it small. In this feed a competitor's `displayName` is at the top level and `winner` is a boolean. |
| `scoreboard_24198_test_match.json` | Day 1 of a Test (South Africa v England), in progress at lunch. South Africa have not batted: `score` is `""`, but their linescore still shows a row of zeros with `isBatting: false`. |
| `scoreboard_8044_t20_live.json` | A Big Bash League T20 during the chase. Shows `"4/0 (1/20 ov, target 158)"` and a completed first innings. |
| `scoreboard_8828_first_class.json` | Plunket Shield: one four-innings match at stumps on day 3, and two finished matches with results ("Canterbury won by 9 wkts"). |
| `scoreboard_8048_off_season.json` | The IPL out of season. The response is HTTP 200, but `events` is `[{}]`: one empty object, not an empty list. |
| `scoreboard_404.json` | The body ESPN returns with HTTP 404 for an unknown league ID. |

To add one, save the response here with a name that says what it shows, and add a row to this table.
