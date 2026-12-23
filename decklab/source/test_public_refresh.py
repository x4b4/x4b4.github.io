"""Offline tests of daily public card/news overlay; no network."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime, timezone
from unittest.mock import patch

from refresh_public_data import EMPTY, catalog_overlay, card_records, news_rows, refresh, region_limit, safe_url, validated_version


def row(cid, name, tcg=3, ocg=3, gp=0):
    return [cid, name, "Effect Monster", "Warrior", "DARK", 4, 1000, 1000, 1.0, tcg, ocg, gp]


def raw(cid, name, formats=("TCG", "OCG"), desc="Old card text", ban=None, points=0):
    rec = {"id": cid, "name": name, "type": "Effect Monster", "race": "Warrior", "attribute": "DARK",
           "level": 4, "atk": 1000, "def": 1000, "desc": desc,
           "card_prices": [{"tcgplayer_price": "1.00"}],
           "misc_info": [{"formats": list(formats), "genesys_points": points, "tcg_date": "2025-01-01", "ocg_date": "2025-01-01"}]}
    if ban is not None:
        rec["banlist_info"] = ban
    return rec


class PublicRefreshTests(unittest.TestCase):
    def test_additive_source_updates_and_aliases(self):
        base = {"cards": [row(1, "Alpha"), row(2, "Beta", 1, 2, 4)], "aliases": {"10": 1}}
        texts = {"1": "Old card text", "2": "Old card text"}
        cards = {1: raw(1, "Alpha", desc="New card text", ban={"ban_tcg": "Limited"}),
                 2: raw(2, "Beta", formats=(), desc="Old card text"),
                 3: raw(3, "New card", desc="New addition"), 10: raw(10, "Artwork variant")}
        genesys = {1: raw(1, "Alpha", points=3), 3: raw(3, "New card", points=0)}
        result, cat_changed, format_changed = catalog_overlay(base, texts, EMPTY, cards, genesys, "148.50", "2026-12-22 16:05:43", "2026-12-23")
        self.assertTrue(cat_changed and format_changed)
        delta = {r[0]: r for r in result["cards"]}
        self.assertEqual(delta[1][9:], [1, 3, 3])
        self.assertEqual(delta[3][9:], [3, 3, 0])
        self.assertNotIn(2, delta)  # unverified old fields remain exactly as in base
        self.assertNotIn(10, delta)
        self.assertEqual(result["texts"], {"1": "New card text", "3": "New addition"})
        self.assertEqual(base["aliases"], {"10": 1})
        result2, c2, f2 = catalog_overlay(base, texts, result, cards, genesys, "148.51", "2026-12-23 16:00:00", "2026-12-24")
        self.assertEqual(result2, result)  # no date bump for unchanged data
        self.assertFalse(c2 or f2)

    def test_canonical_art_rotation_and_future_release(self):
        base = {"cards": [row(1, "Rotating Card", 3, 3, 2), row(2, "Future Card", None, None, None)], "aliases": {"10": 1}}
        texts = {"1": "Old card text", "2": "Old card text"}
        rotated = raw(11, "Rotating Card", desc="New canonical provider text", points=6)
        rotated["card_images"] = [{"id": 1}, {"id": 11}, {"id": 10}]
        future = raw(2, "Future Card", points=8)
        future["misc_info"][0]["tcg_date"] = "2027-01-01"
        del future["misc_info"][0]["ocg_date"]
        # A same-name product without verified image identity must not duplicate.
        ambiguous = raw(12, "Rotating Card", points=9)
        result, _, _ = catalog_overlay(base, texts, EMPTY, {11: rotated, 2: future, 12: ambiguous},
                                        {11: rotated, 2: future, 12: ambiguous}, "148.50", "", "2026-12-23")
        delta = {r[0]: r for r in result["cards"]}
        self.assertEqual(set(delta), {1})
        self.assertEqual(delta[1][11], 6)
        self.assertEqual(result["texts"], {"1": "New canonical provider text"})
        self.assertEqual(base["aliases"], {"10": 1})
        self.assertEqual(region_limit(future, "tcg", None, "2026-12-23"), (None, False))
        self.assertEqual(region_limit(future, "ocg", 2, "2026-12-23"), (2, True))

    def test_partial_and_unknown_membership_fail_closed(self):
        base = {"cards": [row(i, str(i)) for i in range(1, 21)], "aliases": {}}
        texts = {str(i): "Old card text" for i in range(1, 21)}
        with self.assertRaises(ValueError):
            catalog_overlay(base, texts, EMPTY, {i: raw(i, str(i)) for i in range(1, 6)}, None, "1", "", "2026-12-23")
        self.assertEqual(region_limit(raw(1, "Alpha", formats=("OCG",)), "TCG", 2), (2, True))
        self.assertEqual(region_limit(raw(1, "Alpha", ban={"ban_tcg": "Not a real status"}), "TCG", 1), (1, True))
        self.assertEqual(region_limit(raw(1, "Alpha", formats=("TCG",)), "TCG", None), (3, False))
        with self.assertRaises(ValueError):
            card_records(json.dumps({"data": [raw(1, "Alpha"), raw(1, "Duplicate")]}).encode())

    def test_news_safe_preview_and_source_links(self):
        xml = b"""<rss version="2.0"><channel>
        <item><title>News One</title><link>https://ygorganization.com/one/</link><description><![CDATA[<p>Short news &amp; cards.</p><script>bad</script>]]></description><pubDate>Tue, 22 Dec 2026 17:25:49 +0000</pubDate><category>News</category></item>
        <item><title>Rush</title><link>https://ygorganization.com/rush/</link><description>Skip</description><pubDate>Tue, 22 Dec 2026 18:25:49 +0000</pubDate><category>Rush Duel</category></item>
        <item><title>External</title><link>https://untrusted.example/</link><description>Skip</description><pubDate>Tue, 22 Dec 2026 18:25:49 +0000</pubDate></item>
        <item><title>News Two</title><link>https://ygorganization.com/two/</link><description><![CDATA[<img src="https://cdn.ygorganization.com/x.jpg"/>News text]]></description><pubDate>Mon, 21 Dec 2026 20:00:00 +0000</pubDate></item>
        </channel></rss>"""
        rows = news_rows(xml)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], ["News One", "https://ygorganization.com/one/", "Short news & cards.", None, "2026-12-22"])
        self.assertEqual(rows[1][3], "https://cdn.ygorganization.com/x.jpg")
        self.assertIsNone(safe_url("https://ygorganization.com.evil/"))
        with self.assertRaises(ValueError):
            news_rows(b'<!DOCTYPE unsafe><rss/>')

    def test_version_and_daily_guard(self):
        self.assertEqual(validated_version(b'[{"database_version":"148.50","last_update":"2026-12-22 16:05:43"}]'), ("148.50", "2026-12-22 16:05:43"))
        now = datetime.now(timezone.utc)
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "state.json").write_text(json.dumps({"last_attempt": now.isoformat()}))
            with patch("refresh_public_data.request") as provider:
                refresh(Path("unreadable-data"), p, now)
                provider.assert_not_called()


if __name__ == "__main__":
    unittest.main()
