/* ShowScout client helpers: keyboard shortcuts, live countdowns,
   instant episode filtering and dropdown menus. No framework needed. */
(function () {
  "use strict";

  function isTyping(el) {
    if (!el) return false;
    var tag = el.tagName;
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable;
  }

  // "/" focuses the search bar, Escape leaves it.
  document.addEventListener("keydown", function (e) {
    if (e.key === "/" && !isTyping(document.activeElement) && !e.ctrlKey && !e.metaKey) {
      var input = document.querySelector(".search-nav input");
      if (input) { e.preventDefault(); input.focus(); input.select(); }
    } else if (e.key === "Escape" && isTyping(document.activeElement)) {
      document.activeElement.blur();
    }
  });

  // Live countdowns: any element with data-airstamp is refreshed every second.
  function fmt(ms) {
    var future = ms >= 0;
    var s = Math.abs(ms) / 1000;
    if (s < 60) return future ? "airing now" : "just aired";
    var m = Math.floor(s / 60), d = Math.floor(m / 1440), h = Math.floor((m % 1440) / 60), mm = m % 60;
    var text;
    if (d >= 365) { var y = Math.round(d / 365.25); text = y + (y === 1 ? " year" : " years"); }
    else if (d >= 60) text = Math.round(d / 30.4) + " months";
    else if (d) text = d + "d " + h + "h";
    else if (h) text = h + "h " + mm + "m";
    else text = mm + "m " + Math.floor(s % 60) + "s";
    return future ? "in " + text : text + " ago";
  }
  setInterval(function () {
    var now = Date.now();
    document.querySelectorAll("[data-airstamp]").forEach(function (el) {
      var t = Date.parse(el.getAttribute("data-airstamp"));
      if (!isNaN(t)) {
        var next = fmt(t - now);
        if (el.textContent !== next) el.textContent = next;
      }
    });
  }, 1000);

  // Episode filter: hides cards whose data-search text doesn't match.
  document.addEventListener("input", function (e) {
    if (!e.target || e.target.id !== "episode-filter") return;
    var q = e.target.value.trim().toLowerCase();
    var shown = 0;
    document.querySelectorAll("#episode-list .episode-card").forEach(function (card) {
      var hit = !q || (card.getAttribute("data-search") || "").indexOf(q) !== -1;
      card.style.display = hit ? "" : "none";
      if (hit) shown++;
    });
    var empty = document.getElementById("filter-empty");
    if (empty) empty.classList.toggle("is-visible", shown === 0);
  });

  // Dropdowns built from <details>: close on outside click or after choosing.
  document.addEventListener("click", function (e) {
    document.querySelectorAll("details.dropdown[open]").forEach(function (d) {
      if (!d.contains(e.target) || (e.target.closest && e.target.closest(".menu-item"))) {
        d.removeAttribute("open");
      }
    });
  });
})();
