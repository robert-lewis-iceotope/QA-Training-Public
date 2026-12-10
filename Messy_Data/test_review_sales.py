import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from review_sales import main


class ReviewSalesOutputTests(unittest.TestCase):
    def test_config_controls_default_paths_and_cleaning(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            input_path = root / "orders.csv"
            input_path.write_text(
                "Date,Quantity,Unit Price,Region,Product\n"
                '02/01/2025,two,"$1,200.0",north,custom item\n',
                encoding="utf-8",
            )
            config_path = root / "review_sales_config.json"
            config_path.write_text(
                json.dumps(
                    {
                        "input": {
                            "file": "orders.csv",
                            "encodings": [
                                {"name": "utf-8-sig", "label": "UTF-8"}
                            ],
                        },
                        "output": {
                            "directory": "reports",
                            "file_suffix": "_normalized",
                            "summary_extension": ".report",
                            "timestamp_format": "%Y%m%d",
                            "encoding": "utf-8",
                        },
                        "cleaning": {
                            "date_formats": ["%m/%d/%Y"],
                            "quantity_words": {"two": "2"},
                            "canonical_values": {"custom item": "Custom Item"},
                            "title_case_fields": ["region", "product"],
                        },
                        "currency_symbol": "$",
                    }
                ),
                encoding="utf-8",
            )

            stdout = io.StringIO()
            with patch(
                "sys.argv",
                ["review_sales.py", "--config", str(config_path)],
            ), contextlib.redirect_stdout(stdout):
                self.assertEqual(main(), 0)

            output_dir = root / "reports"
            cleaned_files = list(output_dir.glob("*.csv"))
            summary_files = list(output_dir.glob("*.report"))
            self.assertEqual(len(cleaned_files), 1)
            self.assertEqual(len(summary_files), 1)

            with cleaned_files[0].open(encoding="utf-8", newline="") as csv_file:
                cleaned_row = next(csv.DictReader(csv_file))
            self.assertEqual(cleaned_row["Date"], "2025-02-01")
            self.assertEqual(cleaned_row["Quantity"], "2")
            self.assertEqual(cleaned_row["Unit Price"], "1200.00")
            self.assertEqual(cleaned_row["Region"], "North")
            self.assertEqual(cleaned_row["Product"], "Custom Item")
            self.assertIn("Sales value from 1 valid row(s): $2,400.00",
                          summary_files[0].read_text(encoding="utf-8"))

    def test_defaults_output_folder_to_input_folder(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "orders.csv"
            input_path.write_text("Product\nusb-c dock\n", encoding="utf-8")
            with patch("sys.argv", ["review_sales.py", str(input_path)]):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(main(), 0)

            cleaned_files = list(input_path.parent.glob("orders_cleaned_*.csv"))
            summary_files = list(input_path.parent.glob("orders_cleaned_*.txt"))
            self.assertEqual(len(cleaned_files), 1)
            self.assertEqual(len(summary_files), 1)
            self.assertEqual(cleaned_files[0].stem, summary_files[0].stem)

    def test_writes_unique_cleaned_csv_and_summary_trigger(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            input_path = root / "sales.csv"
            output_dir = root / "onedrive"
            headers = ["Date", "Quantity", "Unit Price", "Region", "Product"]
            rows = [
                ["01/02/2025", "two", "£1,200.0", " north ", "usb c dock"],
                ["01/02/2025", "two", "£1,200.0", " north ", "usb c dock"],
                ["not a date", "many", "not money", "", "Mouse"],
            ]
            with input_path.open("w", encoding="utf-8", newline="") as csv_file:
                writer = csv.writer(csv_file)
                writer.writerow(headers)
                writer.writerows(rows)

            for _ in range(2):
                stdout = io.StringIO()
                with patch(
                    "sys.argv",
                    ["review_sales.py", str(input_path), "--output-dir", str(output_dir)],
                ), contextlib.redirect_stdout(stdout):
                    self.assertEqual(main(), 0)
                self.assertIn("Cleaning summary", stdout.getvalue())

            cleaned_files = list(output_dir.glob("*.csv"))
            summary_files = list(output_dir.glob("*.txt"))
            self.assertEqual(len(cleaned_files), 2)
            self.assertEqual(len(summary_files), 2)
            self.assertEqual(
                {path.stem for path in cleaned_files},
                {path.stem for path in summary_files},
            )

            with cleaned_files[0].open(encoding="utf-8", newline="") as csv_file:
                cleaned_rows = list(csv.DictReader(csv_file))
            self.assertEqual(len(cleaned_rows), 2)
            self.assertEqual(cleaned_rows[0]["Date"], "2025-02-01")
            self.assertEqual(cleaned_rows[0]["Quantity"], "2")
            self.assertEqual(cleaned_rows[0]["Unit Price"], "1200.00")
            self.assertEqual(cleaned_rows[0]["Region"], "North")
            self.assertEqual(cleaned_rows[0]["Product"], "USB-C Dock")

            summary = summary_files[0].read_text(encoding="utf-8")
            self.assertIn("Cleaning summary", summary)
            self.assertIn("Exact duplicate rows removed: 1", summary)
            self.assertIn("Rows retained: 2", summary)
            self.assertIn("Sales value from 1 valid row(s): £2,400.00", summary)
            self.assertIn("Unrecognized quantity values preserved: 1", summary)
            self.assertIn("Unrecognized date values preserved: 1", summary)


if __name__ == "__main__":
    unittest.main()
