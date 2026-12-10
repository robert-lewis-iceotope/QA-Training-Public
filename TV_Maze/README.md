# ShowScout

ShowScout is a Dash app for TV show search and discovery using the public
TVmaze API. It runs on port `8051`, separate from the training dashboard on
port `8050`.

From the repository root:

```shell
python -m pip install -r requirements.txt
python -m TV_Maze.run
```

Open [http://localhost:8051](http://localhost:8051).

## Project layout

| Module | Responsibility |
| --- | --- |
| `app.py` | Creates and configures the Dash application. |
| `run.py` | Runs the development server. |
| `client.py` | TVmaze HTTP session, throttling, retries and endpoint methods. |
| `callbacks.py` | Search, show selection and cast interaction callbacks. |
| `components.py` | Reusable Dash elements and the page layout. |
| `profile_view.py` | Show overview, episode guide and cast presentation. |
| `utils.py` | HTML, date and local-airtime formatting. |
| `assets/styles.css` | Responsive dark theme. |
| `test_*.py` | Standard-library unit tests. |

Run the app tests from the repository root:

```shell
python -m unittest discover -s TV_Maze -t .
```

ShowScout credits TVmaze on every page. TVmaze data is licensed under
CC BY-SA 4.0.
