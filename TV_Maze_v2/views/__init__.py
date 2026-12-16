"""Page builders. Each page function returns ``(title, children)`` for the router in callbacks.py."""

from views.rankings import charts_page
from views.common import Page
from views.compare import compare_page, compare_results
from views.home import home_page
from views.not_found import not_found_page
from views.person import person_page
from views.search import search_page
from views.show import show_page
from views.tonight import tonight_page
from views.watch_card import where_to_watch_card, where_to_watch_slot
from views.watchlist import watchlist_page

__all__ = [
    "Page",
    "charts_page",
    "compare_page",
    "compare_results",
    "home_page",
    "not_found_page",
    "person_page",
    "search_page",
    "show_page",
    "tonight_page",
    "where_to_watch_card",
    "where_to_watch_slot",
    "watchlist_page",
]
