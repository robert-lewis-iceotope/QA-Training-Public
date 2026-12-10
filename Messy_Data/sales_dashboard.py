import argparse
import csv
import html
import math
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path


def clean_name(value):
    return value.strip().casefold().replace(" ", "_") if value else ""


def parse_money(value):
    try:
        return Decimal(re.sub(r"[£,\s]", "", value))
    except InvalidOperation:
        return None


def money(value):
    return f"£{value:,.2f}"


def load_sales(path):
    with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        if not reader.fieldnames:
            raise ValueError("The CSV is empty or has no header row.")
        headers = reader.fieldnames
        columns = {clean_name(header): header for header in headers}
        required = ("date", "order_id", "region", "salesperson", "product",
                    "category", "quantity", "unit_price")
        missing = [field for field in required if field not in columns]
        if missing:
            raise ValueError(
                "Missing required column(s): " + ", ".join(missing)
            )

        rows = list(reader)
        if any(None in row or any(value is None for value in row.values()) for row in rows):
            raise ValueError("The CSV contains a row with an unexpected number of fields.")
    return headers, columns, rows


def pie_chart(title, totals):
    ordered = sorted(totals.items(), key=lambda item: (-item[1], item[0].casefold()))
    if not ordered:
        return (
            f'<section class="panel"><h2>{html.escape(title)}</h2>'
            '<p class="empty">No values available.</p></section>'
        )
    colors = ("#03F590", "#D640F9", "#6A49FF", "#1C1151", "#40C3FF",
              "#FD7200", "#F781F2", "#F90068")
    total = sum((amount for _, amount in ordered), Decimal(0))
    if total <= 0:
        return (
            f'<section class="panel"><h2>{html.escape(title)}</h2>'
            '<p class="empty">No positive sales values available.</p></section>'
        )

    center = 90
    radius = 82
    angle = -math.pi / 2
    slices = []
    legend = []
    for index, (label, amount) in enumerate(ordered):
        if amount <= 0:
            continue
        fraction = float(amount / total)
        next_angle = angle + fraction * math.tau
        color = colors[index % len(colors)]
        if fraction >= 0.999999:
            shape = f'<circle cx="{center}" cy="{center}" r="{radius}" fill="{color}"/>'
        else:
            start_x = center + radius * math.cos(angle)
            start_y = center + radius * math.sin(angle)
            end_x = center + radius * math.cos(next_angle)
            end_y = center + radius * math.sin(next_angle)
            large_arc = 1 if fraction > 0.5 else 0
            shape = (
                f'<path d="M {center} {center} L {start_x:.3f} {start_y:.3f} '
                f'A {radius} {radius} 0 {large_arc} 1 {end_x:.3f} {end_y:.3f} Z" '
                f'fill="{color}"/>'
            )
        slices.append(shape)
        percent = amount / total * 100
        legend.append(
            '<li><span class="legend-name"><i class="legend-swatch" '
            f'style="background:{color}"></i>{html.escape(label)}</span>'
            f'<span class="legend-value">{percent:.1f}% · {money(amount)}</span></li>'
        )
        angle = next_angle

    return (
        f'<section class="panel"><h2>{html.escape(title)}</h2><div class="pie-layout">'
        f'<svg class="pie-svg" viewBox="0 0 180 180" role="img" '
        f'aria-label="{html.escape(title, quote=True)}">'
        f'{"".join(slices)}</svg><ul class="pie-legend">{"".join(legend)}</ul>'
        '</div></section>'
    )


def line_chart(title, daily_sales):
    ordered = sorted(daily_sales.items())
    if not ordered:
        return (
            f'<section class="panel line-panel"><h2>{html.escape(title)}</h2>'
            '<p class="empty">No dated sales values available.</p></section>'
        )

    width, height = 760, 300
    left, right, top, bottom = 68, 20, 18, 54
    plot_width = width - left - right
    plot_height = height - top - bottom
    maximum = max(amount for _, amount in ordered)
    if maximum <= 0:
        maximum = Decimal(1)
    x_step = plot_width / max(1, len(ordered) - 1)

    points = []
    marks = []
    labels = []
    for index, (date, amount) in enumerate(ordered):
        x = left + index * x_step if len(ordered) > 1 else left + plot_width / 2
        y = top + plot_height * (1 - float(amount / maximum))
        points.append(f"{x:.2f},{y:.2f}")
        date_label = date.strftime("%d %b")
        iso_date = date.isoformat()
        marks.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4" class="line-point">'
            f'<title>{iso_date}: {money(amount)}</title></circle>'
        )
        labels.append(
            f'<text x="{x:.2f}" y="{height - 20}" text-anchor="middle" '
            f'class="axis-label">{date_label}</text>'
        )

    grid = []
    for index in range(5):
        fraction = index / 4
        y = top + plot_height * fraction
        amount = maximum * Decimal(str(1 - fraction))
        grid.append(
            f'<line x1="{left}" y1="{y:.2f}" x2="{width - right}" '
            f'y2="{y:.2f}" class="chart-grid"/>'
            f'<text x="{left - 9}" y="{y + 4:.2f}" text-anchor="end" '
            f'class="axis-label">{money(amount)}</text>'
        )

    return (
        f'<section class="panel line-panel"><h2>{html.escape(title)}</h2>'
        f'<svg class="line-svg" viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{html.escape(title, quote=True)} in chronological order">'
        f'{"".join(grid)}'
        f'<polyline points="{" ".join(points)}" class="sales-line"/>'
        f'{"".join(marks)}{"".join(labels)}</svg></section>'
    )


def build_dashboard(source, headers, columns, rows):
    region_sales = defaultdict(Decimal)
    category_sales = defaultdict(Decimal)
    product_sales = defaultdict(Decimal)
    daily_sales = defaultdict(Decimal)
    total_sales = Decimal(0)
    identified_sales = Decimal(0)
    total_units = 0
    valid_sales_rows = 0
    order_ids = set()
    invalid_sales_rows = 0
    missing_counts = Counter()
    table_rows = []

    for row in rows:
        for header in headers:
            if not (row.get(header) or "").strip():
                missing_counts[header] += 1

        order_id = row[columns["order_id"]].strip()
        if order_id:
            order_ids.add(order_id)

        quantity_text = row[columns["quantity"]].strip()
        price_text = row[columns["unit_price"]].strip()
        try:
            quantity = int(quantity_text) if quantity_text else None
        except ValueError:
            quantity = None
        price = parse_money(price_text) if price_text else None
        row_sales = quantity * price if quantity is not None and price is not None else None

        if row_sales is not None:
            total_sales += row_sales
            if order_id:
                identified_sales += row_sales
            total_units += quantity
            valid_sales_rows += 1
            region = row[columns["region"]].strip() or "(Missing)"
            category = row[columns["category"]].strip() or "(Missing)"
            product = row[columns["product"]].strip() or "(Missing)"
            region_sales[region] += row_sales
            category_sales[category] += row_sales
            product_sales[product] += row_sales
            date_text = row[columns["date"]].strip()
            try:
                date_key = datetime.strptime(date_text, "%Y-%m-%d").date()
                daily_sales[date_key] += row_sales
            except ValueError:
                pass
        else:
            invalid_sales_rows += 1

        cells = "".join(
            f"<td>{html.escape(row.get(header) or '')}</td>" for header in headers
        )
        sales_cell = money(row_sales) if row_sales is not None else "—"
        table_rows.append(f"<tr>{cells}<td>{sales_cell}</td></tr>")

    average_order = identified_sales / len(order_ids) if order_ids else Decimal(0)
    missing_total = sum(missing_counts.values())
    quality_items = [
        f'<li><span>{html.escape(header)}</span><strong>{count} missing</strong></li>'
        for header, count in missing_counts.items()
        if count
    ]
    if invalid_sales_rows:
        quality_items.append(
            f"<li><span>Rows excluded from sales calculations</span>"
            f"<strong>{invalid_sales_rows}</strong></li>"
        )
    quality_content = (
        "<ul class=\"quality-list\">" + "".join(quality_items) + "</ul>"
        if quality_items
        else '<p class="empty">No missing values or incomplete sales rows detected.</p>'
    )

    all_headers = headers + ["Sales_Value"]
    table_head = "".join(f"<th>{html.escape(header)}</th>" for header in all_headers)
    charts = (
        '<section class="charts-grid" aria-label="Sales breakdowns">'
        + pie_chart("Sales by region", region_sales)
        + pie_chart("Sales by category", category_sales)
        + pie_chart("Sales by product", product_sales)
        + '</section>'
        + line_chart("Daily sales", daily_sales)
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sales dashboard</title>
<style>
:root {{ color-scheme:light; --ink:#0C1115; --body:#11181E; --muted:#496780;
  --footer:#41464B; --green:#03F590; --purple:#D640F9; --blue:#6A49FF;
  --navy:#1C1151; --light:#EFF4F5; --line:#dce5e8; --surface:#FFFFFF;
  --background:#FFFFFF; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--background); color:var(--body);
  font:15px/1.55 Tenorite,Arial,sans-serif; }}
main {{ width:min(1280px, calc(100% - 48px)); margin:34px auto 60px; }}
header {{ display:flex; flex-wrap:wrap; align-items:flex-end; justify-content:space-between;
  gap:12px; margin-bottom:22px; padding-bottom:16px;
  border-bottom:3px solid var(--green); }}
h1 {{ margin:0; color:var(--ink); font-size:clamp(1.7rem,4vw,2.4rem);
  letter-spacing:-.025em; font-weight:700; }}
h2 {{ margin:0 0 18px; color:var(--ink); font-size:1.05rem; font-weight:700; }}
.subtitle,.muted {{ color:var(--muted); }}
.subtitle {{ margin:4px 0 0; }}
.cards {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr));
  gap:14px; margin-bottom:16px; }}
.card,.panel {{ background:var(--surface); border:1px solid var(--line);
  border-radius:8px; box-shadow:0 2px 8px #0C111508; }}
.card {{ padding:18px 20px; border-top:3px solid var(--green); }}
.card:nth-child(2) {{ border-top-color:var(--purple); }}
.card:nth-child(3) {{ border-top-color:var(--blue); }}
.card:nth-child(4) {{ border-top-color:var(--navy); }}
.card-label {{ color:var(--muted); font-size:.88rem; }}
.card-value {{ display:block; margin-top:5px; color:var(--ink);
  font-size:1.65rem; font-weight:700; }}
.charts-grid {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr));
  gap:16px; margin-bottom:16px; }}
.panel {{ padding:20px; min-width:0; }}
.pie-layout {{ display:flex; align-items:center; gap:12px; }}
.pie-svg {{ display:block; flex:0 0 44%; max-width:170px; width:44%; height:auto; }}
.pie-legend {{ list-style:none; min-width:0; flex:1; padding:0; margin:0; }}
.pie-legend li {{ display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between;
  gap:4px 8px; padding:6px 0; border-bottom:1px solid var(--line); font-size:.82rem; }}
.pie-legend li:last-child {{ border:0; }}
.legend-name {{ display:flex; align-items:center; gap:6px; min-width:0; }}
.legend-swatch {{ width:10px; height:10px; flex:none; border-radius:2px; }}
.legend-value {{ color:var(--muted); white-space:nowrap; }}
.line-panel {{ margin-bottom:16px; }}
.line-svg {{ display:block; width:100%; height:auto; overflow:visible; }}
.chart-grid {{ stroke:var(--light); stroke-width:1.5; }}
.axis-label {{ fill:var(--muted); font:11px Tenorite,Arial,sans-serif; }}
.sales-line {{ fill:none; stroke:var(--purple); stroke-width:3; stroke-linejoin:round;
  stroke-linecap:round; }}
.line-point {{ fill:#fff; stroke:var(--blue); stroke-width:2.5; }}
.quality-list {{ list-style:none; padding:0; margin:0; }}
.quality-list li {{ display:flex; justify-content:space-between; gap:18px; padding:9px 0;
  border-bottom:1px solid var(--line); }}
.quality-list li:last-child {{ border:0; }}
.quality-list strong {{ white-space:nowrap; }}
.quality-list li strong {{ color:var(--ink); }}
.empty {{ margin:0; color:var(--muted); }}
.table-wrap {{ overflow:auto; max-height:480px; border:1px solid var(--line);
  border-radius:6px; }}
table {{ width:100%; border-collapse:collapse; font-size:.9rem; white-space:nowrap; }}
th,td {{ text-align:left; padding:10px 12px; border-bottom:1px solid var(--line); }}
th {{ position:sticky; top:0; background:var(--ink); color:#FFFFFF; z-index:1;
  font-weight:700; }}
tbody tr:nth-child(even) {{ background:var(--light); }}
tbody tr:hover {{ background:#E4F7FA; }}
.table-tools {{ display:flex; align-items:center; gap:12px; margin:-4px 0 12px; }}
input {{ width:min(100%,360px); padding:10px 12px; border:1px solid #ccd6e2;
  border-radius:6px; font:inherit; }}
input:focus {{ outline:2px solid var(--blue); outline-offset:2px; }}
.footer {{ margin-top:15px; color:var(--footer); font-size:.85rem; }}
@media(max-width:560px) {{
  main {{ width:calc(100% - 22px); margin-top:20px; }}
  .panel {{ padding:15px; }}
  .charts-grid {{ grid-template-columns:1fr; }}
  .pie-svg {{ flex-basis:38%; width:38%; }}
}}
@media(min-width:561px) and (max-width:900px) {{
  .charts-grid {{ grid-template-columns:repeat(2,minmax(0,1fr)); }}
}}
</style>
</head>
<body>
<main>
<header>
  <div><h1>Sales dashboard</h1>
    <p class="subtitle">Source: {html.escape(source.name)} · {len(rows)} rows</p>
  </div>
  <span class="muted">Sales value uses rows with a valid quantity and unit price.</span>
</header>
<section class="cards" aria-label="Key metrics">
  <div class="card"><span class="card-label">Sales value</span>
    <strong class="card-value">{money(total_sales)}</strong></div>
  <div class="card"><span class="card-label">Units sold*</span>
    <strong class="card-value">{total_units:,}</strong></div>
  <div class="card"><span class="card-label">Orders with an ID</span>
    <strong class="card-value">{len(order_ids):,}</strong></div>
  <div class="card"><span class="card-label">Average sales per identified order*</span>
    <strong class="card-value">{money(average_order)}</strong></div>
</section>
{charts}
<section class="panel" style="margin-bottom:16px">
  <h2>Data quality</h2>
  <p class="muted">{missing_total} missing value(s) across the file; blank values are retained.</p>
  {quality_content}
</section>
<section class="panel">
  <h2>Cleaned sales records</h2>
  <div class="table-tools"><input id="search" type="search" placeholder="Filter records..."
    aria-label="Filter records"><span class="muted" id="row-count">{len(rows)} rows</span></div>
  <div class="table-wrap"><table><thead><tr>{table_head}</tr></thead>
    <tbody id="sales-rows">{"".join(table_rows)}</tbody></table></div>
</section>
<p class="footer">*Units and averages include records with valid quantity and unit price.
Unidentified orders contribute to sales value but are not included in the average.</p>
</main>
<script>
const search = document.getElementById("search");
const body = document.getElementById("sales-rows");
const rowCount = document.getElementById("row-count");
search.addEventListener("input", () => {{
  const query = search.value.toLocaleLowerCase();
  let visible = 0;
  for (const row of body.rows) {{
    const matches = row.textContent.toLocaleLowerCase().includes(query);
    row.hidden = !matches;
    if (matches) visible++;
  }}
  rowCount.textContent = `${{visible}} of {len(rows)} rows`;
}});
</script>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(
        description="Create a self-contained HTML dashboard from a cleaned sales CSV."
    )
    parser.add_argument(
        "csv_file",
        nargs="?",
        type=Path,
        default=Path(__file__).with_name("messy_sales2_cleaned.csv"),
        help="Cleaned CSV (default: messy_sales2_cleaned.csv beside this script)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="HTML dashboard output (default: sales_dashboard.html beside the CSV)",
    )
    args = parser.parse_args()
    output = args.output or args.csv_file.with_name("sales_dashboard.html")
    try:
        if args.csv_file.resolve() == output.resolve():
            raise ValueError("Output path must not overwrite the input CSV.")
        headers, columns, rows = load_sales(args.csv_file)
        dashboard = build_dashboard(args.csv_file, headers, columns, rows)
        output.write_text(dashboard, encoding="utf-8")
    except (OSError, UnicodeError, csv.Error, ValueError) as error:
        print(f"Error creating dashboard: {error}", file=sys.stderr)
        return 1
    print(f"Dashboard created: {output}")
    print(f"Records included: {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
