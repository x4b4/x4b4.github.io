"""Offline tests for exact TCGCSV product/edition snapshot export."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch

from refresh_market_prices import export_snapshot, exact_groups, market_value, resolve_card, refresh


class ExportTests(unittest.TestCase):
    def test_exact_names_sets_and_editions(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            def save(name, rows):
                (p / name).write_text(json.dumps({"success": True, "results": rows}))
            (p / "timestamp.txt").write_text("2026-12-22T20:05:36+0000")
            save("groups.json", [{"groupId": 1, "categoryId": 2, "name": "Example Set"},
                                 {"groupId": 2, "categoryId": 2, "name": "Other Set"}])
            def product(pid, name, group=1, rarity="Ultra Rare"):
                return {"productId": pid, "name": name, "categoryId": 2, "groupId": group,
                        "extendedData": [{"name": "Number", "value": "EX-001"}, {"name": "Rarity", "value": rarity}]}
            save("1-products.json", [product(11, "Sample Card"), product(12, "Sample Card (Secret Rare)", rarity="Secret Rare"),
                                     product(13, "Sample Card Too"), product(14, "Sample Card (Legitimate Name)")])
            save("1-prices.json", [{"productId": 11, "subTypeName": "1st Edition", "marketPrice": 1.05},
                                   {"productId": 11, "subTypeName": "Unlimited", "marketPrice": 0.85},
                                   {"productId": 12, "subTypeName": "1st Edition", "marketPrice": 5.05},
                                   {"productId": 12, "subTypeName": "1st Edition", "marketPrice": 7.05}])
            save("2-products.json", [product(20, "Sample Card", 2)])
            home = {"market": {"bands": [{"cards": [[1, "Sample Card", "Example Set", 50.0],
                                                    [2, "Sample Card (Secret Rare)", "Example Set", 75.0],
                                                    [3, "Sample Card", "Other Set", 25.0]]}]}}
            catalog = {"cards": [[100, "Sample Card"], [101, "Sample Card (Legitimate Name)"]]}
            snapshot = export_snapshot(home, catalog, p)
            self.assertEqual(snapshot["counts"], {"ranked_rows": 3, "matched_rows": 3, "priced_rows": 1})
            self.assertEqual(snapshot["updated_at"], "2026-12-22T20:05:36+00:00")
            self.assertEqual({r["product_id"] for r in snapshot["rows"]}, {11, 12, 20})
            self.assertEqual([r["market_price"] for r in snapshot["rows"] if r["product_id"] == 11], [1.05, .85])
            self.assertIsNone(next(r for r in snapshot["rows"] if r["product_id"] == 12)["market_price"])
            self.assertIsNone(next(r for r in snapshot["rows"] if r["product_id"] == 20)["market_price"])
            self.assertEqual(next(r for r in snapshot["rows"] if r["product_id"] == 20)["url"], "https://www.tcgplayer.com/product/20")
            self.assertEqual(snapshot["groups"][1]["prices_available"], False)
            self.assertEqual({r["card_id"] for r in snapshot["rows"]}, {100})

    def test_operator_does_not_repeat_downloads_same_day(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            stamp = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=1)
            dated = root / stamp.strftime("%Y%m%dT%H%M%SZ")
            dated.mkdir()
            (dated / "timestamp.txt").write_text(stamp.isoformat())
            (dated / "groups.json").write_text(json.dumps({"success": True, "results": []}))
            (root / "last-checked.txt").write_text(datetime.now(timezone.utc).isoformat())
            with patch("refresh_market_prices.download") as download:
                self.assertEqual(refresh(root, ["Sample"]), dated)
                download.assert_not_called()
        with TemporaryDirectory() as tmp:
            # If raw cache was lost, the published timestamp still prevents
            # downloading a build we already served.
            root = Path(tmp)
            with patch("refresh_market_prices.download", return_value=stamp.isoformat().encode()) as download:
                self.assertIsNone(refresh(root, ["Sample"], stamp))
                download.assert_called_once_with("last-updated.txt")

    def test_no_fuzzy_or_duplicate_group_matches(self):
        groups = [{"name": "Set X", "categoryId": 2, "groupId": 1}, {"name": "Set X", "categoryId": 2, "groupId": 2},
                  {"name": "Set X Deluxe", "categoryId": 2, "groupId": 3}]
        self.assertEqual(exact_groups(groups, ["Set X", "Set"]), {})
        self.assertIsNone(resolve_card("Card X Extra", {"card x": 1}))
        self.assertEqual(resolve_card("Card X (Other)", {"card x": 1, "card x (other)": 2}), 2)
        self.assertEqual(market_value(0), 0)
        for bad in (None, "8.05", float("nan"), -1, True):
            self.assertIsNone(market_value(bad))


if __name__ == "__main__":
    unittest.main()
