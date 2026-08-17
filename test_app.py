import tempfile
import unittest
from pathlib import Path

from app import Store, format_price, history_matches, parse_price, read_preset_file


class PriceTests(unittest.TestCase):
    def test_parse_and_format(self):
        self.assertEqual(parse_price("￥1,299.50"), 1299.5)
        self.assertEqual(parse_price("文字"), 0)
        self.assertEqual(format_price(1299.5), "1299.5")
        self.assertEqual(format_price(800), "800")


class HistoryTests(unittest.TestCase):
    def test_prefix_is_before_contains(self):
        history = {
            "a": {"name": "5600散片", "price": "800", "updated": 1},
            "b": {"name": "R5 5600", "price": "850", "updated": 2},
        }
        self.assertEqual([x["name"] for x in history_matches(history, "5")], ["5600散片", "R5 5600"])

    def test_remember_overwrites_price(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / "data.json")
            store.remember("5600散片", "800")
            store.remember("5600散片", "760")
            self.assertEqual(store.data["history"]["5600散片"]["price"], "760")

    def test_forget_removes_preset(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / "data.json")
            store.remember("5600散片", "800")
            self.assertTrue(store.forget("5600散片"))
            self.assertFalse(store.forget("5600散片"))
            self.assertEqual(history_matches(store.data["history"], "5"), [])


class ImportTests(unittest.TestCase):
    def test_csv_import_with_header_and_quotes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "presets.csv"
            path.write_text('名称,价格\n"5600,散片",680\nRTX 4060,2199\n', encoding="utf-8-sig")
            self.assertEqual(
                read_preset_file(path),
                [("5600,散片", "680"), ("RTX 4060", "2199")],
            )

    def test_txt_import_with_tabs(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "presets.txt"
            path.write_text("名称\t价格\n5600散片\t680\n", encoding="utf-8")
            self.assertEqual(read_preset_file(path), [("5600散片", "680")])


if __name__ == "__main__":
    unittest.main()
