# QA-Training-Public

This repository contains a small sales-data training project. It demonstrates
cleaning imperfect CSV data, reviewing data-quality issues, and turning sales
records into a dashboard.

## Project files

All project files are in [`Messy_Data`](Messy_Data/).

See the [Messy_Data README](Messy_Data/README.md) for a file guide, cleaner
configuration reference, and instructions for running the scripts.

| File | Purpose |
| --- | --- |
| `messy_sales.csv`, `messy_sales2.csv` | Example input sales data with inconsistent formatting and data-quality issues. |
| `messy_sales_cleaned.csv`, `messy_sales2_cleaned.csv` | Checked/cleaned CSV examples. |
| `review_sales.py` | Configurable command-line cleaner and reviewer. Standardizes supported dates, text and prices; converts written quantity values; removes exact duplicate rows; and reports data-quality issues. |
| `review_sales_config.json` | Default input, output, encoding, and data-cleaning settings for the cleaner. |
| `sales_dashboard.py` | Builds a self-contained HTML dashboard from a cleaned sales CSV. |
| `sales_dashboard.html` | Example generated dashboard. Open it in a web browser; its record table can be filtered. |
| `test_review_sales.py` | Automated tests for the CSV cleaning script. |
| `Output/` | Example timestamped cleaned CSV files and matching text summaries produced by `review_sales.py`. |

The sales records are examples. They include salesperson names and order data;
check that any data you add is approved for the audience before publishing it.

## Run the project

Requires Python 3. No third-party packages are needed; the scripts use the
Python standard library. Run these commands from the `Messy_Data` directory.

Clean the default input (`messy_sales2.csv`):

```shell
python review_sales.py
```

The cleaner writes a timestamped cleaned CSV and a matching `.txt` summary
beside the input file by default. The summary includes normalization counts,
row and column statistics, sales totals, and remaining data-quality issues.
Values it cannot interpret are preserved and reported rather than silently
discarded.

To clean a different file or choose an output directory:

```shell
python review_sales.py path/to/sales.csv --output-dir path/to/output
```

Build the dashboard from a cleaned CSV (the default is
`messy_sales2_cleaned.csv`):

```shell
python sales_dashboard.py
```

This creates or replaces `sales_dashboard.html` beside the input CSV. To use
another input or output path:

```shell
python sales_dashboard.py path/to/cleaned_sales.csv --output path/to/dashboard.html
```

Open the generated HTML file in a browser; no web server is required.

Run the cleaner's tests:

```shell
python -m unittest test_review_sales.py
```

## ShowScout TV show finder

`TV_Maze/` contains a Dash web app for searching TVmaze shows, viewing
profiles, episode guides and cast details. Select a cast member to explore
their other TV credits, then open any credited show's profile.

Install app dependencies:

```shell
python -m pip install -r requirements.txt
```

Run ShowScout:

```shell
python -m TV_Maze.run
```

Open `http://localhost:8051`. The app is separated from the port-8050 training
dashboard and is powered by the public TVmaze API. TVmaze data is used under
CC BY-SA 4.0 and ShowScout includes a TVmaze attribution link.

Run the app's unit tests from the repository root:

```shell
python -m unittest discover -s TV_Maze -t .
```
