import argparse
import codecs
import csv
import io
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4


DEFAULT_CONFIG_FILE = Path(__file__).with_name("review_sales_config.json")


def load_config(path):
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Could not read config file {path}: {error}") from error

    required_sections = {"input", "output", "cleaning", "currency_symbol"}
    if not isinstance(config, dict) or set(config) != required_sections:
        raise ValueError(
            "Config must contain exactly: input, output, cleaning, currency_symbol."
        )

    input_config = config["input"]
    output_config = config["output"]
    cleaning_config = config["cleaning"]
    if not isinstance(input_config, dict) or set(input_config) != {
        "file", "encodings"
    }:
        raise ValueError("Config input must contain file and encodings.")
    if not isinstance(output_config, dict) or set(output_config) != {
        "directory", "file_suffix", "summary_extension", "timestamp_format",
        "encoding",
    }:
        raise ValueError(
            "Config output must contain directory, file_suffix, "
            "summary_extension, timestamp_format, and encoding."
        )
    if not isinstance(cleaning_config, dict) or set(cleaning_config) != {
        "date_formats", "quantity_words", "canonical_values", "title_case_fields"
    }:
        raise ValueError(
            "Config cleaning must contain date_formats, quantity_words, "
            "canonical_values, and title_case_fields."
        )

    if not isinstance(input_config["file"], str) or not input_config["file"]:
        raise ValueError("Config input.file must be a non-empty path.")
    if not isinstance(input_config["encodings"], list) or not input_config["encodings"]:
        raise ValueError("Config input.encodings must be a non-empty list.")
    for encoding in input_config["encodings"]:
        if (
            not isinstance(encoding, dict)
            or set(encoding) != {"name", "label"}
            or not all(isinstance(encoding[key], str) and encoding[key]
                       for key in ("name", "label"))
        ):
            raise ValueError(
                "Each input encoding must contain non-empty name and label strings."
            )
        try:
            codecs.lookup(encoding["name"])
        except LookupError as error:
            raise ValueError(
                f"Unsupported input encoding: {encoding['name']}"
            ) from error
    if output_config["directory"] is not None and not isinstance(
        output_config["directory"], str
    ):
        raise ValueError("Config output.directory must be a path string or null.")
    for key in ("file_suffix", "summary_extension", "timestamp_format", "encoding"):
        if not isinstance(output_config[key], str) or not output_config[key]:
            raise ValueError(f"Config output.{key} must be a non-empty string.")
    try:
        codecs.lookup(output_config["encoding"])
    except LookupError as error:
        raise ValueError(
            f"Unsupported output encoding: {output_config['encoding']}"
        ) from error
    for key in ("date_formats", "title_case_fields"):
        if (
            not isinstance(cleaning_config[key], list)
            or any(not isinstance(value, str) or not value
                   for value in cleaning_config[key])
        ):
            raise ValueError(f"Config cleaning.{key} must be a list of strings.")
    for key in ("quantity_words", "canonical_values"):
        if (
            not isinstance(cleaning_config[key], dict)
            or any(
                not isinstance(name, str) or not name
                or not isinstance(value, str)
                for name, value in cleaning_config[key].items()
            )
        ):
            raise ValueError(f"Config cleaning.{key} must be a string mapping.")
    if not isinstance(config["currency_symbol"], str):
        raise ValueError("Config currency_symbol must be a string.")

    return config


def clean_name(value):
    return value.strip().casefold().replace(" ", "_") if value else ""


def parse_date(value, date_formats):
    for date_format in date_formats:
        try:
            return datetime.strptime(value.strip(), date_format)
        except ValueError:
            pass
    return None


def parse_number(value, currency_symbol):
    try:
        return Decimal(re.sub(rf"[{re.escape(currency_symbol)},\s]", "", value))
    except InvalidOperation:
        return None


def normalize_text(value, field, config):
    value = value.strip()
    if not value:
        return value
    canonical = config["cleaning"]["canonical_values"].get(value.casefold())
    if canonical:
        return canonical
    if field in config["cleaning"]["title_case_fields"]:
        return value.title()
    return value


def read_csv(path, config):
    content = path.read_bytes()
    for encoding_config in config["input"]["encodings"]:
        try:
            text = content.decode(encoding_config["name"])
            encoding = encoding_config["label"]
            break
        except UnicodeDecodeError:
            continue
    else:
        names = ", ".join(item["name"] for item in config["input"]["encodings"])
        raise UnicodeError(f"Could not decode input using configured encodings: {names}")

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


def clean_records(headers, records, config):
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
                date = parse_date(value, config["cleaning"]["date_formats"])
                if date:
                    normalized = date.strftime("%Y-%m-%d")
                    if normalized != value:
                        changes["dates standardized"] += 1
                    row[header] = normalized
            elif field == "quantity":
                normalized = config["cleaning"]["quantity_words"].get(
                    value.strip().casefold()
                )
                if normalized:
                    row[header] = normalized
                    changes["quantity words converted"] += 1
                else:
                    row[header] = value.strip()
                    if row[header] != value:
                        changes["whitespace trimmed"] += 1
            elif field == "unit_price":
                price = parse_number(value, config["currency_symbol"])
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
                normalized = normalize_text(value, field, config)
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


def get_decimal(value, config):
    return parse_number(value, config["currency_symbol"]) if value else None


def summarize(headers, rows, normalized_headers, changes, config):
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
        parse_date(row[date_header], config["cleaning"]["date_formats"])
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
            price = get_decimal(row[price_header], config) if price_header else None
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
            f"{config['currency_symbol']}{total_sales:,.2f}"
        )

    for group_field in ("region", "category"):
        group_header = normalized_headers.get(group_field)
        if not group_header or not quantity_header or not price_header:
            continue
        totals = defaultdict(Decimal)
        for row in rows:
            try:
                quantity = int(row[quantity_header])
                price = get_decimal(row[price_header], config)
            except ValueError:
                continue
            if row[group_header] and price is not None:
                totals[row[group_header]] += quantity * price
        if totals:
            lines.append(f"- Sales value by {group_field}:")
            for name, amount in sorted(totals.items(), key=lambda item: -item[1]):
                lines.append(f"  {name}: {config['currency_symbol']}{amount:,.2f}")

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
            bool(row[date_header])
            and parse_date(row[date_header], config["cleaning"]["date_formats"]) is None
            for row in rows
        )
    if invalid_dates:
        lines.append(f"- Unrecognized date values preserved: {invalid_dates}")

    invalid_prices = 0
    if price_header:
        invalid_prices = sum(
            bool(row[price_header]) and get_decimal(row[price_header], config) is None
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
        help="CSV to clean (default: configured input file)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_FILE,
        help=f"JSON config file (default: {DEFAULT_CONFIG_FILE.name})",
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
        config = load_config(args.config)
        input_path = args.csv_file or (
            args.config.resolve().parent / config["input"]["file"]
        )
        if args.output and args.output_dir:
            raise ValueError("--output and --output-dir cannot be used together.")

        if args.output:
            output_dir = args.output.parent
            base_name = args.output.stem
            output_suffix = args.output.suffix or input_path.suffix
        else:
            configured_output_dir = config["output"]["directory"]
            if configured_output_dir is None:
                configured_output_dir = input_path.parent
            else:
                configured_output_dir = (
                    args.config.resolve().parent / configured_output_dir
                )
            output_dir = args.output_dir or configured_output_dir
            base_name = f"{input_path.stem}{config['output']['file_suffix']}"
            output_suffix = input_path.suffix

        run_id = (
            f"{datetime.now():{config['output']['timestamp_format']}}_"
            f"{uuid4().hex}"
        )
        output_stem = f"{base_name}_{run_id}"
        output_path = output_dir / f"{output_stem}{output_suffix}"
        summary_path = output_dir / (
            f"{output_stem}{config['output']['summary_extension']}"
        )

        if input_path.resolve() == output_path.resolve():
            raise ValueError("Output path must not overwrite the input CSV.")
        headers, original_records, encoding = read_csv(input_path, config)
        normalized_headers, rows, changes = clean_records(
            headers, original_records, config
        )
        summary = summarize(headers, rows, normalized_headers, changes, config)
        summary_text = "\n".join(
            [
                f"Input file: {input_path.name}",
                f"Cleaned file: {output_path.name}",
                f"Source encoding: {encoding}",
                f"Original rows: {len(original_records)}",
                "",
                summary,
            ]
        )

        output_dir.mkdir(parents=True, exist_ok=True)
        with output_path.open(
            "w", encoding=config["output"]["encoding"], newline=""
        ) as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=headers)
            writer.writeheader()
            writer.writerows(rows)
        summary_path.write_text(
            summary_text + "\n", encoding=config["output"]["encoding"]
        )

        print(f"Input: {input_path}")
        print(f"Encoding: {encoding}")
        print(f"Cleaned file: {output_path}")
        print(f"Summary trigger file: {summary_path}")
        print(f"Original rows: {len(original_records)}")
        print(f"\n{summary}")
    except (OSError, UnicodeError, csv.Error, ValueError, KeyError) as error:
        print(f"Error processing input: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
