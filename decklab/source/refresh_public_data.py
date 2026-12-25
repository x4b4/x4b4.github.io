"""Cloud-operator refresh of public Deck Lab catalog and news, no private app required.

Uses only documented YGOPRODeck v7 card endpoints and YGOrganization public RSS.
Run at most daily, with a persistent cache OUTSIDE the public repository:
    python decklab/source/refresh_public_data.py --cache-dir /path/to/cache
    python decklab/source/stamp.py
No tournament, market ranking, image, or raw response upload is performed.
A small generated overlay preserves every original card/text and deck artwork alias.
"""
import argparse
import hashlib
import html
import json
import math
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

ROOT = Path(__file__).resolve().parents[1]
API = "https://db.ygoprodeck.com/api/v7/"
RSS = "https://ygorganization.com/category/news/new-cards/feed"
UA = "DeckLab-PublicSnapshot/1.0"
BAN = {"Banned": 0, "Forbidden": 0, "Limited": 1, "Semi-Limited": 2, "Unlimited": 3}
MAX_CARDS = 90_000_000
MAX_RSS = 2_000_000
EMPTY = {"version": 1, "cards": [], "texts": {}, "sources": {}}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_json(path, fallback=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else fallback


def write_bytes(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_bytes(content)
    temp.replace(path)


def write_json(path, value):
    write_bytes(path, (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode())


def request(url, cap, headers=None):
    time.sleep(0.25)
    req = Request(url, headers={"User-Agent": UA, "Accept": "application/json, application/rss+xml, text/xml", **(headers or {})})
    with build_opener(NoRedirect()).open(req, timeout=90 if cap > MAX_RSS else 20) as r:
        raw = r.read(cap + 1)
        if len(raw) > cap:
            raise ValueError("Oversized source response")
        return raw, r.headers


def validated_version(raw):
    v = json.loads(raw)
    if not isinstance(v, list) or len(v) != 1 or not isinstance(v[0], dict):
        raise ValueError("Invalid public API version response")
    version = v[0].get("database_version")
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", version):
        raise ValueError("Invalid database version")
    updated = v[0].get("last_update")
    if not isinstance(updated, str) or not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", updated):
        raise ValueError("Invalid source update timestamp")
    return version, updated


def card_records(raw):
    response = json.loads(raw)
    records = response.get("data")
    if not isinstance(records, list) or not records:
        raise ValueError("Empty card response")
    out = {}
    for r in records:
        if not isinstance(r, dict):
            raise ValueError("Malformed card")
        cid = r.get("id")
        if type(cid) is not int or cid <= 0 or cid in out:
            raise ValueError("Invalid or duplicate card id")
        if not isinstance(r.get("name"), str) or not r["name"].strip() or not isinstance(r.get("type"), str):
            raise ValueError("Card name/type unavailable")
        out[cid] = r
    return out


def misc(row):
    value = row.get("misc_info")
    return value[0] if isinstance(value, list) and value and isinstance(value[0], dict) else {}


def available_formats(row):
    value = misc(row).get("formats")
    if not isinstance(value, list) or not value or not all(isinstance(x, str) for x in value):
        return None
    return {x.casefold() for x in value}


def released(row, region, today):
    value = misc(row).get(region.casefold() + "_date")
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        return datetime.fromisoformat(value).date() <= datetime.fromisoformat(today).date()
    except ValueError:
        return False


def region_limit(row, region, old, today=None):
    today = today or datetime.now(timezone.utc).date().isoformat()
    formats = available_formats(row)
    if formats is None or region.casefold() not in formats or not released(row, region, today):
        # No positive membership evidence: retain a last verified restriction.
        return old, old is not None
    info = row.get("banlist_info")
    if info is None:
        return 3, False  # documented card ban info is absent when unrestricted
    if not isinstance(info, dict):
        return old, old is not None
    key = "ban_" + region.casefold()
    if key not in info:
        return 3, False
    val = BAN.get(info[key]) if isinstance(info[key], str) else None
    return (val, False) if val is not None else (old, old is not None)


def genres_points(records, baseline_count):
    out = {}
    for cid, card in records.items():
        kind = card["type"]
        if "Link" in kind or "Pendulum" in kind or kind == "Token":
            continue
        formats = available_formats(card)
        if formats is None or "tcg" not in formats:
            continue
        points = card.get("genesys_points", misc(card).get("genesys_points"))
        if type(points) is int and points >= 0:
            out[cid] = points
        elif isinstance(points, str) and re.fullmatch(r"\d+", points):
            out[cid] = int(points)
    if len(out) < max(1, int(baseline_count * 0.90)):
        raise ValueError("Genesys response incomplete; prior points retained")
    return out


def finite_price(card, old):
    prices = card.get("card_prices")
    if not isinstance(prices, list) or not prices or not isinstance(prices[0], dict):
        return old
    val = prices[0].get("tcgplayer_price")
    if isinstance(val, bool):
        return old
    try:
        val = float(val)
        if math.isfinite(val) and val >= 0:
            return val if val else None
    except (TypeError, ValueError):
        pass
    return old


def optional(card, key, prior, value_type):
    if key not in card:
        return prior
    val = card[key]
    return val if val is None or type(val) is value_type else prior


def effective(base, base_text, overlay):
    cards = {r[0]: r for r in base["cards"]}
    cards.update({r[0]: r for r in overlay["cards"]})
    texts = dict(base_text)
    texts.update(overlay["texts"])
    return cards, texts


def stable_catalog_records(full, old, aliases):
    """Keep original public/deck canonical IDs when provider rotates artwork IDs.

    Resolve only a unique prior canonical via explicit image IDs and the same
    name; exact prior IDs win. Never resolve an ambiguous/name-only match.
    """
    old_names = {}
    for cid, row in old.items():
        old_names.setdefault(row[1].strip().casefold(), set()).add(cid)
    mapped, source_to_stable = {}, {}
    for cid, card in full.items():
        name = card["name"].strip().casefold()
        if cid in old and (cid not in aliases or aliases[cid] == cid):
            target = cid
        elif cid in aliases:
            target = aliases[cid]
            if target not in old or old[target][1].strip().casefold() != name:
                continue
        else:
            arts = card.get("card_images")
            image_ids = {x["id"] for x in arts if isinstance(x, dict) and type(x.get("id")) is int} if isinstance(arts, list) else set()
            matches = {aliases.get(i, i) for i in image_ids if aliases.get(i, i) in old and old[aliases.get(i, i)][1].strip().casefold() == name}
            if len(matches) == 1:
                target = next(iter(matches))
            elif matches or name in old_names:
                continue
            else:
                target = cid
        source_to_stable[cid] = target
        # If the provider exposes more than one row for the same old card,
        # prefer the exact established canonical. Conflicting rotations alone
        # are ambiguous, and should leave the prior row untouched.
        if target not in mapped:
            mapped[target] = (cid, card)
        elif cid == target:
            mapped[target] = (cid, card)
        elif mapped[target] is not None and mapped[target][0] != target:
            mapped[target] = None
    return {cid: v[1] for cid, v in mapped.items() if v is not None}, source_to_stable


def catalog_overlay(base, base_text, previous, full, genesys, version, provider_updated, today):
    old, old_text = effective(base, base_text, previous)
    original_ids = {r[0] for r in base["cards"]}
    if len(full) < max(1, int(len(original_ids) * .95)):
        raise ValueError("Catalog response suspiciously small, refusing overwrite")
    aliases = {int(k): int(v) for k, v in base["aliases"].items()}
    records, provider_ids = stable_catalog_records(full, old, aliases)
    known_in_source = original_ids & records.keys()
    if len(known_in_source) < max(1, int(len(original_ids) * .95)):
        raise ValueError("Catalog ID coverage too low, refusing overwrite")
    inherited_genesys = sum(r[11] is not None for r in old.values())
    points = None
    if genesys is not None:
        raw_points = genres_points(genesys, inherited_genesys)
        points = {}
        for provider_id, val in raw_points.items():
            target = provider_ids.get(provider_id)
            if target is None or target not in records:
                continue
            if target in points and points[target] != val:
                points[target] = None
            else:
                points[target] = val
    updated, texts = dict(old), dict(old_text)
    retained = 0
    for cid, card in records.items():
        prior = old.get(cid, [cid, "", "", None, None, None, None, None, None, None, None, None])
        name, kind = card["name"], card["type"]
        desc = card.get("desc")
        if not isinstance(desc, str) or not desc.strip():
            if cid not in old:
                continue  # no new unknown text card
        tcg, keep_t = region_limit(card, "tcg", prior[9], today)
        ocg, keep_o = region_limit(card, "ocg", prior[10], today)
        gp = prior[11]
        keep_g = gp is not None
        if "Link" in kind or "Pendulum" in kind or kind == "Token":
            gp, keep_g = None, False
        elif points is not None and points.get(cid) is not None and released(card, "tcg", today):
            gp, keep_g = points[cid], False
        retained += int(keep_t) + int(keep_o) + int(keep_g)
        level = optional(card, "linkval", prior[5], int) if "linkval" in card else optional(card, "level", prior[5], int)
        updated[cid] = [cid, name, kind, optional(card, "race", prior[3], str), optional(card, "attribute", prior[4], str),
                        level, optional(card, "atk", prior[6], int), optional(card, "def", prior[7], int),
                        finite_price(card, prior[8]), tcg, ocg, gp]
        if isinstance(desc, str) and desc.strip():
            texts[str(cid)] = desc.replace("\r\n", "\n")
    # Cards absent from the public source stay entirely unchanged, including restrictions.
    retained += sum(sum(x is not None for x in old[cid][9:12]) for cid in old.keys() - records.keys())
    if not original_ids.issubset(updated) or not all(str(cid) in texts for cid in updated):
        raise ValueError("Would lose catalog IDs or text")
    changed_catalog = any(old.get(cid, [])[:9] != r[:9] for cid, r in updated.items()) or texts != old_text
    changed_format = any(old.get(cid, [None] * 12)[9:] != r[9:] for cid, r in updated.items())
    sources = dict(previous.get("sources", {}))
    if changed_catalog:
        sources.update({"catalog_date": today, "catalog_version": version, "catalog_provider_update": provider_updated})
    if changed_format:
        sources.update({"format_date": today, "format_version": version, "prior_fields_retained": retained,
                        "genesys_verified": points is not None})
    # Metadata changes only alongside changed content, never on a no-op refresh.
    base_by_id = {r[0]: r for r in base["cards"]}
    rows = [r for cid, r in sorted(updated.items()) if base_by_id.get(cid) != r]
    delta_text = {k: v for k, v in sorted(texts.items()) if base_text.get(k) != v}
    return {"version": 1, "cards": rows, "texts": delta_text, "sources": sources}, changed_catalog, changed_format


def safe_url(raw, image=False):
    if not isinstance(raw, str) or len(raw) > 2048:
        return None
    try:
        u = urlsplit(raw.strip())
    except ValueError:
        return None
    hosts = {"cdn.ygorganization.com", "ygorganization.com"} if image else {"ygorganization.com"}
    if u.scheme != "https" or u.hostname not in hosts or u.username or u.password or u.port not in (None, 443):
        return None
    return raw.strip()


class Preview(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.image, self.hidden = [], None, 0
    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1
        if tag == "img" and not self.image:
            self.image = safe_url(dict(attrs).get("src"), True)
    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.hidden:
            self.hidden -= 1
    def handle_data(self, value):
        if not self.hidden:
            self.parts.append(value)
    def text(self):
        return " ".join(" ".join(self.parts).split())


def plain_preview(value):
    p = Preview()
    p.feed(value or "")
    return p.text(), p.image


def news_rows(raw):
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("Unsafe XML declaration")
    root = ET.fromstring(raw)
    if root.tag != "rss":
        raise ValueError("Expected public RSS feed")
    out, seen = [], set()
    for item in root.findall("./channel/item"):
        categories = [x.text or "" for x in item.findall("category")]
        if any("rush duel" in x.casefold() for x in categories):
            continue
        url = safe_url(item.findtext("link"))
        title, _ = plain_preview(item.findtext("title"))
        if not url or url in seen or not title:
            continue
        published = parsedate_to_datetime(item.findtext("pubDate") or "")
        if published.tzinfo is None:
            raise ValueError("Unzoned feed item")
        d = published.astimezone(timezone.utc).date().isoformat()
        desc, image = plain_preview(item.findtext("description"))
        body = item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded")
        if not image and body:
            _, image = plain_preview(body)
        summary = desc[:157].rsplit(" ", 1)[0] + "…" if len(desc) > 160 else desc
        out.append([title[:220], url, summary, image, d])
        seen.add(url)
        if len(out) == 6:
            break
    if len(out) < 2:
        raise ValueError("Insufficient valid news; prior feed retained")
    return out


def fetch_cached(cache, key, endpoint, cap, validate):
    path = cache / key
    if path.exists():
        return validate(path.read_bytes())
    raw, _ = request(endpoint, cap)
    result = validate(raw)
    # Never leave a newly rejected response in the cache. Its missing file
    # can be recovered at the next eligible daily check, not this one.
    write_bytes(path, raw)
    return result


def refresh(data, cache, now):
    if cache.resolve().is_relative_to(ROOT.parent.resolve()):
        raise ValueError("Raw cache must stay outside repository")
    cache.mkdir(parents=True, exist_ok=True)
    state_path = cache / "state.json"
    state = read_json(state_path, {})
    if state.get("last_attempt"):
        last = datetime.fromisoformat(state["last_attempt"])
        if now - last < timedelta(hours=24):
            print("Already checked within 24h; no repeat requests")
            return
    prior_verified = state.get("catalog_verified_at")
    prior_verified = (isinstance(prior_verified, str) and bool(prior_verified)
                      and prior_verified == state.get("last_attempt")
                      and state.get("catalog_observed_version") == state.get("catalog_version"))
    state["last_attempt"] = now.isoformat()
    # Persist this before any request. A failed or interrupted check must not
    # let the Lists operator label older raw files as verified today.
    state["catalog_verified_at"] = None
    state.pop("catalog_observed_version", None)
    state.pop("catalog_observed_update", None)
    write_json(state_path, state)
    old = read_json(data / "catalog_delta.json", EMPTY)
    cards = read_json(data / "cards.json")
    texts = read_json(data / "text.json")
    home = read_json(data / "home.json")
    if old.get("version") != 1 or not all(k in old for k in ("cards", "texts", "sources")):
        raise ValueError("Unsupported overlay")
    if not (data / "catalog_delta.json").exists():
        write_json(data / "catalog_delta.json", EMPTY)  # initial generated no-data overlay
    try:
        version, source_date = validated_version(request(API + "checkDBVer.php", MAX_RSS)[0])
        state["catalog_observed_version"] = version
        state["catalog_observed_update"] = source_date
        write_json(state_path, state)
        cached_version = state.get("catalog_version")
        published_version = old["sources"].get("catalog_version")
        last_version = cached_version or published_version
        # A generated-but-unpublished overlay must be rebuilt from cached source data.
        actual_sha = hashlib.sha256((data / "catalog_delta.json").read_bytes()).hexdigest()
        state_sha = state.get("catalog_overlay_sha256")
        needs_overlay = version != last_version or (state_sha and state_sha != actual_sha)
        if published_version == version and cached_version != version:
            # Published content already reflects this source version; stale or
            # missing local state is only a cache recovery, not a new overlay.
            needs_overlay = False
        # A cloud restart may lose the raw provider files while the published
        # version stays the same. The Lists operator needs those exact files
        # for Konami-ID mapping and Genesys points. Restore missing files only
        # on this eligible daily check; fetch_cached reuses any file still here.
        needs_cache = not prior_verified or cached_version != version or any(
            not (cache / f"{kind}-{version}.json").is_file() for kind in ("cards", "genesys"))
        if needs_overlay or needs_cache:
            def validate_catalog(raw):
                records = card_records(raw)
                # Apply the same canonical-ID and coverage checks before a
                # newly downloaded response becomes a reusable source file.
                catalog_overlay(cards, texts, old, records, None, version, source_date, now.date().isoformat())
                return records

            full = fetch_cached(cache, "cards-" + version + ".json",
                                API + "cardinfo.php?misc=yes", MAX_CARDS, validate_catalog)
            genesys = None
            try:
                inherited = sum(r[11] is not None for r in effective(cards, texts, old)[0].values())

                def validate_genesys(raw):
                    records = card_records(raw)
                    genres_points(records, inherited)
                    return records

                genesys = fetch_cached(cache, "genesys-" + version + ".json",
                                       API + "cardinfo.php?format=genesys&misc=yes", MAX_CARDS, validate_genesys)
            except (OSError, ValueError, TypeError, KeyError) as err:
                print("Genesys check unavailable, old points retained:", err)
                genesys = None
            candidate, changed_catalog, changed_format = catalog_overlay(cards, texts, old, full, genesys, version, source_date, now.date().isoformat())
            if needs_overlay and candidate != old:
                write_json(data / "catalog_delta.json", candidate)
            # Verify coverage even for cache-only recovery, but never republish
            # an unchanged source version just because local files disappeared.
            # Generated overlays remain recoverable if publication fails.
            state["catalog_version"] = version
            state["catalog_provider_update"] = source_date
            state["catalog_overlay_sha256"] = hashlib.sha256((data / "catalog_delta.json").read_bytes()).hexdigest()
            if genesys is not None:
                state["catalog_verified_at"] = now.isoformat()
            if needs_overlay:
                print("Catalog", version, "changed", changed_catalog, "format changed", changed_format,
                      "overlay rows", len(candidate["cards"]), "text changes", len(candidate["texts"]))
            else:
                print("Catalog source unchanged; published overlay retained;",
                      "raw cache available" if genesys is not None else "Genesys cache unavailable")
        else:
            state["catalog_provider_update"] = source_date
            state["catalog_verified_at"] = now.isoformat()
            print("Catalog source version unchanged; no full catalog downloads")
    except (OSError, ValueError, TypeError, KeyError) as err:
        print("Catalog unavailable, previous catalog retained:", err)
    try:
        headers = {}
        if state.get("news_etag"):
            headers["If-None-Match"] = state["news_etag"]
        if state.get("news_modified"):
            headers["If-Modified-Since"] = state["news_modified"]
        raw, response_headers = request(RSS, MAX_RSS, headers)
        news = news_rows(raw)
        write_bytes(cache / "news-latest.xml", raw)
        if home["news"] != news:
            candidate = {**home, "news": news}
            write_json(data / "home.json", candidate)
            print("RSS previews changed", len(news))
        else:
            print("RSS previews unchanged")
        state["news_etag"] = response_headers.get("ETag")
        state["news_modified"] = response_headers.get("Last-Modified")
    except HTTPError as err:
        if err.code == 304:
            cached = cache / "news-latest.xml"
            if cached.exists():
                news = news_rows(cached.read_bytes())
                if home["news"] != news:
                    write_json(data / "home.json", {**home, "news": news})
                    print("Recovered unchanged RSS content from cache")
                else:
                    print("RSS unchanged (304)")
            else:
                print("RSS unchanged (304)")
        else:
            print("RSS unavailable; previous news retained:", err)
    except (OSError, ValueError, TypeError, KeyError, ET.ParseError) as err:
        print("RSS unavailable; previous news retained:", err)
    write_json(state_path, state)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache-dir", required=True, type=Path)
    p.add_argument("--data", type=Path, default=ROOT / "data")
    p.add_argument("--rebuild-cached", help="Rebuild from already captured API version, never connect")
    args = p.parse_args()
    if args.rebuild_cached:
        v = args.rebuild_cached
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", v):
            raise ValueError("Invalid cached version")
        data, cache = args.data, args.cache_dir
        old = read_json(data / "catalog_delta.json", EMPTY)
        c, t, h = read_json(data / "cards.json"), read_json(data / "text.json"), read_json(data / "home.json")
        full = card_records((cache / ("cards-" + v + ".json")).read_bytes())
        genesys_path = cache / ("genesys-" + v + ".json")
        g = card_records(genesys_path.read_bytes()) if genesys_path.exists() else None
        state = read_json(cache / "state.json", {})
        source_date = state.get("catalog_provider_update", "unknown")
        candidate, _, _ = catalog_overlay(c, t, old, full, g, v, source_date, datetime.now(timezone.utc).date().isoformat())
        if candidate != old or not (data / "catalog_delta.json").exists():
            write_json(data / "catalog_delta.json", candidate)
        if (cache / "news-latest.xml").exists():
            n = news_rows((cache / "news-latest.xml").read_bytes())
            if n != h["news"]:
                write_json(data / "home.json", {**h, "news": n})
    else:
        refresh(args.data, args.cache_dir, datetime.now(timezone.utc))


if __name__ == "__main__":
    main()
