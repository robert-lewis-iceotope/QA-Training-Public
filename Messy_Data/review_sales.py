import argparse
import csv
import io
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4


DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y")
QUANTITY_WORDS = {"zero": "0", "one": "1", "two": "2", "three": "3"}
CANONICAL_VALUES = {
    "usb-c dock": "USB-C Dock",
    "usb c dock": "USB-C Dock",
}


def clean_name(value):
    return value.strip().casefold().replace(" ", "_") if value else ""


def parse_date(value):
    for date_format in DATE_FORMATS:
        try:
            return datetime.strptime(value.strip(), date_format)
        except ValueError:
            pass
    return None


def parse_number(value):
    try:
        return Decimal(re.sub(r"[£,\s]", "", value))
    except InvalidOperation:
        return None


def normalize_text(value, field):
    value = value.strip()
    if not value:
        return value
    canonical = CANONICAL_VALUES.get(value.casefold())
    if canonical:
        return canonical
    if field in {"region", "salesperson", "product", "category"}:
        return value.title()
    return value


def read_csv(path):
    content = path.read_bytes()
    try:
        text = content.decode("utf-8-sig")
        encoding = "UTF-8"
    except UnicodeDecodeError:
        text = content.decode("cp1252")
        encoding = "Windows-1252"

    reader = csv.DictReader(io.StringIO(text, newline=""))
    if not reader.fieldnames:
        raise ValueError("The CSV is empty or has no header row.")
    if any(not header for header in reader.fieldnames):
        raise ValueError("The CSV contains a blank column name.")

    records = []
    for line_number, row in enumerate(reader, start=2):
        if None in row or any(value is None for value in row.values()):
            raise ValueError(
                f"CSV line {line_number} has an unexpected number of fields."
            )
        records.append(row)
    return reader.fieldnames, records, encoding


def clean_records(headers, records):
    normalized_headers = {clean_name(header): header for header in headers}
    changes = Counter()
    cleaned = []

    for original in records:
        row = dict(original)
        for header in headers:
            value = row[header]
            field = clean_name(header)
            if not value:
                continue

            if field == "date":
                date = parse_date(value)
                if date:
                    normalized = date.strftime("%Y-%m-%d")
                    if normalized != value:
                        changes["dates standardized"] += 1
                    row[header] = normalized
            elif field == "quantity":
                normalized = QUANTITY_WORDS.get(value.strip().casefold())
                if normalized:
                    row[header] = normalized
                    changes["quantity words converted"] += 1
                else:
                    row[header] = value.strip()
                    if row[header] != value:
                        changes["whitespace trimmed"] += 1
            elif field == "unit_price":
                price = parse_number(value)
                if price is not None:
                    normalized = f"{price:.2f}"
                    if normalized != value.strip():
                        changes["prices standardized"] += 1
                    row[header] = normalized
                else:
                    row[header] = value.strip()
                    if row[header] != value:
                        changes["whitespace trimmed"] += 1
            else:
                normalized = normalize_text(value, field)
                if normalized != value:
                    changes["text values normalized"] += 1
                row[header] = normalized

        cleaned.append(row)

    unique_records = []
    seen = set()
    for row in cleaned:
        signature = tuple(row[header] for header in headers)
        if signature in seen:
            changes["exact duplicate rows removed"] += 1
            continue
        seen.add(signature)
        unique_records.append(row)

    return normalized_headers, unique_records, changes


def get_decimal(value):
    return parse_number(value) if value else None


def summarize(headers, rows, normalized_headers, changes):
    lines = ["Cleaning summary"]
    if changes:
        for change, count in changes.items():
            lines.append(f"- {change.capitalize()}: {count}")
    else:
        lines.append("- No changes were needed.")
    lines.append(f"- Rows retained: {len(rows)}")

    lines.extend(["", "Data summary"])
    for header in headers:
        values = [row[header] for row in rows if row[header].strip()]
        lines.append(
            f"- {header}: {len(values)} populated, "
            f"{len(rows) - len(values)} blank, "
            f"{len(set(values))} distinct"
        )

    date_header = normalized_headers.get("date")
    valid_dates = [
        parse_date(row[date_header])
        for row in rows
        if date_header and row[date_header]
    ]
    valid_dates = [value for value in valid_dates if value is not None]
    if valid_dates:
        lines.append(
            f"- Date range: {min(valid_dates):%Y-%m-%d} to "
            f"{max(valid_dates):%Y-%m-%d}"
        )

    quantity_header = normalized_headers.get("quantity")
    price_header = normalized_headers.get("unit_price")
    total_quantity = Decimal(0)
    total_sales = Decimal(0)
    valid_sales_rows = 0
    for row in rows:
        try:
            quantity = int(row[quantity_header]) if quantity_header else None
            price = get_decimal(row[price_header]) if price_header else None
        except ValueError:
            continue
        if quantity is not None and price is not None:
            total_quantity += quantity
            total_sales += quantity * price
            valid_sales_rows += 1
    if quantity_header and price_header:
        lines.append(
            f"- Total units sold (valid quantity and price rows): {total_quantity}"
        )
        lines.append(
            f"- Sales value from {valid_sales_rows} valid row(s): "
            f"£{total_sales:,.2f}"
        )

    for group_field in ("region", "category"):
        group_header = normalized_headers.get(group_field)
        if not group_header or not quantity_header or not price_header:
            continue
        totals = defaultdict(Decimal)
        for row in rows:
            try:
                quantity = int(row[quantity_header])
                price = get_decimal(row[price_header])
            except ValueError:
                continue
            if row[group_header] and price is not None:
                totals[row[group_header]] += quantity * price
        if totals:
            lines.append(f"- Sales value by {group_field}:")
            for name, amount in sorted(totals.items(), key=lambda item: -item[1]):
                lines.append(f"  {name}: £{amount:,.2f}")

    missing = [
        (header, sum(not row[header].strip() for row in rows))
        for header in headers
    ]
    missing = [(header, count) for header, count in missing if count]
    if missing:
        lines.extend(["", "Remaining data-quality items"])
        for header, count in missing:
            lines.append(f"- {header}: {count} blank value(s) preserved")

    order_header = normalized_headers.get("order_id")
    if order_header:
        counts = Counter(row[order_header] for row in rows if row[order_header])
        duplicate_ids = [value for value, count in counts.items() if count > 1]
        if duplicate_ids:
            lines.append(
                "- Repeated order IDs remain (not removed because their rows "
                f"differ): {', '.join(duplicate_ids)}"
            )

    invalid_quantities = 0
    if quantity_header:
        for row in rows:
            if row[quantity_header]:
                try:
                    int(row[quantity_header])
                except ValueError:
                    invalid_quantities += 1
    if invalid_quantities:
        lines.append(
            f"- Unrecognized quantity values preserved: {invalid_quantities}"
        )

    invalid_dates = 0
    if date_header:
        invalid_dates = sum(
            bool(row[date_header]) and parse_date(row[date_header]) is None
            for row in rows
        )
    if invalid_dates:
        lines.append(f"- Unrecognized date values preserved: {invalid_dates}")

    invalid_prices = 0
    if price_header:
        invalid_prices = sum(
            bool(row[price_header]) and get_decimal(row[price_header]) is None
            for row in rows
        )
    if invalid_prices:
        lines.append(f"- Unrecognized price values preserved: {invalid_prices}")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Clean a sales CSV and write a cleaned CSV and flow-trigger summary."
        )
    )
    parser.add_argument(
        "csv_file",
        nargs="?",
        type=Path,
        default=Path(__file__).with_name("messy_sales2.csv"),
        help="CSV to clean (default: messy_sales2.csv beside this script)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Base output CSV path; a unique run timestamp is added to its name",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Folder for the cleaned CSV and summary (default: input file's folder)",
    )
    args = parser.parse_args()

    try:
        if args.output and args.output_dir:
            raise ValueError("--output and --output-dir cannot be used together.")

        if args.output:
            output_dir = args.output.parent
            base_name = args.output.stem
            output_suffix = args.output.suffix or args.csv_file.suffix
        else:
            output_dir = args.output_dir or args.csv_file.parent
            base_name = f"{args.csv_file.stem}_cleaned"
            output_suffix = args.csv_file.suffix

        run_id = f"{datetime.now():%Y%m%d_%H%M%S_%f}_{uuid4().hex}"
        output_stem = f"{base_name}_{run_id}"
        output_path = output_dir / f"{output_stem}{output_suffix}"
        summary_path = output_dir / f"{output_stem}.txt"

        if args.csv_file.resolve() == output_path.resolve():
            raise ValueError("Output path must not overwrite the input CSV.")
        headers, original_records, encoding = read_csv(args.csv_file)
        normalized_headers, rows, changes = clean_records(headers, original_records)
        summary = summarize(headers, rows, normalized_headers, changes)
        summary_text = "\n".join(
            [
                f"Input file: {args.csv_file.name}",
                f"Cleaned file: {output_path.name}",
                f"Source encoding: {encoding}",
                f"Original rows: {len(original_records)}",
                "",
                summary,
            ]
        )

        output_dir.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", encoding="utf-8", newline="") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=headers)
            writer.writeheader()
            writer.writerows(rows)
        summary_path.write_text(summary_text + "\n", encoding="utf-8")

        print(f"Input: {args.csv_file}")
        print(f"Encoding: {encoding}")
        print(f"Cleaned file: {output_path}")
        print(f"Summary trigger file: {summary_path}")
        print(f"Original rows: {len(original_records)}")
        print(f"\n{summary}")
    except (OSError, UnicodeError, csv.Error, ValueError) as error:
        print(f"Error processing {args.csv_file}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
