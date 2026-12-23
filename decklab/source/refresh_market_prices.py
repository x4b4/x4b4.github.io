"""Export exact TCGplayer market-price rows for ranked-card sets via TCGCSV.

Run once daily from an operator machine, never from the browser:
    python decklab/source/refresh_market_prices.py --cache-dir /private/cache/tcgcsv --refresh
    python decklab/source/stamp.py
Without --refresh, export the newest already-downloaded snapshot offline.
Raw responses stay outside the public checkout. The generated JSON is deliberately
restricted to exact ranked products and exact catalog cards in the covered sets.
"""
import argparse
import json
import math
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://tcgcsv.com/"
USER_AGENT = "DeckLab-RankedCardCache/1.0"
MAX_BYTES = 20_000_000


def norm(value):
    return " ".join(unicodedata.normalize("NFC", str(value)).split()).casefold()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    tmp.replace(path)


def results(path):
    if not path.exists():
        return []
    obj = read_json(path)
    if obj.get("success") is not True or not isinstance(obj.get("results"), list):
        raise ValueError(f"Invalid cached response: {path.name}")
    return obj["results"]


def download(path):
    time.sleep(0.12)
    req = Request(BASE + path, headers={"User-Agent": USER_AGENT, "Accept": "application/json, text/plain"})
    with urlopen(req, timeout=20) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Provider response is too large")
    return raw


def exact_groups(groups, sets):
    output = {}
    for set_name in sets:
        found = [g for g in groups if norm(g.get("name", "")) == norm(set_name)
                 and g.get("categoryId") == 2 and type(g.get("groupId")) is int]
        if len(found) == 1:
            output[set_name] = found[0]
    return output


def newest_cache(cache):
    candidates = sorted(p for p in cache.glob("*Z") if p.is_dir() and (p / "timestamp.txt").exists() and (p / "groups.json").exists())
    return candidates[-1] if candidates else None


def refresh(cache, sets, published_at=None):
    """Check once per 24 hours. Never retry a failed daily group response."""
    cache.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    checked = cache / "last-checked.txt"
    previous = newest_cache(cache)
    if checked.exists():
        last = datetime.fromisoformat(checked.read_text().strip())
        if now - last < timedelta(hours=24):
            if previous:
                return previous
            raise RuntimeError("Provider already checked within the last 24 hours; no cached snapshot yet")
    # Record attempt before network, so failures do not cause repeated requests.
    checked.write_text(now.isoformat() + "\n")
    raw_date = download("last-updated.txt").decode().strip()
    stamp = datetime.fromisoformat(raw_date)
    if stamp.tzinfo is None or stamp > now + timedelta(minutes=5):
        raise ValueError("Invalid provider timestamp")
    target = cache / stamp.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if previous and target.name <= previous.name:
        return previous
    # When an operator's raw cache is missing, a published build of this
    # same date still proves there is no new provider data to download.
    if published_at and stamp <= published_at:
        return None
    target.mkdir(exist_ok=True)
    # Mark build time even if a later request fails; no partial price is guessed.
    (target / "timestamp.txt").write_text(raw_date + "\n")
    def save(path, endpoint):
        if path.exists():
            return
        try:
            raw = download(endpoint)
            payload = json.loads(raw)
            if payload.get("success") is not True or not isinstance(payload.get("results"), list):
                raise ValueError("Invalid provider response")
            path.write_bytes(raw)
        except (URLError, TimeoutError, ValueError, OSError, TypeError) as err:
            print(f"Unavailable {endpoint}: {err}")
    save(target / "groups.json", "tcgplayer/2/groups")
    if not (target / "groups.json").exists():
        raise RuntimeError("Groups unavailable; leaving the prior public snapshot unchanged")
    for g in exact_groups(results(target / "groups.json"), sets).values():
        gid = g["groupId"]
        save(target / f"{gid}-products.json", f"tcgplayer/2/{gid}/products")
        save(target / f"{gid}-prices.json", f"tcgplayer/2/{gid}/prices")
    return target


def market_value(value):
    return value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None


def resolve_card(name, catalog_by_name):
    """Exact name first; then exact base name of the provider's parenthesized variant."""
    base = norm(name)
    if base in catalog_by_name:
        return catalog_by_name[base]
    variant = re.fullmatch(r"(.+)\s+\([^()]+\)", str(name))
    return catalog_by_name.get(norm(variant.group(1))) if variant else None


def export_snapshot(home, catalog, cache):
    market = home["market"]
    ranked = [(full, set_name) for band in market["bands"] for _, full, set_name, _ in band["cards"]]
    sets = sorted({s for _, s in ranked}, key=norm)
    group_map = exact_groups(results(cache / "groups.json"), sets)
    catalog_by_name = {}
    for card in catalog["cards"]:
        key = norm(card[1])
        # Never pick one when an exact name is duplicated.
        catalog_by_name[key] = card[0] if key not in catalog_by_name else None
    ranked_ids = {resolve_card(name, catalog_by_name) for name, _ in ranked} - {None}
    ranked_keys = {(norm(name), norm(set_name)) for name, set_name in ranked}
    rows, coverage = [], []
    for set_name in sets:
        g = group_map.get(set_name)
        if not g:
            coverage.append({"set_name": set_name, "group_id": None, "catalog_available": False, "prices_available": False})
            continue
        gid = g["groupId"]
        product_path = cache / f"{gid}-products.json"
        price_path = cache / f"{gid}-prices.json"
        products, prices = results(product_path), results(price_path)
        coverage.append({"set_name": set_name, "group_id": gid, "abbreviation": g.get("abbreviation"),
                         "catalog_available": product_path.exists(), "prices_available": price_path.exists()})
        by_product = {}
        for price in prices:
            pid, edition = price.get("productId"), price.get("subTypeName")
            if type(pid) is not int or not isinstance(edition, str) or not edition.strip():
                continue
            # Duplicate prices with inconsistent values are not authoritative.
            variants_db = by_product.setdefault(pid, {})
            val = market_value(price.get("marketPrice"))
            old = variants_db.get(edition, val)
            variants_db[edition] = val if old == val else None
        by_id = {}
        for product in products:
            pid = product.get("productId")
            if type(pid) is int:
                by_id.setdefault(pid, []).append(product)
        for pid, matches in by_id.items():
            if len(matches) != 1 or pid <= 0:
                continue
            product = matches[0]
            name = product.get("name")
            if not isinstance(name, str) or product.get("groupId") != gid or product.get("categoryId") != 2:
                continue
            detail = {x.get("name"): x.get("value") for x in product.get("extendedData", []) if isinstance(x, dict)}
            number, rarity = detail.get("Number"), detail.get("Rarity")
            if not isinstance(number, str) or not number.strip() or not isinstance(rarity, str) or not rarity.strip():
                continue  # exclude sealed products and unverified identities
            card_id = resolve_card(name, catalog_by_name)
            if (norm(name), norm(set_name)) not in ranked_keys and card_id not in ranked_ids:
                continue
            editions = by_product.get(pid) or {None: None}
            for edition, val in sorted(editions.items(), key=lambda pair: norm(pair[0])):
                rows.append({"product_id": pid, "group_id": gid, "set_name": set_name, "product_name": name,
                             "number": number, "rarity": rarity, "edition": edition, "market_price": val,
                             "url": f"https://www.tcgplayer.com/product/{pid}", "card_id": card_id})
    rows.sort(key=lambda r: (norm(r["set_name"]), norm(r["product_name"]), r["product_id"], norm(r["edition"])))
    counts = {"ranked_rows": len(ranked), "matched_rows": 0, "priced_rows": 0}
    for name, set_name in ranked:
        matches = [r for r in rows if norm(r["product_name"]) == norm(name) and norm(r["set_name"]) == norm(set_name)]
        if matches:
            counts["matched_rows"] += 1
            if any(r["market_price"] is not None for r in matches):
                counts["priced_rows"] += 1
    stamp = datetime.fromisoformat((cache / "timestamp.txt").read_text().strip())
    if stamp.tzinfo is None:
        raise ValueError("Provider build time lacks timezone")
    return {"version": 1, "source": BASE, "updated_at": stamp.astimezone(timezone.utc).isoformat(),
            "groups": coverage, "counts": counts, "rows": rows}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache-dir", required=True, type=Path, help="Outside public repository, persistent operator cache")
    p.add_argument("--refresh", action="store_true", help="Check TCGCSV at most once in each 24 hours")
    p.add_argument("--home", type=Path, default=ROOT / "data/home.json")
    p.add_argument("--catalog", type=Path, default=ROOT / "data/cards.json")
    p.add_argument("--out", type=Path, default=ROOT / "data/market_prices.json")
    args = p.parse_args()
    if args.cache_dir.resolve().is_relative_to(ROOT.parent.resolve()):
        raise ValueError("Raw cache must stay outside the public repository")
    home, catalog = read_json(args.home), read_json(args.catalog)
    sets = sorted({r[2] for b in home["market"]["bands"] for r in b["cards"]}, key=norm)
    published_at = None
    if args.out.exists():
        published_at = datetime.fromisoformat(read_json(args.out)["updated_at"])
    dated = refresh(args.cache_dir, sets, published_at) if args.refresh else newest_cache(args.cache_dir)
    if dated is None:
        if published_at is not None and args.refresh:
            print("No new provider build; existing public snapshot unchanged")
            return
        raise RuntimeError("No cached TCGCSV build available")
    snap = export_snapshot(home, catalog, dated)
    write_json(args.out, snap)
    print(snap["updated_at"], snap["counts"], len(snap["rows"]), "verified product/edition rows")


if __name__ == "__main__":
    main()
