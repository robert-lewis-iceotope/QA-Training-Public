"""Pure data helpers: formatting, statistics and exports.

Nothing here does HTTP or builds UI, so every function is easy to unit test.
"""

from __future__ import annotations

import csv
import io
import math
import re
from bisect import bisect_left
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from statistics import mean
from typing import Any, Iterable

from config import (
    CATALOGUE_SUMMARY_CHARS,
    CHART_EPIC_MIN_YEARS,
    CHART_FRESH_YEARS,
    CHART_GEM_MAX_WEIGHT,
    CHART_GEM_MIN_RATING,
    CHART_MIN_WEIGHT,
    CHART_MOODS,
    CHART_STREAMING_REGION,
    TMDB_LOGO_ROOT,
    WATCH_GROUPS,
)

Show = dict[str, Any]
Episode = dict[str, Any]

FAR_FUTURE = datetime.max.replace(tzinfo=timezone.utc)
"""Sort key for "no date": after every real air time."""


# --------------------------------------------------------------------- text

class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def clean_html(value: str | None) -> str:
    """Strip HTML tags from a TVmaze summary and collapse whitespace."""
    if not value:
        return ""
    parser = _TextExtractor()
    parser.feed(value)
    return re.sub(r"\s+", " ", "".join(parser.parts)).strip()


def initials(name: str | None) -> str:
    words = [w for w in re.split(r"\s+", name or "") if w and w[0].isalnum()]
    return "".join(w[0] for w in words[:2]).upper() or "?"


def parse_imdb_id(text: str | None) -> str | None:
    """Return an IMDb title id (``tt1234567``) found in text or a URL."""
    match = re.search(r"\b(tt\d{6,10})\b", text or "", flags=re.IGNORECASE)
    return match.group(1).lower() if match else None


# -------------------------------------------------------------- dates/times

def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def format_date(value: str | None, fmt: str = "%d %b %Y", fallback: str = "Unknown") -> str:
    parsed = parse_date(value)
    return parsed.strftime(fmt) if parsed else fallback


def parse_airstamp(value: str | None) -> datetime | None:
    """Parse a TVmaze ISO airstamp into an aware datetime (UTC if no offset)."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def episode_datetime(episode: Episode) -> datetime | None:
    """Best known air moment for an episode: airstamp, else midnight UTC of airdate."""
    stamp = parse_airstamp(episode.get("airstamp"))
    if stamp:
        return stamp
    day = parse_date(episode.get("airdate"))
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc) if day else None


def format_airtime(episode: Episode) -> str:
    """Air date and time in the viewer's local time zone."""
    stamp = parse_airstamp(episode.get("airstamp"))
    if stamp:
        return stamp.astimezone().strftime("%a %d %b %Y · %H:%M")
    return format_date(episode.get("airdate"), "%a %d %b %Y", "Date TBA")


def humanize_delta(target: datetime | None, now: datetime | None = None) -> str:
    """'in 3d 4h', 'in 25m', 'airing now', '2d ago'."""
    if target is None:
        return "Date TBA"
    now = now or datetime.now(timezone.utc)
    seconds = (target - now).total_seconds()
    future = seconds >= 0
    seconds = abs(seconds)
    if seconds < 60:
        return "airing now" if future else "just aired"
    minutes = int(seconds // 60)
    days, rem = divmod(minutes, 60 * 24)
    hours, mins = divmod(rem, 60)
    if days >= 365:
        years = round(days / 365.25)
        text = f"{years} year{'s' if years != 1 else ''}"
    elif days >= 60:
        text = f"{round(days / 30.4)} months"
    elif days:
        text = f"{days}d {hours}h"
    elif hours:
        text = f"{hours}h {mins}m"
    else:
        text = f"{mins}m"
    return f"in {text}" if future else f"{text} ago"


def year_range(show: Show) -> str:
    start = (show.get("premiered") or "")[:4]
    end = (show.get("ended") or "")[:4]
    if not start:
        return "TBA"
    if end:
        return start if end == start else f"{start} – {end}"
    return f"{start} – present" if show.get("status") == "Running" else start


def age_on(born: date, on: date) -> int:
    """Whole years from ``born`` to ``on``."""
    return on.year - born.year - ((on.month, on.day) < (born.month, born.day))


def years_on_air(show: Show, today: date | None = None) -> int | None:
    start = parse_date(show.get("premiered"))
    if not start:
        return None
    end = parse_date(show.get("ended")) or today or date.today()
    return max(1, end.year - start.year + 1)


def format_duration(minutes: float | None) -> str:
    """Compact duration: '45 min', '5 h 20 min', '62 h'."""
    if not minutes:
        return "—"
    minutes = int(round(minutes))
    hours, mins = divmod(minutes, 60)
    if not hours:
        return f"{mins} min"
    if hours < 24 and mins:
        return f"{hours} h {mins} min"
    return f"{hours:,} h"


# ---------------------------------------------------------------- show data

def show_runtime(show: Show) -> int | None:
    """Typical episode length in minutes, if TVmaze knows it."""
    return show.get("averageRuntime") or show.get("runtime") or None


def network(show: Show) -> dict[str, Any]:
    return show.get("network") or show.get("webChannel") or {}


def network_name(show: Show) -> str:
    return network(show).get("name") or "Unknown network"


def network_country(show: Show) -> str:
    return (network(show).get("country") or {}).get("name") or "Worldwide"


def where_to_watch(
    show: Show,
    status: str,
    providers: dict[str, Any] | None,
    groups: Iterable[tuple[str, Iterable[str]]] = WATCH_GROUPS,
    logo_root: str = TMDB_LOGO_ROOT,
) -> dict[str, Any]:
    """Shape a TMDB lookup and TVmaze's web channel for the show page.

    ``status`` and ``providers`` come from ``watch.TMDBClient.lookup``.
    Returns ``groups`` as ``(label, [provider, ...])`` pairs in display order
    with empty groups dropped, TMDB's ``link`` to all options, the ``status``,
    and the ``original`` streaming service from TVmaze's ``webChannel``.
    Tolerates malformed provider data by skipping what it can't read.
    """
    providers = providers if isinstance(providers, dict) else {}

    def priority(p: dict[str, Any]) -> int:
        value = p.get("display_priority")
        return value if isinstance(value, int) else 999

    shaped: list[tuple[str, list[dict[str, Any]]]] = []
    for label, kinds in groups:
        seen: set[Any] = set()
        items: list[dict[str, Any]] = []
        for kind in kinds:
            offers = providers.get(kind)
            entries = [p for p in offers if isinstance(p, dict)] if isinstance(offers, list) else []
            for p in sorted(entries, key=priority):
                name = p.get("provider_name")
                if not isinstance(name, str) or not name.strip():
                    continue
                pid = p.get("provider_id") or name
                if pid in seen:
                    continue
                seen.add(pid)
                logo = p.get("logo_path")
                items.append({"id": pid, "name": name.strip(), "logo": f"{logo_root}{logo}" if isinstance(logo, str) and logo else None})
        if items:
            shaped.append((label, items))

    channel = show.get("webChannel") if isinstance(show.get("webChannel"), dict) else {}
    original = None
    if channel.get("name"):
        country = channel.get("country") if isinstance(channel.get("country"), dict) else {}
        original = {"name": channel["name"], "url": channel.get("officialSite"), "country": country.get("name")}
    link = providers.get("link")
    return {
        "status": status,
        "groups": shaped,
        "link": link if isinstance(link, str) and link.startswith("https://") else None,
        "original": original,
    }


def schedule_text(show: Show) -> str:
    sched = show.get("schedule") or {}
    days = sched.get("days") or []
    when = sched.get("time") or ""
    if len(days) == 7:
        day_text = "Daily"
    elif len(days) == 5 and "Saturday" not in days and "Sunday" not in days:
        day_text = "Weekdays"
    else:
        day_text = ", ".join(f"{d}s" for d in days)
    if day_text and when:
        return f"{day_text} at {when}"
    return day_text or ("Streaming" if show.get("webChannel") else "Schedule unavailable")


def rating_of(item: dict[str, Any] | None) -> float | None:
    value = ((item or {}).get("rating") or {}).get("average")
    return float(value) if isinstance(value, (int, float)) else None


def rating_tier(value: float | None) -> str:
    if value is None:
        return "none"
    if value >= 8.5:
        return "great"
    if value >= 7.5:
        return "good"
    if value >= 6.5:
        return "mixed"
    return "poor"


def show_image(item: dict[str, Any] | None, size: str = "original") -> str | None:
    image = (item or {}).get("image") or {}
    other = "medium" if size == "original" else "original"
    return image.get(size) or image.get(other)


def pick_image(images: Iterable[dict[str, Any]], kind: str, size: str = "original") -> str | None:
    """Best image of a type ('background', 'banner', 'poster'), main image first."""
    matches = [img for img in images or [] if img.get("type") == kind]
    if not matches:
        return None
    matches.sort(key=lambda img: (not img.get("main"), -(((img.get("resolutions") or {}).get("original") or {}).get("width") or 0)))
    res = matches[0].get("resolutions") or {}
    return (res.get(size) or res.get("original") or res.get("medium") or {}).get("url")


def embedded(show: Show, key: str) -> Any:
    return (show.get("_embedded") or {}).get(key)


def episode_code(episode: Episode) -> str:
    season, number = episode.get("season"), episode.get("number")
    if isinstance(season, int) and isinstance(number, int):
        return f"S{season:02d}E{number:02d}"
    return "Special"


def episode_runtime(episode: Episode, show: Show | None = None) -> int:
    """Episode length in minutes, falling back to the show's typical length, else 0."""
    return int(episode.get("runtime") or show_runtime(show or {}) or 0)


def is_aired(episode: Episode, now: datetime | None = None) -> bool:
    when = episode_datetime(episode)
    return bool(when and when <= (now or datetime.now(timezone.utc)))


def upcoming_episodes(show: Show, now: datetime | None = None) -> list[Episode]:
    """Embedded episodes that haven't aired yet."""
    return [ep for ep in embedded(show, "episodes") or [] if not is_aired(ep, now)]


def next_air_time(show: Show) -> datetime:
    """When the show's next episode airs, or ``FAR_FUTURE`` (for sorting)."""
    upcoming = embedded(show, "nextepisode")
    return (episode_datetime(upcoming) if upcoming else None) or FAR_FUTURE


def group_by_season(episodes: Iterable[Episode]) -> dict[int, list[Episode]]:
    grouped: dict[int, list[Episode]] = {}
    for episode in episodes or []:
        season = episode.get("season")
        if isinstance(season, int):
            grouped.setdefault(season, []).append(episode)
    return dict(sorted(grouped.items()))


def headline_episode(show: Show) -> tuple[str, Episode | None]:
    """The episode worth featuring: next, else final (ended shows), else latest."""
    upcoming = embedded(show, "nextepisode")
    if upcoming:
        return "Next episode", upcoming
    previous = embedded(show, "previousepisode")
    episodes = embedded(show, "episodes") or []
    latest = previous or (episodes[-1] if episodes else None)
    if show.get("status") == "Ended":
        return "Final episode", latest
    return "Latest episode", latest


def show_stats(show: Show, now: datetime | None = None) -> dict[str, Any]:
    """Headline numbers for the stats panel."""
    now = now or datetime.now(timezone.utc)
    episodes = embedded(show, "episodes") or []
    seasons = embedded(show, "seasons") or []
    aired = [ep for ep in episodes if is_aired(ep, now)]
    rated = [(r, ep) for ep in aired if (r := rating_of(ep)) is not None]
    season_numbers = {ep.get("season") for ep in episodes if isinstance(ep.get("season"), int)}
    return {
        "seasons": len(seasons) or len(season_numbers),
        "episodes": len(episodes),
        "aired": len(aired),
        "minutes": sum(episode_runtime(ep, show) for ep in aired),
        "avg_episode_rating": round(mean(r for r, _ in rated), 2) if rated else None,
        "best": max(rated, key=lambda pair: pair[0])[1] if rated else None,
        "worst": min(rated, key=lambda pair: pair[0])[1] if rated else None,
        "years": years_on_air(show, now.date()),
    }


def binge_minutes(runtimes: Iterable[tuple[int, int]], from_season: int | None = None) -> int:
    """Total minutes for ``(season, runtime)`` pairs from a season onwards."""
    return sum(rt for season, rt in runtimes if from_season is None or season >= from_season)


def days_to_finish(minutes: int, hours_per_day: float) -> int:
    if minutes <= 0 or hours_per_day <= 0:
        return 0
    return math.ceil(minutes / (hours_per_day * 60))


# ---------------------------------------------- watchlist (browser storage)

def watched_ids(watchlist: Iterable[dict[str, Any]] | None) -> set[int]:
    """Ids of the shows in a stored watchlist."""
    return {int(item["id"]) for item in watchlist or [] if item.get("id")}


def watch_entry(show: Show) -> dict[str, Any]:
    """The small record stored in the browser for the watchlist and recently viewed."""
    return {"id": show.get("id"), "name": show.get("name"), "image": show_image(show, "medium")}


def stored_show(item: dict[str, Any]) -> Show:
    """Turn a stored record back into a minimal show dict for cards."""
    image = item.get("image")
    return {"id": item.get("id"), "name": item.get("name"), "image": {"medium": image} if image else None}


def remember(items: list[Any], item: Any, limit: int, key: Any = None) -> list[Any]:
    """Put ``item`` first in a most-recent-first list, dropping duplicates (case-insensitive for text)."""
    key = key or (lambda x: x.lower() if isinstance(x, str) else x)
    return [item, *(i for i in items if key(i) != key(item))][:limit]


# ---------------------------------------------------------------- schedules

def schedule_entries(raw: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalise broadcast and web schedule items to ``{"episode", "show"}``."""
    entries = []
    for item in raw or []:
        show = item.get("show") or (item.get("_embedded") or {}).get("show")
        if show and show.get("id"):
            entries.append({"episode": item, "show": show})
    entries.sort(key=lambda e: (e["episode"].get("airstamp") or "", -(e["show"].get("weight") or 0)))
    return entries


def popular_shows(entries: Iterable[dict[str, Any]], limit: int = 16) -> list[Show]:
    """Unique shows from schedule entries, most popular (TVmaze weight) first."""
    seen: dict[int, Show] = {}
    for entry in entries:
        show = entry["show"]
        seen.setdefault(show["id"], show)
    ranked = sorted(seen.values(), key=lambda s: (s.get("weight") or 0, rating_of(s) or 0), reverse=True)
    return ranked[:limit]


# -------------------------------------------------------------------- charts

def catalogue_entry(show: Show, summary_chars: int = CATALOGUE_SUMMARY_CHARS) -> dict[str, Any] | None:
    """A trimmed copy of a show from TVmaze's index for the charts, or None if it has no rating."""
    rating = rating_of(show)
    if rating is None or not show.get("id"):
        return None
    channel = network(show)
    summary = clean_html(show.get("summary"))
    if len(summary) > summary_chars:
        summary = summary[:summary_chars].rsplit(" ", 1)[0] + "…"
    return {
        "id": show["id"],
        "name": show.get("name") or "Untitled",
        "rating": {"average": rating},
        "weight": show.get("weight") or 0,
        "genres": [g for g in show.get("genres") or [] if isinstance(g, str)],
        "type": show.get("type"),
        "language": show.get("language"),
        "status": show.get("status"),
        "premiered": show.get("premiered"),
        "ended": show.get("ended"),
        "averageRuntime": show_runtime(show),
        "network": {"name": channel.get("name"), "country": channel.get("country")} if channel.get("name") else None,
        "streaming": bool(show.get("webChannel")) and not show.get("network"),
        "image": {"medium": show_image(show, "medium")} if show_image(show, "medium") else None,
        "summary": summary,
    }


def chart_region(entry: Show) -> str:
    """Country code of the show's network, ``CHART_STREAMING_REGION`` for global streamers, else ""."""
    code = ((entry.get("network") or {}).get("country") or {}).get("code")
    if code:
        return code
    return CHART_STREAMING_REGION if entry.get("streaming") else ""


def matches_category(entry: Show, category: str | None, moods: dict[str, Any] = CHART_MOODS) -> bool:
    """True when the show fits a mood key or a genre name (or no category is chosen)."""
    if not category:
        return True
    genres = entry.get("genres") or []
    if category in moods:
        return any(g in genres for g in moods[category][2])
    return category in genres


def rank_chart(
    entries: Iterable[Show],
    sort: str,
    region: str | None = None,
    category: str | None = None,
    status: str | None = None,
    today: date | None = None,
) -> list[Show]:
    """Filter catalogue entries and order them for one chart.

    ``sort`` is a ``CHART_SORTS`` key; ``region`` a country code or
    ``CHART_STREAMING_REGION``; ``category`` a mood key or genre; ``status``
    "Running" or "Ended". Popularity thresholds come from config.
    """
    today = today or date.today()
    min_weight = CHART_MIN_WEIGHT.get(sort, 0)

    def keep(e: Show) -> bool:
        if (e.get("weight") or 0) < min_weight:
            return False
        if region and chart_region(e) != region:
            return False
        if status and e.get("status") != status:
            return False
        if not matches_category(e, category):
            return False
        if sort == "gems":
            return (e.get("weight") or 0) <= CHART_GEM_MAX_WEIGHT and (rating_of(e) or 0) >= CHART_GEM_MIN_RATING
        if sort == "epic":
            return (years_on_air(e, today) or 0) >= CHART_EPIC_MIN_YEARS
        if sort == "fresh":
            premiered = parse_date(e.get("premiered"))
            return bool(premiered and premiered.year >= today.year - CHART_FRESH_YEARS)
        return True

    chosen = [e for e in entries if keep(e)]
    if sort == "popular":
        return sorted(chosen, key=lambda e: (e.get("weight") or 0, rating_of(e) or 0), reverse=True)
    return sorted(chosen, key=lambda e: (rating_of(e) or 0, e.get("weight") or 0), reverse=True)


def top_share(rating: float | None, sorted_ratings: list[float]) -> float | None:
    """Share of rated shows (0-1) rated at least ``rating``: 0.01 means "top 1%"."""
    if rating is None or not sorted_ratings:
        return None
    return 1 - bisect_left(sorted_ratings, rating) / len(sorted_ratings)


def pitch_lines(entry: Show, share: float | None, today: date | None = None, limit: int = 2) -> list[str]:
    """Short reasons to watch a show, most persuasive first."""
    reasons: list[str] = []
    if share is not None:
        for cut in (0.01, 0.05, 0.10):
            if share <= cut:
                reasons.append(f"Top {cut:.0%} of all rated shows")
                break
    if (entry.get("weight") or 0) >= 99:
        reasons.append("A fan favourite")
    years = years_on_air(entry, today)
    if entry.get("status") == "Running":
        reasons.append("New episodes still coming")
    elif entry.get("status") == "Ended":
        reasons.append("Complete story: binge it start to finish")
    if years and years >= 10:
        reasons.append(f"{years} years on air")
    runtime = show_runtime(entry)
    if runtime and runtime <= 30:
        reasons.append("Bite-size episodes")
    return reasons[:limit]


# ------------------------------------------------------------------ exports

def episodes_csv(show: Show) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Show", "Season", "Episode", "Code", "Title", "Air date", "Runtime (min)", "Rating", "Summary"])
    for ep in embedded(show, "episodes") or []:
        writer.writerow([
            show.get("name", ""),
            ep.get("season", ""),
            ep.get("number", ""),
            episode_code(ep),
            ep.get("name", ""),
            ep.get("airdate", ""),
            ep.get("runtime") or "",
            "" if rating_of(ep) is None else rating_of(ep),
            clean_html(ep.get("summary")),
        ])
    return buffer.getvalue()


def profile_markdown(show: Show) -> str:
    stats = show_stats(show)
    rating = rating_of(show)
    lines = [
        f"# {show.get('name', 'Unknown show')}",
        "",
        f"**Status:** {show.get('status') or 'Unknown'}  ",
        f"**Network:** {network_name(show)} ({network_country(show)})  ",
        f"**Aired:** {year_range(show)}  ",
        f"**Schedule:** {schedule_text(show)}  ",
        f"**Genres:** {', '.join(show.get('genres') or []) or 'Not listed'}  ",
        f"**Rating:** {f'{rating:.1f}/10' if rating is not None else 'Not rated'}  ",
        f"**Seasons / episodes:** {stats['seasons']} / {stats['episodes']}  ",
        f"**Binge time:** {format_duration(stats['minutes'])}",
        "",
        "## Summary",
        "",
        clean_html(show.get("summary")) or "No summary available.",
        "",
        "## Main cast",
        "",
    ]
    for credit in (embedded(show, "cast") or [])[:12]:
        person = (credit.get("person") or {}).get("name", "Unknown")
        character = (credit.get("character") or {}).get("name", "Unknown")
        lines.append(f"- {person} as {character}")
    lines += ["", f"Data from TVmaze ({show.get('url') or 'https://www.tvmaze.com'}), CC BY-SA 4.0.", ""]
    return "\n".join(lines)


def _ics_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def build_ics(items: Iterable[tuple[Show, Episode]], now: datetime | None = None) -> str:
    """An iCalendar file with one event per (show, episode) that has an airstamp."""
    now = now or datetime.now(timezone.utc)
    stamp = now.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ShowScout//TV schedule//EN", "CALSCALE:GREGORIAN"]
    for show, ep in items:
        start = parse_airstamp(ep.get("airstamp"))
        if not start:
            continue
        end = start + timedelta(minutes=episode_runtime(ep, show) or 30)
        title = f"{show.get('name', 'TV')} — {episode_code(ep)} {ep.get('name') or ''}".strip()
        lines += [
            "BEGIN:VEVENT",
            f"UID:showscout-{ep.get('id', id(ep))}@showscout",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{start.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
            f"DTEND:{end.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
            f"SUMMARY:{_ics_escape(title)}",
            f"DESCRIPTION:{_ics_escape(network_name(show) + ' · ' + clean_html(ep.get('summary'))[:300])}",
            f"URL:{ep.get('url') or show.get('url') or ''}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "show").lower()).strip("-") or "show"
