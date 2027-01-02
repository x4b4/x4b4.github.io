"""Offline tests for the public restriction/point snapshot, no network."""
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import tempfile
import unittest
from collections import Counter
from refresh_format_lists import (
    build, vectors, validate_vector, public_id, public_catalog, same_list_content, provider_cache, write,
)


def fixture():
    today = "2026-12-23"
    cards = [
        {"id": 1000 + i, "name": f"Card {i}", "type": "Effect Monster",
         "misc_info": [{"konami_id": i, "genesys_points": 1 if i <= 100 else 0}],
         "card_images": [{"id": 1000 + i}]} for i in range(1, 105)
    ]
    public = {x["id"]: [x["id"], x["name"]] for x in cards}
    provider = ("1.0", today, today, cards, cards, {})
    vector = {"date": "2026-12-01", "regulation": {str(i): i % 3 for i in range(1, 105)}}
    bundle = {"checked": today, "formats": {"TCG": vector, "OCG": vector}}
    return today, bundle, provider, public


class FormatListsTests(unittest.TestCase):
    def test_identity_and_values(self):
        today, bundle, provider, public = fixture()
        snapshot = build(bundle, provider, public, today, genesys_effective="2026-12-21", verified_on=today)
        self.assertEqual(len(snapshot["formats"]["TCG"]["rows"]), 104)
        self.assertEqual(len(snapshot["formats"]["OCG"]["rows"]), 104)
        self.assertEqual(len(snapshot["formats"]["Genesys"]["rows"]), 100)
        self.assertEqual(snapshot["formats"]["Genesys"]["effective"], "2026-12-21")
        self.assertEqual(snapshot["formats"]["Genesys"]["rows"][0], [1001, 1])
        unchanged = build(bundle, provider, public, today, snapshot)
        self.assertTrue(same_list_content(snapshot, unchanged))
        provider[4][0]["misc_info"][0]["genesys_points"] = 2
        changed = build(bundle, provider, public, today, snapshot)
        self.assertIsNone(changed["formats"]["Genesys"]["effective"])
        self.assertFalse(same_list_content(snapshot, changed))

    def test_verified_releases_are_explicit_and_survive_until_restricted(self):
        today, bundle, provider, public = fixture()
        previous = build(bundle, provider, public, today)
        new_vector = {"date": today, "regulation": dict(bundle["formats"]["OCG"]["regulation"])}
        del new_vector["regulation"]["1"]
        del new_vector["regulation"]["2"]
        changed = {"checked": today, "formats": {**bundle["formats"], "OCG": new_vector}}
        ordinary = build(changed, provider, public, today, previous)
        self.assertNotIn("released", ordinary["formats"]["OCG"])
        explicit = build(changed, provider, public, today, previous,
                         verified_releases={"OCG": [1001]}, release_effective=today)
        self.assertEqual(explicit["formats"]["OCG"]["released"], [[1001, today]])
        self.assertNotIn(1002, dict(explicit["formats"]["OCG"]["released"]))
        self.assertFalse(same_list_content(ordinary, explicit))
        self.assertTrue(same_list_content(explicit, build(changed, provider, public, today, explicit)))
        for invalid in (1003, 9999):
            with self.assertRaisesRegex(ValueError, "formerly restricted"):
                build(changed, provider, public, today, previous,
                      verified_releases={"OCG": [invalid]}, release_effective=today)
        with self.assertRaisesRegex(ValueError, "new effective list"):
            build(changed, provider, public, today, previous,
                  verified_releases={"OCG": [1001]}, release_effective="2026-12-02")
        new_vector["regulation"]["1"] = 2
        restricted = build(changed, provider, public, today, explicit)
        self.assertNotIn("released", restricted["formats"]["OCG"])
        self.assertIn([1001, 2], restricted["formats"]["OCG"]["rows"])

    def test_future_and_invalid_vectors(self):
        today, bundle, provider, public = fixture()
        bad = {"date": "2027-01-01", "regulation": bundle["formats"]["OCG"]["regulation"]}
        with self.assertRaises(ValueError):
            validate_vector(bad, today)
        with self.assertRaises(ValueError):
            validate_vector({"date": today, "regulation": {"1": 0}}, today)
        with self.assertRaises(ValueError):
            validate_vector({"date": today, "regulation": {str(i): True for i in range(1, 102)}}, today)
        del public[1001]
        with self.assertRaises(ValueError):
            build(bundle, provider, public, today)

    def test_artwork_identity_is_never_guessed(self):
        card = {"id": 12, "name": "Sample", "card_images": [{"id": 11}, {"id": 12}]}
        self.assertEqual(public_id(card, {11: [11, "Sample"]}), 11)
        with self.assertRaises(ValueError):
            public_id(card, {11: [11, "Different"]})
        with self.assertRaises(ValueError):
            public_id(card, {13: [13, "Sample"]})

    def test_cache_throttle_and_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            today, bundle, _, _ = fixture()
            now = datetime.fromisoformat(today).replace(tzinfo=timezone.utc)
            calls = []
            fetch = lambda f: calls.append(f) or bundle["formats"][f]
            vectors(p, True, now, fetch)
            self.assertEqual(calls, ["TCG", "OCG"])
            old = (p / "vectors.json").read_bytes()
            vectors(p, True, now + timedelta(hours=23), fetch)
            self.assertEqual(calls, ["TCG", "OCG"])
            def fail(f):
                if f == "OCG":
                    raise ValueError("Unavailable")
                return fetch(f)
            with self.assertRaises(ValueError):
                vectors(p, True, now + timedelta(hours=24), fail)
            self.assertEqual(old, (p / "vectors.json").read_bytes())
            vectors(p, True, now + timedelta(hours=25), fetch)
            self.assertEqual(calls, ["TCG", "OCG", "TCG"])

    def test_provider_cache_requires_matching_verified_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            now = "2026-12-25T05:45:35+00:00"
            state = {"catalog_version": "148.50", "catalog_provider_update": "2026-12-22 16:05:43",
                     "last_attempt": now, "catalog_observed_version": "148.50", "catalog_verified_at": now}
            payload = {"data": [{"id": i, "name": f"Card {i}"} for i in range(1, 10001)]}
            for kind in ("cards", "genesys"):
                write(p / f"{kind}-148.50.json", payload)
            write(p / "state.json", state)
            verified = provider_cache(p)
            self.assertEqual(verified[:3], ("148.50", "2026-12-22", "2026-12-25"))
            for bad in (
                {**state, "catalog_verified_at": None},
                {**state, "catalog_verified_at": "2026-12-24T05:45:35+00:00"},
                {**state, "catalog_observed_version": "148.51"},
            ):
                write(p / "state.json", bad)
                with self.assertRaisesRegex(ValueError, "did not verify a matching raw cache"):
                    provider_cache(p)
            # Existing pre-marker caches still follow the original validation.
            legacy = {k: v for k, v in state.items() if k not in ("catalog_observed_version", "catalog_verified_at")}
            write(p / "state.json", legacy)
            self.assertEqual(provider_cache(p)[:3], verified[:3])

    def test_published_snapshot(self):
        data_dir = Path(__file__).resolve().parents[1] / "data"
        catalog = public_catalog(data_dir)
        snapshot = json.loads((data_dir / "format_lists.json").read_text())
        self.assertEqual(snapshot["version"], 1)
        for fmt, info in snapshot["formats"].items():
            rows = info["rows"]
            self.assertGreaterEqual(len(rows), 100)
            self.assertEqual(len({i for i, _ in rows}), len(rows))
            for cid, val in rows:
                self.assertIn(cid, catalog)
                self.assertIs(type(val), int)
                self.assertTrue(val > 0 if fmt == "Genesys" else val in (0, 1, 2))
            if info.get("effective") == "2026-10-19" and fmt == "TCG":
                self.assertEqual(Counter(v for _, v in rows), {0: 156, 1: 93, 2: 7})
            if info.get("effective") == "2026-10-01" and fmt == "OCG":
                self.assertEqual(Counter(v for _, v in rows), {0: 94, 1: 95, 2: 13})
            if info.get("effective") == "2027-01-01" and fmt == "OCG":
                self.assertEqual(Counter(v for _, v in rows), {0: 93, 1: 99, 2: 12})
                self.assertEqual(dict(info.get("released", [])), {
                    49238328: "2027-01-01", 77103950: "2027-01-01",
                    90241276: "2027-01-01", 90361010: "2027-01-01"})
            for cid, released in info.get("released", []):
                self.assertIn(fmt, ("TCG", "OCG"))
                self.assertIn(cid, catalog)
                self.assertNotIn(cid, dict(rows))
                self.assertLessEqual(released, info["effective"])
            if info.get("effective") == "2026-12-21" and fmt == "Genesys":
                self.assertEqual(len(rows), 803)


if __name__ == "__main__":
    unittest.main()
