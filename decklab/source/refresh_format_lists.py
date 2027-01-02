"""Build the public Deck Lab restriction/point snapshot from documented data feeds.

No Konami HTML scraping and no additional YGOPRODeck calls. Use the daily
public-catalog operator cache. YAML Yugi publishes current vector JSONs;
refresh them at most once per 24 hours, keeping the last good snapshot on failure.
"""
from argparse import ArgumentParser
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import unicodedata
from urllib.request import Request, urlopen

FORMATS = ("TCG", "OCG")
URL = "https://dawnbrandbots.github.io/yaml-yugi-limit-regulation/{}/current.vector.json"
MAX_BYTES = 1_000_000


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    tmp.replace(path)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def valid_date(value, today):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Missing or malformed date")
    if date.fromisoformat(value) > date.fromisoformat(today):
        raise ValueError("Future effective date")
    return value


def validate_vector(value, today):
    if not isinstance(value, dict):
        raise ValueError("Invalid YAML Yugi vector")
    effective = valid_date(value.get("date"), today)
    regulation = value.get("regulation")
    if not isinstance(regulation, dict) or len(regulation) < 100:
        raise ValueError("Incomplete restriction vector")
    if any(not isinstance(k, str) or not re.fullmatch(r"[1-9]\d*", k) or type(v) is not int or v not in (0, 1, 2)
           for k, v in regulation.items()):
        raise ValueError("Invalid restriction row")
    return effective, regulation


def download(format):
    request = Request(URL.format(format.lower()), headers={"User-Agent": "DeckLab/1.0 (daily public reference)", "Accept": "application/json"})
    with urlopen(request, timeout=30) as response:
        body = response.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError("Vector response exceeds size limit")
    return json.loads(body)


def vectors(cache, refresh, now, fetch=download):
    """Atomic cache update; failed attempts also count toward daily cadence."""
    cache.mkdir(parents=True, exist_ok=True)
    state_file = cache / "state.json"
    state = read(state_file) if state_file.exists() else {}
    today = now.date().isoformat()
    if refresh:
        last = state.get("last_attempt")
        if last and now - datetime.fromisoformat(last) < timedelta(hours=24):
            refresh = False
        if refresh:
            state["last_attempt"] = now.isoformat()
            write(state_file, state)
            values = {f: fetch(f) for f in FORMATS}
            for v in values.values():
                validate_vector(v, today)
            # Store the pair as one validated object, not a half-updated pair.
            write(cache / "vectors.json", {"checked": today, "checked_at": now.isoformat(), "formats": values})
    bundle = read(cache / "vectors.json")
    valid_date(bundle.get("checked"), today)
    vals = bundle.get("formats")
    if not isinstance(vals, dict) or set(vals) != set(FORMATS):
        raise ValueError("Incomplete cached vector pair")
    for v in vals.values():
        validate_vector(v, today)
    return bundle


def misc(row):
    value = row.get("misc_info")
    return value[0] if isinstance(value, list) and value and isinstance(value[0], dict) else {}


def norm(value):
    return "".join(c for c in unicodedata.normalize("NFKC", value).casefold() if c.isalnum())


def public_catalog(data_dir):
    body = read(data_dir / "cards.json")
    rows = {r[0]: r for r in body["cards"]}
    overlay_path = data_dir / "catalog_delta.json"
    if overlay_path.exists():
        delta = read(overlay_path)
        if delta.get("version") != 1:
            raise ValueError("Unsupported catalog overlay")
        for row in delta["cards"]:
            if len(row) != 12 or type(row[0]) is not int or row[0] <= 0:
                raise ValueError("Invalid public catalog row")
            rows[row[0]] = row
    return rows


def public_id(card, catalog):
    """Match direct ID or a unique provider-declared artwork ID with the same name."""
    card_id, name = card.get("id"), card.get("name")
    if type(card_id) is not int or not isinstance(name, str):
        raise ValueError("Invalid provider card identity")
    def same(i):
        return type(i) is int and i in catalog and norm(catalog[i][1]) == norm(name)
    if same(card_id):
        return card_id
    gallery = {art.get("id") for art in card.get("card_images", []) if isinstance(art, dict) and same(art.get("id"))}
    if len(gallery) != 1:
        raise ValueError(f"No unique catalog artwork ID for {name} ({card_id})")
    return next(iter(gallery))


def provider_cache(cache):
    state = read(cache / "state.json")
    ver = state.get("catalog_version")
    if not isinstance(ver, str) or not re.fullmatch(r"\d+(?:\.\d+)*", ver):
        raise ValueError("Invalid provider version")
    # New catalog operators explicitly mark a matching, complete raw cache.
    # If an attempt failed or was interrupted, retain the prior public Lists
    # rather than giving yesterday's data today's verification date. Older
    # caches without this marker retain the existing validation behavior.
    if "catalog_verified_at" in state:
        verified = state.get("catalog_verified_at")
        if (not isinstance(verified, str) or not verified or verified != state.get("last_attempt")
                or state.get("catalog_observed_version") != ver):
            raise ValueError("Latest catalog check did not verify a matching raw cache")
        checked = verified[:10]
    else:
        checked = state.get("last_attempt", "")[:10]
    provider_date = state.get("catalog_provider_update", "")[:10] or checked
    cards_path, genesys_path = cache / f"cards-{ver}.json", cache / f"genesys-{ver}.json"
    cards_raw, genesys_raw = cards_path.read_bytes(), genesys_path.read_bytes()
    cards = json.loads(cards_raw)["data"]
    genesys = json.loads(genesys_raw)["data"]
    hashes = {"catalog_sha256": hashlib.sha256(cards_raw).hexdigest(), "genesys_sha256": hashlib.sha256(genesys_raw).hexdigest()}
    if len(cards) < 10000 or len(genesys) < 10000:
        raise ValueError("Incomplete daily provider cache")
    return ver, provider_date, checked, cards, genesys, hashes


def build(bundle, provider, catalog, today, previous=None, genesys_effective=None, verified_on=None,
          verified_releases=None, release_effective=None):
    ver, provider_date, provider_checked, cards, genesys_cards, hashes = provider
    valid_date(provider_date, today)
    valid_date(provider_checked, today)
    official_ids = {}
    for card in cards:
        cid = misc(card).get("konami_id")
        if type(cid) is not int or cid <= 0:
            continue
        if cid in official_ids:
            raise ValueError(f"Duplicate Konami ID {cid}")
        official_ids[cid] = card
    formats = {}
    verified_releases = verified_releases or {}
    if set(verified_releases) - set(FORMATS):
        raise ValueError("Invalid release format")
    if verified_releases and not release_effective:
        raise ValueError("Verified releases require an official effective date")
    for f in FORMATS:
        effective, regulation = validate_vector(bundle["formats"][f], today)
        rows = []
        for cid, limit in regulation.items():
            if int(cid) not in official_ids:
                raise ValueError(f"Unmapped Konami ID {cid} in {f}")
            rows.append([public_id(official_ids[int(cid)], catalog), limit])
        if len({r[0] for r in rows}) != len(rows):
            raise ValueError(f"Duplicate public ID in {f}")
        formats[f] = {"effective": effective, "checked": bundle["checked"], "vector_sha256": digest(bundle["formats"][f]), "rows": sorted(rows)}
        # An omitted ID alone is not proof of unlimited status. Remember only
        # explicitly verified releases, and drop them if restricted again.
        previous_format = (previous or {}).get("formats", {}).get(f, {})
        restricted = {cid for cid, _ in rows}
        releases = {}
        for cid, released in previous_format.get("released", []):
            if type(cid) is not int or cid not in catalog or valid_date(released, today) > effective:
                raise ValueError("Invalid prior verified release")
            if cid not in restricted:
                releases[cid] = released
        new_releases = verified_releases.get(f, [])
        if new_releases:
            if valid_date(release_effective, today) != effective or not previous_format or previous_format["effective"] >= effective:
                raise ValueError("Verified releases must match a new effective list")
            old_restricted = {cid for cid, _ in previous_format["rows"]}
            if any(type(cid) is not int or cid not in old_restricted or cid not in catalog or cid in restricted for cid in new_releases):
                raise ValueError("Verified release must be a formerly restricted public ID absent from the new vector")
            releases.update({cid: effective for cid in new_releases})
        if releases:
            formats[f]["released"] = sorted([[cid, released] for cid, released in releases.items()])
    points = []
    for card in genesys_cards:
        n = misc(card).get("genesys_points")
        if type(n) is not int or n < 0:
            raise ValueError("Invalid Genesys points field")
        if not n:  # Do not treat unlisted cards as explicit zero-point entries.
            continue
        kind = card.get("type", "")
        if any(s in kind for s in ("Link", "Pendulum", "Token")):
            raise ValueError("Unexpected pointed card excluded by format")
        points.append([public_id(card, catalog), n])
    if len(points) < 100 or len({r[0] for r in points}) != len(points):
        raise ValueError("Incomplete or duplicate Genesys list")
    points.sort()
    old_gen = (previous or {}).get("formats", {}).get("Genesys", {})
    effective, verified = None, None
    if genesys_effective:
        effective = valid_date(genesys_effective, today)
        verified = valid_date(verified_on, today)
        if verified < effective:
            raise ValueError("Verification before effective date")
    elif old_gen.get("rows") == points:
        effective, verified = old_gen.get("effective"), old_gen.get("verified")
    # Fail closed for dramatic drops instead of presenting a partial cache as complete.
    for f, rows in [*( (f, formats[f]["rows"]) for f in FORMATS), ("Genesys", points)]:
        old_rows = (previous or {}).get("formats", {}).get(f, {}).get("rows", [])
        if old_rows and len(rows) < .8 * len(old_rows):
            raise ValueError(f"{f} vector shrank unexpectedly; prior snapshot retained")
    formats["Genesys"] = {"effective": effective, "verified": verified, "checked": provider_checked,
                          "provider_date": provider_date, "rows": points}
    return {"version": 1, "provider_version": ver, "provider_hashes": hashes, "formats": formats}


def same_list_content(previous, result):
    """Date-only checks and provider metadata changes need no publication."""
    if not previous or previous.get("version") != result.get("version"):
        return False
    a, b = previous.get("formats", {}), result["formats"]
    return set(a) == set(b) and all(
        all(a[f].get(key) == b[f].get(key) for key in ("rows", "effective", "verified"))
        and a[f].get("released", []) == b[f].get("released", []) for f in b
    )


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, required=True, help="Persistent YAML Yugi cache outside the repository")
    parser.add_argument("--provider-cache", type=Path, required=True, help="Daily public-data operator cache")
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parents[1] / "data")
    parser.add_argument("--refresh", action="store_true", help="Check YAML Yugi once per 24 hours")
    parser.add_argument("--genesys-effective", help="Only set after independent official effective-date verification")
    parser.add_argument("--verified-on", help="Date of that verification")
    parser.add_argument("--verified-release", action="append", default=[], help="Independently verified release FORMAT:PUBLIC_ID, repeatable")
    parser.add_argument("--release-effective", help="Official effective date for explicitly verified releases")
    args = parser.parse_args()
    verified_releases = {}
    for item in args.verified_release:
        fmt, _, cid = item.partition(":")
        if fmt not in FORMATS or not re.fullmatch(r"[1-9]\d*", cid):
            parser.error("Verified release must be TCG:PUBLIC_ID or OCG:PUBLIC_ID")
        verified_releases.setdefault(fmt, []).append(int(cid))
    now = datetime.now(timezone.utc)
    bundle = vectors(args.cache_dir, args.refresh, now)
    output = args.data_dir / "format_lists.json"
    previous = read(output) if output.exists() else None
    result = build(bundle, provider_cache(args.provider_cache), public_catalog(args.data_dir),
                   now.date().isoformat(), previous, args.genesys_effective, args.verified_on,
                   verified_releases, args.release_effective)
    if same_list_content(previous, result):
        print("Restriction and point content unchanged; keeping published snapshot dates")
    else:
        write(output, result)
    for f, val in result["formats"].items():
        print(f"{f}: {len(val['rows'])} entries; effective {val['effective'] or 'not independently dated'}")


if __name__ == "__main__":
    main()
