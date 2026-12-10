"""UKClimbing logbook dashboard.

The dashboard reads Bobo521_Logbook.xlsx from this directory and uses
Open-Meteo for forecasts (no API key required).
"""

# Requirements: dash, plotly, pandas, openpyxl, requests, geopy
# Install with `python -m pip install -r requirements.txt`.
# Run with `python ukc_dashboard.py`, then open http://127.0.0.1:8050.

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from time import monotonic

import pandas as pd
import plotly.express as px
import requests
from dash import Dash, Input, Output, State, ctx, dash_table, dcc, html, no_update
from geopy.exc import GeocoderServiceError
from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter
from plotly import graph_objects as go


APP_DIR = Path(__file__).resolve().parent
LOGBOOK_FILE = APP_DIR / "Bobo521_Logbook.xlsx"
GEOCODE_CACHE = APP_DIR / "ukc_geocode_cache.json"
UK_CENTER = {"lat": 54.2, "lon": -2.7}
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
MIN_WEATHER_ASCENTS = 5
_WEATHER_FORECAST_CACHE: dict[tuple, tuple[float, object]] = {}
STYLE_ORDER = ["Lead", "Onsight", "Flash", "Second", "Top Rope", "Boulder", "Solo", "Other"]
WEATHER_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Rime fog", 51: "Light drizzle", 53: "Drizzle",
    55: "Heavy drizzle", 56: "Freezing drizzle", 57: "Heavy freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain",
    67: "Heavy freezing rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow",
    77: "Snow grains", 80: "Light showers", 81: "Showers", 82: "Heavy showers",
    85: "Snow showers", 86: "Heavy snow showers", 95: "Thunderstorm",
    96: "Thunderstorm with hail", 99: "Heavy thunderstorm with hail",
}

PAGE_STYLE = {
    "fontFamily": "Inter, Segoe UI, sans-serif",
    "color": "#e8edf5",
    "backgroundColor": "#101722",
    "minHeight": "100vh",
    "padding": "24px clamp(16px, 3vw, 40px) 40px",
}
PANEL_STYLE = {
    "backgroundColor": "#192332",
    "border": "1px solid #293648",
    "borderRadius": "12px",
    "padding": "18px",
}
PLOT_STYLE = {
    "paper_bgcolor": "#192332",
    "plot_bgcolor": "#192332",
    "font": {"color": "#e8edf5"},
    "margin": {"l": 18, "r": 18, "t": 28, "b": 24},
    "legend": {"orientation": "h", "y": -0.22},
}


def _clean_text(value: object) -> str:
    if pd.isna(value):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def _header_token(value: object) -> str:
    if isinstance(value, tuple):
        value = " ".join(_clean_text(part) for part in value if _clean_text(part))
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())


COLUMN_ALIASES = {
    "Climb Name": {"climbname", "climb", "route", "routename", "problem", "name", "ascent"},
    "Grade": {"grade", "climbgrade", "routegrade"},
    "Style": {"style", "ascentstyle", "climbingstyle"},
    "Discipline": {"type", "climbtype", "discipline", "climbingdiscipline", "routecategory", "gradetype"},
    "Partner": {"partner", "partners", "partnername", "climbingpartner"},
    "Date": {"date", "climbdate", "ascentdate", "logged", "dateclimbed"},
    "Crag": {"crag", "cragname", "venuename", "venue", "location"},
    "Area": {"area", "region", "arearegion", "areaorregion", "country"},
    "Notes": {"notes", "note", "comments", "comment"},
    "Latitude": {"latitude", "lat"},
    "Longitude": {"longitude", "lon", "lng", "long"},
}


def normalize_style(value: object) -> str:
    """Map UKC style variants to stable dashboard categories."""
    raw = _clean_text(value)
    if not raw:
        return "Other"
    if raw in {"-", "—", "N/A"}:
        return "Other"
    token = re.sub(r"[^a-z]+", "", raw.lower())
    if "onsight" in token or "onsite" in token:
        return "Onsight"
    if "flash" in token:
        return "Flash"
    if "second" in token or "follow" in token or raw.lower().startswith("2nd") or raw.lower() == "sec":
        return "Second"
    if token in {"tr", "trdnf"} or "toprope" in token or "toproping" in token:
        return "Top Rope"
    if token == "altld":
        return "Lead"
    if token.startswith("sent"):
        return "Sent"
    if "lead" in token and "os" in token:
        return "Onsight"
    if "boulder" in token or token.startswith("font") or re.match(r"^v\d", token):
        return "Boulder"
    if "lead" in token:
        return "Lead"
    if "solo" in token:
        return "Solo"
    return raw.title()


def normalize_discipline(value: object, style: str) -> str:
    raw = _clean_text(value).lower()
    if "boulder" in raw or (not raw and style == "Boulder"):
        return "Bouldering"
    if "trad" in raw or (not raw and style == "Trad"):
        return "Trad"
    if "sport" in raw or (not raw and style == "Sport"):
        return "Sport"
    if not raw:
        return "Roped"
    return raw.title()


def grade_sort_key(value: object) -> tuple:
    """Sort common UK trad, French, Font and V grades in consistent grade bands."""
    grade = _clean_text(value)
    token = re.sub(r"\s+", "", grade).upper()
    trad_order = {
        "EASY": 0,
        "MOD": 1,
        "M": 1,
        "DIFF": 2,
        "VDIFF": 3,
        "VD": 3,
        "S": 4,
        "HS": 5,
        "MVS": 6,
        "VS": 7,
        "HVS": 8,
    }
    match = re.match(r"^(EASY|MOD|M|DIFF|VDIFF|VD|S|HS|MVS|VS|HVS|E\d+)\s*(.*)$", grade.upper())
    if match:
        prefix, technical = match.groups()
        if prefix.startswith("E") and prefix[1:].isdigit():
            rank = 9 + int(prefix[1:])
        else:
            rank = trad_order[prefix]
        tech_match = re.search(r"(\d+)([A-C])?(\+)?", technical)
        tech = (
            (int(tech_match.group(1)), (tech_match.group(2) or "").translate(str.maketrans("ABC", "123")), bool(tech_match.group(3)))
            if tech_match
            else (0, "", False)
        )
        return (0, rank, tech, token)

    font_match = re.match(r"^(?:FONT)?(\d+)([ABC])(\+)?$", token)
    if font_match:
        number, letter, plus = font_match.groups()
        return (2, int(number), "ABC".index(letter), bool(plus), token)
    short_font_match = re.match(r"^F(\d+)([ABC])?(\+)?$", token)
    if short_font_match:
        number, letter, plus = short_font_match.groups()
        return (2, int(number), "ABC".index(letter) if letter else 0, bool(plus), token)
    v_match = re.match(r"^V(\d+)(\+)?$", token)
    if v_match:
        number, plus = v_match.groups()
        return (3, int(number), bool(plus), token)
    french_match = re.match(r"^(\d+)([ABC])?(\+)?$", token)
    if french_match:
        number, letter, plus = french_match.groups()
        return (1, int(number), "ABC".index(letter) if letter else 0, bool(plus), token)

    parts = re.split(r"(\d+)", token)
    natural = tuple(int(part) if part.isdigit() else part for part in parts)
    return (4, natural, token)


def _canonicalize_columns(frame: pd.DataFrame) -> pd.DataFrame:
    rename: dict[object, str] = {}
    for column in frame.columns:
        token = _header_token(column)
        for canonical, aliases in COLUMN_ALIASES.items():
            if token in aliases:
                rename[column] = canonical
                break
    result = frame.rename(columns=rename)
    if result.columns.duplicated().any():
        merged: dict[str, pd.Series] = {}
        for column in dict.fromkeys(result.columns):
            duplicates = result.loc[:, result.columns == column]
            values = duplicates.iloc[:, 0]
            for position in range(1, duplicates.shape[1]):
                candidate = duplicates.iloc[:, position]
                present = values.notna() & values.astype(str).str.strip().ne("")
                values = values.where(present, candidate)
            merged[column] = values
        result = pd.DataFrame(merged, index=result.index)
    return result


def normalize_logbook(frame: pd.DataFrame) -> pd.DataFrame:
    """Normalize UKC-like table columns into the app's internal schema."""
    result = _canonicalize_columns(frame.copy())
    if "Date" not in result or "Grade" not in result:
        raise ValueError("The page table is missing recognizable Date or Grade columns.")
    if "Crag" not in result and "Area" not in result:
        raise ValueError("The page table is missing a recognizable Crag or Area column.")

    for column in ("Climb Name", "Style", "Discipline", "Partner", "Crag", "Area", "Notes"):
        if column not in result:
            result[column] = ""
    if "Latitude" not in result:
        result["Latitude"] = pd.NA
    if "Longitude" not in result:
        result["Longitude"] = pd.NA

    for column in ("Climb Name", "Grade", "Partner", "Crag", "Area", "Notes"):
        result[column] = result[column].map(_clean_text)
    result["Climb Name"] = result["Climb Name"].replace("", "Unknown climb")
    result["Grade"] = result["Grade"].str.replace(r"\s*\*+\s*$", "", regex=True).replace("", "Ungraded")
    result["Style"] = result["Style"].map(normalize_style)
    result["Discipline"] = result.apply(
        lambda row: normalize_discipline(row["Discipline"], row["Style"]), axis=1
    )
    result.loc[result["Discipline"].eq("Bouldering"), "Style"] = "Boulder"
    result["Date"] = pd.to_datetime(result["Date"], format="mixed", dayfirst=True, errors="coerce")
    result["Latitude"] = pd.to_numeric(result["Latitude"], errors="coerce")
    result["Longitude"] = pd.to_numeric(result["Longitude"], errors="coerce")
    result.loc[~result["Latitude"].between(-90, 90), "Latitude"] = pd.NA
    result.loc[~result["Longitude"].between(-180, 180), "Longitude"] = pd.NA

    result["_area_key"] = result.apply(
        lambda row: f"{row['Crag'].casefold()}|{row['Area'].casefold()}".strip("|"),
        axis=1,
    )
    result["_area_label"] = result.apply(
        lambda row: (
            f"{row['Crag']} — {row['Area']}"
            if row["Crag"] and row["Area"] and row["Crag"].casefold() != row["Area"].casefold()
            else row["Crag"] or row["Area"] or "Unknown area"
        ),
        axis=1,
    )
    result["_discipline"] = result["Discipline"]
    return result.reset_index(drop=True)


def load_local_logbook(path: Path = LOGBOOK_FILE) -> pd.DataFrame:
    """Load the workbook stored beside this app and fail clearly if it is unavailable."""
    if not path.is_file():
        raise FileNotFoundError(f"UKC logbook workbook not found: {path}")
    try:
        workbook = pd.read_excel(path, sheet_name=0, engine="openpyxl")
        logbook = normalize_logbook(workbook)
    except (ImportError, ValueError, OSError) as exc:
        raise RuntimeError(f"Could not read the UKC logbook workbook {path.name}: {exc}") from exc
    if logbook.empty:
        raise ValueError(f"The UKC logbook workbook {path.name} contains no climbs.")
    return logbook


def weather_day_options() -> list[dict[str, str]]:
    today = date.today()
    options = []
    for offset in range(7):
        forecast_day = today + timedelta(days=offset)
        label = "Today" if offset == 0 else forecast_day.strftime("%A")
        options.append({"label": f"{label} · {forecast_day:%d %b}", "value": forecast_day.isoformat()})
    return options


def fetch_crag_weather(frame: pd.DataFrame, forecast_day: str) -> tuple[list[dict], str]:
    """Fetch one Open-Meteo daily forecast for every crag with at least five ascents."""
    counts = (
        frame.groupby("_area_key", dropna=False)
        .agg(area=("_area_label", "first"), ascents=("Grade", "size"))
        .reset_index()
    )
    eligible_keys = counts.loc[counts["ascents"].ge(MIN_WEATHER_ASCENTS), "_area_key"]
    if eligible_keys.empty:
        return [], f"No locations have {MIN_WEATHER_ASCENTS} or more logged climbs."

    eligible = frame.loc[frame["_area_key"].isin(eligible_keys)].copy()
    eligible, unresolved = geocode_missing_locations(eligible)
    locations = (
        eligible.groupby("_area_key", dropna=False)
        .agg(
            area=("_area_label", "first"),
            ascents=("Grade", "size"),
            latitude=("Latitude", "mean"),
            longitude=("Longitude", "mean"),
        )
        .reset_index()
        .dropna(subset=["latitude", "longitude"])
    )
    if locations.empty:
        return [], (
            f"Could not find coordinates for any qualifying locations. "
            f"Check your internet connection and the geocoding cache."
        )

    cache_key = tuple(
        (key, round(latitude, 5), round(longitude, 5))
        for key, latitude, longitude in locations[
            ["_area_key", "latitude", "longitude"]
        ].itertuples(index=False, name=None)
    )
    cached = _WEATHER_FORECAST_CACHE.get(cache_key)
    if cached and monotonic() - cached[0] < 3 * 60 * 60:
        payload = cached[1]
    else:
        response = requests.get(
            WEATHER_URL,
            params={
                "latitude": ",".join(f"{value:.5f}" for value in locations["latitude"]),
                "longitude": ",".join(f"{value:.5f}" for value in locations["longitude"]),
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,wind_speed_10m_max",
                "temperature_unit": "celsius",
                "wind_speed_unit": "kmh",
                "timezone": "Europe/London",
                "forecast_days": 7,
            },
            timeout=(8, 30),
        )
        response.raise_for_status()
        payload = response.json()
        _WEATHER_FORECAST_CACHE[cache_key] = (monotonic(), payload)
    forecasts = payload if isinstance(payload, list) else [payload]
    rows = []
    for index, location in enumerate(locations.itertuples(index=False)):
        if index >= len(forecasts):
            continue
        daily = forecasts[index].get("daily", {})
        dates = daily.get("time", [])
        if forecast_day not in dates:
            continue
        day_index = dates.index(forecast_day)

        def daily_value(key: str):
            values = daily.get(key) or []
            return values[day_index] if day_index < len(values) else None

        code = daily_value("weather_code")
        rows.append(
            {
                "Location": location.area,
                "Logged climbs": int(location.ascents),
                "Conditions": WEATHER_CODES.get(code, "Unknown") if code is not None else "Unavailable",
                "Low °C": daily_value("temperature_2m_min"),
                "High °C": daily_value("temperature_2m_max"),
                "Rain chance": daily_value("precipitation_probability_max"),
                "Wind km/h": daily_value("wind_speed_10m_max"),
            }
        )
    rows.sort(key=lambda row: (-row["Logged climbs"], row["Location"]))
    status = f"Forecast for {pd.Timestamp(forecast_day):%A, %d %B}: {len(rows)} crags with 5+ climbs."
    if unresolved:
        status += f" {unresolved} location(s) could not be geocoded and are omitted."
    return rows, status


def _load_geocode_cache(path: Path) -> dict[str, object]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"The geocoding cache {path.name} contains invalid JSON.") from exc


def _save_geocode_cache(path: Path, cache: dict[str, object]) -> None:
    temp_path = path.with_suffix(path.suffix + ".tmp")
    temp_path.write_text(json.dumps(cache, indent=2), encoding="utf-8")
    temp_path.replace(path)


def coordinate_cache_data(path: Path = GEOCODE_CACHE) -> dict[str, dict[str, float]]:
    cache = _load_geocode_cache(path)
    return {
        key: {"lat": value["lat"], "lon": value["lon"]}
        for key, value in cache.items()
        if isinstance(value, dict) and {"lat", "lon"} <= value.keys()
    }


def apply_cached_coordinates(
    frame: pd.DataFrame, coordinates: dict[str, dict[str, float]] | None
) -> pd.DataFrame:
    result = frame.copy()
    coordinates = coordinates or {}
    cached_lat = result["_area_key"].map(
        lambda key: coordinates.get(key, {}).get("lat")
    )
    cached_lon = result["_area_key"].map(
        lambda key: coordinates.get(key, {}).get("lon")
    )
    result["Latitude"] = result["Latitude"].fillna(cached_lat)
    result["Longitude"] = result["Longitude"].fillna(cached_lon)
    return result


def geocode_missing_locations(
    frame: pd.DataFrame, cache_path: Path = GEOCODE_CACHE
) -> tuple[pd.DataFrame, int]:
    """Fill missing UK coordinates with rate-limited Nominatim and a persistent cache."""
    result = frame.copy()
    needs_location = result["Latitude"].isna() | result["Longitude"].isna()
    keys = result.loc[needs_location, ["_area_key", "_area_label", "Crag", "Area"]].drop_duplicates("_area_key")
    if keys.empty:
        return result, 0

    cache = _load_geocode_cache(cache_path)
    geolocator = Nominatim(user_agent="ukc-logbook-dashboard", timeout=10)
    geocode = RateLimiter(
        geolocator.geocode,
        min_delay_seconds=1.1,
        max_retries=1,
        swallow_exceptions=False,
    )
    unresolved = 0
    for row in keys.itertuples(index=False):
        key, label, crag, area = row
        query_key = str(key)
        cached = cache.get(query_key, ...)
        if cached is ...:
            place = ", ".join(part for part in (crag, area, "United Kingdom") if part)
            try:
                location = geocode(place)
                cached = (
                    {"lat": location.latitude, "lon": location.longitude}
                    if location is not None
                    else None
                )
            except GeocoderServiceError:
                cached = None
            cache[query_key] = cached
            _save_geocode_cache(cache_path, cache)

        if not cached:
            unresolved += 1
            continue
        mask = result["_area_key"].eq(key) & needs_location
        result.loc[mask, "Latitude"] = cached["lat"]
        result.loc[mask, "Longitude"] = cached["lon"]
    return result, unresolved


def serialize_frame(frame: pd.DataFrame) -> list[dict]:
    serialized = frame.copy()
    serialized["Date"] = serialized["Date"].map(lambda value: value.isoformat() if pd.notna(value) else None)
    return json.loads(serialized.to_json(orient="records", date_format="iso"))


def restore_frame(records: list[dict] | None) -> pd.DataFrame:
    frame = pd.DataFrame(records or [])
    if frame.empty:
        return load_local_logbook()
    frame["Date"] = pd.to_datetime(frame["Date"], errors="coerce")
    for column in ("Latitude", "Longitude"):
        frame[column] = pd.to_numeric(frame.get(column), errors="coerce")
    return frame


def date_filter_options(frame: pd.DataFrame) -> list[dict]:
    options = [
        {"label": "All time", "value": "all"},
        {"label": "Last 12 months", "value": "last_12_months"},
        {"label": "Last 3 years", "value": "last_3_years"},
        {"label": "This year", "value": "this_year"},
    ]
    years = sorted(frame["Date"].dropna().dt.year.unique(), reverse=True)
    options.extend({"label": str(year), "value": f"year:{year}"} for year in years)
    return options


def filter_dates(frame: pd.DataFrame, selection: str | None) -> pd.DataFrame:
    if not selection or selection == "all":
        return frame
    today = pd.Timestamp(date.today())
    dates = frame["Date"]
    if selection == "last_12_months":
        start = today - pd.DateOffset(months=12)
        return frame.loc[dates.ge(start) & dates.le(today)]
    if selection == "last_3_years":
        start = today - pd.DateOffset(years=3)
        return frame.loc[dates.ge(start) & dates.le(today)]
    if selection == "this_year":
        return frame.loc[dates.dt.year.eq(today.year)]
    if selection.startswith("year:"):
        try:
            year = int(selection.split(":", 1)[1])
        except ValueError:
            return frame
        return frame.loc[dates.dt.year.eq(year)]
    return frame


def area_map_figure(frame: pd.DataFrame, selected_key: str | None):
    located = frame.dropna(subset=["Latitude", "Longitude"])
    if located.empty:
        figure = go.Figure()
        figure.add_annotation(
            text="No crag coordinates available for this filter.",
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
            showarrow=False,
            font={"color": "#e8edf5"},
        )
        figure.update_layout(**PLOT_STYLE, height=440, map={"style": "open-street-map", "center": UK_CENTER, "zoom": 4})
        return figure

    grouped = (
        located.groupby("_area_key", dropna=False)
        .agg(
            area=("_area_label", "first"),
            ascents=("Grade", "size"),
            highest_grade=("Grade", lambda values: max(values.astype(str), key=grade_sort_key)),
            discipline=("_discipline", lambda values: Counter(values).most_common(1)[0][0]),
            lat=("Latitude", "mean"),
            lon=("Longitude", "mean"),
        )
        .reset_index()
    )
    figure = px.scatter_map(
        grouped,
        lat="lat",
        lon="lon",
        size="ascents",
        size_max=34,
        color="discipline",
        color_discrete_map={
            "Roped": "#40c4aa",
            "Trad": "#7c9cff",
            "Sport": "#f0a35e",
            "Bouldering": "#e28bd1",
        },
        hover_name="area",
        custom_data=["_area_key", "ascents", "highest_grade"],
        zoom=4.4,
        center=UK_CENTER,
        map_style="open-street-map",
        labels={"discipline": "Discipline"},
    )
    figure.update_traces(
        hovertemplate="<b>%{hovertext}</b><br>Ascents: %{customdata[1]}<br>Highest grade: %{customdata[2]}<extra></extra>",
        marker={"opacity": 0.88},
    )
    figure.update_layout(
        **PLOT_STYLE,
        height=440,
        map={"style": "open-street-map", "center": UK_CENTER, "zoom": 4.4},
        clickmode="event+select",
        uirevision="ukc-map",
    )
    if selected_key:
        selected = grouped.loc[grouped["_area_key"].eq(selected_key), "area"]
        if not selected.empty:
            figure.update_layout(title={"text": f"Selected: {selected.iloc[0]}", "x": 0.02, "xanchor": "left"})
    return figure


def _kpi_card(title: str, value: str, subtitle: str = "") -> html.Div:
    return html.Div(
        [
            html.Div(title, style={"fontSize": "13px", "color": "#9eacbd", "marginBottom": "8px"}),
            html.Div(value, style={"fontSize": "27px", "fontWeight": 700, "lineHeight": 1.15}),
            html.Div(subtitle, style={"fontSize": "12px", "color": "#9eacbd", "marginTop": "7px"}),
        ],
        style={**PANEL_STYLE, "minHeight": "105px"},
    )


def _chart_base(figure):
    figure.update_layout(**PLOT_STYLE, autosize=True)
    return figure


def _empty_chart(message: str):
    figure = go.Figure()
    figure.add_annotation(text=message, x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False)
    return _chart_base(figure)


def build_time_chart(frame: pd.DataFrame):
    dated = frame.dropna(subset=["Date"]).copy()
    if dated.empty:
        return _empty_chart("No dated ascents in this selection.")
    dated["Month"] = dated["Date"].dt.to_period("M").astype(str)
    summary = dated.groupby(["Month", "Style"]).size().rename("Ascents").reset_index()
    figure = px.bar(
        summary,
        x="Month",
        y="Ascents",
        color="Style",
        barmode="stack",
        category_orders={"Style": STYLE_ORDER},
        color_discrete_sequence=px.colors.qualitative.Set2,
    )
    figure.update_layout(xaxis_title="", yaxis_title="Ascents")
    return _chart_base(figure)


def build_grade_chart(frame: pd.DataFrame):
    if frame.empty:
        return _empty_chart("No ascents in this selection.")
    summary = frame.groupby("Grade").size().rename("Ascents").reset_index()
    grade_order = sorted(summary["Grade"].astype(str).unique(), key=grade_sort_key)
    figure = px.bar(summary, x="Ascents", y="Grade", orientation="h", category_orders={"Grade": grade_order})
    figure.update_layout(xaxis_title="Ascents", yaxis_title="")
    figure.update_yaxes(categoryorder="array", categoryarray=grade_order, autorange="reversed")
    return _chart_base(figure)


def build_style_chart(frame: pd.DataFrame):
    if frame.empty:
        return _empty_chart("No ascents in this selection.")
    summary = frame.groupby("Style").size().rename("Ascents").reset_index()
    summary["_order"] = summary["Style"].map(lambda style: STYLE_ORDER.index(style) if style in STYLE_ORDER else len(STYLE_ORDER))
    summary = summary.sort_values("_order")
    figure = px.pie(summary, names="Style", values="Ascents", hole=0.62, color_discrete_sequence=px.colors.qualitative.Set2)
    figure.update_traces(textposition="inside", textinfo="percent+label")
    return _chart_base(figure)


def layout():
    logbook = load_local_logbook()
    coordinates = coordinate_cache_data()
    initial_dashboard = update_dashboard(
        serialize_frame(logbook), coordinates, None, "all", "all"
    )
    date_options = date_filter_options(logbook)
    style_options = sorted(
        logbook["Style"].dropna().unique(),
        key=lambda style: (STYLE_ORDER.index(style) if style in STYLE_ORDER else len(STYLE_ORDER), style),
    )
    return html.Main(
        [
            dcc.Store(id="logbook-data", data=serialize_frame(logbook), storage_type="memory"),
            dcc.Store(id="selected-area", data=None, storage_type="memory"),
            dcc.Store(id="coordinate-data", data=coordinates, storage_type="memory"),
            html.Header(
                [
                    html.Div(
                        [
                            html.H1("UKClimbing Logbook", style={"margin": 0, "fontSize": "30px"}),
                            html.P(
                                f"{len(logbook):,} climbs loaded from {LOGBOOK_FILE.name}",
                                style={"color": "#9eacbd", "margin": "8px 0 0"},
                            ),
                        ],
                    ),
                ],
                style={"marginBottom": "20px"},
            ),
            html.Section(
                [
                    html.Div("Date range", style={"fontSize": "12px", "color": "#9eacbd", "marginBottom": "6px"}),
                    dcc.Dropdown(
                        id="date-filter",
                        options=date_options,
                        value="all",
                        clearable=False,
                        style={"minWidth": "190px", "color": "#192332"},
                    ),
                    html.Div("Climbing style", style={"fontSize": "12px", "color": "#9eacbd", "margin": "0 0 6px 12px"}),
                    dcc.Dropdown(
                        id="style-filter",
                        options=[{"label": "All styles", "value": "all"}]
                        + [{"label": style, "value": style} for style in style_options],
                        value="all",
                        clearable=False,
                        style={"minWidth": "190px", "color": "#192332"},
                    ),
                    html.Button(
                        "Reset map filter",
                        id="reset-map-filter",
                        n_clicks=0,
                        style={
                            "marginLeft": "auto",
                            "padding": "10px 14px",
                            "border": "1px solid #52647a",
                            "borderRadius": "8px",
                            "background": "transparent",
                            "color": "#e8edf5",
                            "cursor": "pointer",
                        },
                    ),
                ],
                style={"display": "flex", "alignItems": "end", "gap": "12px", "flexWrap": "wrap", "marginBottom": "16px"},
            ),
            html.Section(
                [
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.H2("Crag weather · next 7 days", style={"fontSize": "17px", "margin": 0}),
                                    html.P(
                                        f"Forecast for locations with at least {MIN_WEATHER_ASCENTS} climbs in this logbook.",
                                        style={"fontSize": "12px", "color": "#9eacbd", "margin": "6px 0 12px"},
                                    ),
                                ]
                            ),
                            dcc.Dropdown(
                                id="weather-day",
                                options=weather_day_options(),
                                value=date.today().isoformat(),
                                clearable=False,
                                style={"maxWidth": "300px", "color": "#192332", "marginBottom": "12px"},
                            ),
                            html.Button(
                                "Load forecast",
                                id="load-weather",
                                n_clicks=0,
                                style={
                                    "padding": "9px 14px",
                                    "border": 0,
                                    "borderRadius": "8px",
                                    "background": "#40c4aa",
                                    "color": "#10211e",
                                    "fontWeight": 700,
                                    "cursor": "pointer",
                                    "marginBottom": "12px",
                                },
                            ),
                            html.Div(
                                "Choose a forecast day and select Load forecast. Only crags with 5+ climbs are included.",
                                id="weather-status",
                                role="status",
                                style={"color": "#a9bbcf", "fontSize": "13px", "marginBottom": "8px"},
                            ),
                            dash_table.DataTable(
                                id="weather-table",
                                columns=[
                                    {"name": name, "id": name}
                                    for name in (
                                        "Location", "Logged climbs", "Conditions", "Low °C",
                                        "High °C", "Rain chance", "Wind km/h",
                                    )
                                ],
                                data=[],
                                page_size=10,
                                sort_action="native",
                                style_table={"overflowX": "auto"},
                                style_header={"backgroundColor": "#243247", "color": "#e8edf5", "fontWeight": 700, "border": "1px solid #34455d"},
                                style_cell={"backgroundColor": "#192332", "color": "#e8edf5", "border": "1px solid #293648", "padding": "8px", "fontSize": "12px", "textAlign": "left"},
                            ),
                        ],
                        style=PANEL_STYLE,
                    )
                ],
                style={"marginBottom": "16px"},
            ),
            html.Section(
                [
                    html.Div(id="kpi-ascents", children=initial_dashboard[1]),
                    html.Div(id="kpi-crags", children=initial_dashboard[2]),
                    html.Div(id="kpi-grade", children=initial_dashboard[3]),
                    html.Div(id="kpi-partner", children=initial_dashboard[4]),
                ],
                style={"display": "grid", "gridTemplateColumns": "repeat(auto-fit, minmax(190px, 1fr))", "gap": "12px", "marginBottom": "16px"},
            ),
            html.Section(
                [
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.H2("Crags and areas", style={"fontSize": "17px", "margin": 0}),
                                    html.P("Select a marker to cross-filter your logbook.", style={"fontSize": "12px", "color": "#9eacbd", "margin": "6px 0 0"}),
                                ],
                                style={"marginBottom": "8px"},
                            ),
                            dcc.Graph(id="area-map", figure=initial_dashboard[0], config={"scrollZoom": True, "displayModeBar": True}, style={"height": "440px"}),
                        ],
                        style=PANEL_STYLE,
                    ),
                    html.Div(
                        [
                            html.H2("Selected area details", style={"fontSize": "17px", "margin": "0 0 10px"}),
                            html.Div(id="area-details", children=initial_dashboard[5]),
                            dash_table.DataTable(
                                id="area-table",
                                columns=initial_dashboard[6],
                                data=initial_dashboard[7],
                                page_size=8,
                                filter_action="native",
                                sort_action="native",
                                style_table={"overflowX": "auto", "marginTop": "12px"},
                                style_header={"backgroundColor": "#243247", "color": "#e8edf5", "fontWeight": 700, "border": "1px solid #34455d"},
                                style_cell={"backgroundColor": "#192332", "color": "#e8edf5", "border": "1px solid #293648", "padding": "8px", "fontSize": "12px", "textAlign": "left", "maxWidth": "220px", "whiteSpace": "normal"},
                                style_filter={"backgroundColor": "#101722", "color": "#e8edf5"},
                            ),
                        ],
                        style=PANEL_STYLE,
                    ),
                ],
                style={"display": "grid", "gridTemplateColumns": "repeat(auto-fit, minmax(min(100%, 420px), 1fr))", "gap": "14px", "marginBottom": "16px"},
            ),
            html.Section(
                [
                    html.Div([html.H2("Ascents over time", style={"fontSize": "17px", "margin": "0 0 8px"}), dcc.Graph(id="time-chart", figure=initial_dashboard[8], config={"displayModeBar": False})], style=PANEL_STYLE),
                    html.Div([html.H2("Grade pyramid", style={"fontSize": "17px", "margin": "0 0 8px"}), dcc.Graph(id="grade-chart", figure=initial_dashboard[9], config={"displayModeBar": False})], style=PANEL_STYLE),
                    html.Div([html.H2("Style breakdown", style={"fontSize": "17px", "margin": "0 0 8px"}), dcc.Graph(id="style-chart", figure=initial_dashboard[10], config={"displayModeBar": False})], style=PANEL_STYLE),
                ],
                style={"display": "grid", "gridTemplateColumns": "repeat(auto-fit, minmax(min(100%, 300px), 1fr))", "gap": "14px"},
            ),
        ],
        style=PAGE_STYLE,
    )


app = Dash(__name__, title="UKClimbing Logbook Dashboard")
server = app.server


@app.callback(
    Output("selected-area", "data"),
    Input("area-map", "clickData"),
    Input("reset-map-filter", "n_clicks"),
    prevent_initial_call=True,
)
def set_selected_area(click_data, _reset_clicks):
    """Keep map selection in a store so every dashboard view shares one filter."""
    if ctx.triggered_id == "reset-map-filter":
        return None
    try:
        return click_data["points"][0]["customdata"][0]
    except (TypeError, KeyError, IndexError):
        return no_update


@app.callback(
    Output("date-filter", "options"),
    Output("date-filter", "value"),
    Output("style-filter", "options"),
    Output("style-filter", "value"),
    Input("logbook-data", "data"),
)
def refresh_filter_options(records):
    frame = restore_frame(records)
    styles = sorted(frame["Style"].dropna().unique(), key=lambda value: (STYLE_ORDER.index(value) if value in STYLE_ORDER else len(STYLE_ORDER), value))
    style_options = [{"label": "All styles", "value": "all"}]
    style_options.extend({"label": value, "value": value} for value in styles)
    return date_filter_options(frame), "all", style_options, "all"


@app.callback(
    Output("weather-table", "data"),
    Output("weather-status", "children"),
    Output("coordinate-data", "data"),
    Input("load-weather", "n_clicks"),
    State("weather-day", "value"),
    State("logbook-data", "data"),
    prevent_initial_call=True,
)
def update_weather(_clicks, selected_day, records):
    """Fetch forecasts only after the user requests them, avoiding startup delays."""
    if not selected_day:
        return [], "Select a date to view the forecast.", coordinate_cache_data()
    try:
        rows, status = fetch_crag_weather(restore_frame(records), selected_day)
        return rows, status, coordinate_cache_data()
    except (requests.RequestException, ValueError, OSError, GeocoderServiceError) as exc:
        return [], f"Weather could not be loaded: {exc}", coordinate_cache_data()


@app.callback(
    Output("area-map", "figure"),
    Output("kpi-ascents", "children"),
    Output("kpi-crags", "children"),
    Output("kpi-grade", "children"),
    Output("kpi-partner", "children"),
    Output("area-details", "children"),
    Output("area-table", "columns"),
    Output("area-table", "data"),
    Output("time-chart", "figure"),
    Output("grade-chart", "figure"),
    Output("style-chart", "figure"),
    Input("logbook-data", "data"),
    Input("coordinate-data", "data"),
    Input("selected-area", "data"),
    Input("date-filter", "value"),
    Input("style-filter", "value"),
)
def update_dashboard(records, coordinate_data, selected_key, date_selection, style_selection):
    """Apply date, style and map selection consistently across KPIs and charts."""
    all_data = apply_cached_coordinates(restore_frame(records), coordinate_data)
    date_filtered = filter_dates(all_data, date_selection)
    if style_selection and style_selection != "all":
        date_filtered = date_filtered.loc[date_filtered["Style"].eq(style_selection)]

    map_figure = area_map_figure(date_filtered, selected_key)
    filtered = date_filtered
    if selected_key:
        filtered = filtered.loc[filtered["_area_key"].eq(selected_key)]

    climbs = len(filtered)
    unique_crags = int(filtered["_area_key"].replace("", pd.NA).nunique())
    grades = filtered.loc[filtered["Grade"].ne("Ungraded"), "Grade"].astype(str)
    highest = max(grades, key=grade_sort_key) if not grades.empty else "—"
    partners = filtered.loc[filtered["Partner"].ne(""), "Partner"]
    frequent_partner = Counter(partners).most_common(1)[0][0] if not partners.empty else "—"

    kpi_ascents = _kpi_card("Total ascents", f"{climbs:,}", "Filtered logbook entries")
    kpi_crags = _kpi_card("Unique crags", f"{unique_crags:,}", "Crags or areas visited")
    kpi_grade = _kpi_card("Highest grade", highest, "Ordered within common UKC grade bands")
    kpi_partner = _kpi_card("Top partner", frequent_partner, "Most frequent in this selection")

    if selected_key:
        area_data = filtered
        if area_data.empty:
            details = html.P("No ascents match the current date and style filters at this area.")
            table_rows = []
        else:
            area_name = area_data["_area_label"].iloc[0]
            valid_dates = area_data["Date"].dropna()
            date_range = (
                f"{valid_dates.min():%d %b %Y} – {valid_dates.max():%d %b %Y}"
                if not valid_dates.empty
                else "No valid dates"
            )
            top_partners = Counter(area_data.loc[area_data["Partner"].ne(""), "Partner"]).most_common(5)
            partner_text = ", ".join(f"{name} ({count})" for name, count in top_partners) or "No partner data"
            details = html.Div(
                [
                    html.Div(area_name, style={"fontWeight": 700, "fontSize": "16px", "marginBottom": "8px"}),
                    html.Div(f"Total climbs: {len(area_data):,}"),
                    html.Div(f"Date range: {date_range}"),
                    html.Div(f"Top partners: {partner_text}", style={"marginTop": "5px"}),
                ],
                style={"fontSize": "13px", "lineHeight": 1.6},
            )
            table_rows = area_data
    else:
        details = html.P("Click a map marker to see ascents from that crag or area.", style={"color": "#9eacbd", "margin": 0})
        table_rows = pd.DataFrame()

    display_columns = ["Date", "Climb Name", "Grade", "Style", "Partner", "Crag", "Area", "Notes"]
    table_columns = [{"name": column, "id": column} for column in display_columns]
    if isinstance(table_rows, pd.DataFrame) and not table_rows.empty:
        visible = table_rows[display_columns].copy()
        visible["Date"] = visible["Date"].map(lambda value: value.strftime("%Y-%m-%d") if pd.notna(value) else "")
        table_data = visible.fillna("").to_dict("records")
    else:
        table_data = []

    return (
        map_figure,
        kpi_ascents,
        kpi_crags,
        kpi_grade,
        kpi_partner,
        details,
        table_columns,
        table_data,
        build_time_chart(filtered),
        build_grade_chart(filtered),
        build_style_chart(filtered),
    )


app.layout = layout


if __name__ == "__main__":
    app.run(debug=True)
