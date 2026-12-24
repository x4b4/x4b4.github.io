"""Offline Deck Lab browser price regression.
Run with Python Playwright and Chromium (default) or DECKLAB_BROWSER=webkit.
DECKLAB_CHROMIUM optionally selects the Chromium executable.
Real local JSON is used; external artwork and fonts are stubbed.
"""
import functools
from math import comb
from collections import Counter
import base64
import struct
from datetime import datetime, timedelta
import unicodedata
import json
import os
import re
from pathlib import Path
from urllib.parse import quote
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
CARD_DATA = json.loads((ROOT / "decklab/data/cards.json").read_text())
DELTA_PATH = ROOT / "decklab/data/catalog_delta.json"
DELTA = json.loads(DELTA_PATH.read_text()) if DELTA_PATH.exists() else {"version": 1, "cards": [], "texts": {}, "sources": {}}
EFFECTIVE = {row[0]: row for row in CARD_DATA["cards"]}
EFFECTIVE.update({row[0]: row for row in DELTA["cards"]})
CATALOG = list(EFFECTIVE.values())
CARD_TEXT = {**json.loads((ROOT / "decklab/data/text.json").read_text()), **DELTA["texts"]}
DECK_DATA = json.loads((ROOT / "decklab/data/decks.json").read_text())
REPORT = json.loads((ROOT / "decklab/data/home.json").read_text())["market"]
SNAPSHOT = json.loads((ROOT / "decklab/data/market_prices.json").read_text())
CARD_BY_ID = {row[0]: row for row in CATALOG}
FORMAT_LISTS = json.loads((ROOT / "decklab/data/format_lists.json").read_text())["formats"]
FORMAT_VALUES = {fmt: dict(info["rows"]) for fmt, info in FORMAT_LISTS.items()}
FAKE_ART = '<svg xmlns="http://www.w3.org/2000/svg" width="168" height="246"><rect width="168" height="246" fill="#293a50"/></svg>'


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def offline_assets(route):
    if route.request.url.startswith("http://127.0.0.1:"):
        route.continue_()
    elif route.request.resource_type == "image":
        route.fulfill(status=200, content_type="image/svg+xml", body=FAKE_ART)
    else:
        route.fulfill(status=200, content_type="text/css", body="")


def usd(value):
    return "$" + f"{value:,.2f}"


def exact_rows(full, set_name):
    def norm(x):
        return " ".join(unicodedata.normalize("NFC", x).split()).casefold()
    return [r for r in SNAPSHOT["rows"] if norm(r["product_name"]) == norm(full) and norm(r["set_name"]) == norm(set_name)]


def maybe_usd(value):
    return usd(value) if value is not None else "Unavailable"


def read_price(locator):
    return locator.inner_text().strip().splitlines()[-1]


def fits(page, route):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), route


def check_market(page, url, mobile=False):
    page.goto(url + "#market")
    page.locator(".sales .sale").first.wait_for()
    assert REPORT["period"] in page.locator("#view").inner_text()
    assert "Daily snapshot (not live)" in page.locator(".market-snapshot").inner_text()
    assert "Ranked by copies sold" in page.locator(".historical-caption").inner_text()
    assert page.locator(".band-label").inner_text() == "Report avg."
    about = page.locator(".data-details")
    assert about.get_attribute("open") is None
    assert "TCGplayer via TCGCSV" in about.text_content()
    assert not about.locator("p").is_visible()
    bands = page.locator("[data-band]")
    candidates = []
    for i, band in enumerate(REPORT["bands"]):
        if mobile:
            bands.nth(i).click()
        else:
            bands.nth(i).focus()
            page.keyboard.press("Enter")
        assert bands.nth(i).get_attribute("aria-pressed") == "true"
        assert page.locator(".sale").count() == len(band["cards"])
        for j, (_, full, set_name, amount) in enumerate(band["cards"]):
            row = page.locator(".sale").nth(j)
            assert set_name in row.inner_text()
            assert row.locator(".historical-price").inner_text() == "Report avg. " + usd(amount)
            quotes = exact_rows(full, set_name)
            current = row.locator(".sale-price .market-value").all()
            if quotes:
                assert [read_price(x) for x in current] == [maybe_usd(r["market_price"]) for r in quotes]
                # Every market row remains an internal card detail link, never an external product link.
                assert page.locator(".sales li").nth(j).locator('a[href^="https://www.tcgplayer.com/"]').count() == 0
                mapped = {r["card_id"] for r in quotes if r.get("card_id") is not None}
                if len(mapped) == 1:
                    assert row.get_attribute("href") == f"#card/{next(iter(mapped))}"
                assert all("Market price" in x.inner_text() for x in current)
            else:
                assert "Unavailable" in row.locator(".sale-price").inner_text()
            cid = row.get_attribute("data-card")
            if cid and CARD_BY_ID[int(cid)][8] and CARD_BY_ID[int(cid)][8] != amount:
                candidates.append((i, j, int(cid), amount, set_name, full))
        assert page.locator(".sales a[href^='https://www.tcgplayer.com/']").count() == 0
        assert page.locator(".sale-live, .sale-market-links").count() == 0
        fits(page, "Market")
    assert candidates, "A different report versus catalog price is needed"
    first = next((r for r in candidates if sum(x[2] == r[2] for x in candidates) > 1), candidates[0])
    same_card = [r for r in candidates if r[2] == first[2]]
    for i, j, cid, price, set_name, full in same_card:
        bands.nth(i).click()
        row = page.locator(".sale").nth(j)
        if not mobile:
            row.hover()
            page.locator("#peek.on").wait_for()
            quotes = exact_rows(full, set_name)
            assert [read_price(x) for x in page.locator("#peek .market-value").all()] == [maybe_usd(r["market_price"]) for r in quotes]
            info = page.locator("#peek .peek-sale-context").inner_text()
            assert set_name in info and REPORT["period"] in info and "Historical avg. sale: " + usd(price) in info
            assert "Market price" in page.locator("#peek").inner_text()
            assert page.locator("#peek a").count() == 0
        else:
            assert page.locator("#peek").is_hidden()
    i, j, cid, price, set_name, full = first
    bands.nth(i).click()
    page.locator(".sale").nth(j).click()
    page.locator(".card-page").wait_for()
    page.locator("#market-card-sales").wait_for(state="visible")
    generic = CARD_BY_ID[cid][8]
    detail = page.locator(".detail-price").inner_text()
    assert "Catalog estimate (USD)" in detail and usd(generic) in detail
    history = page.locator("#market-card-sales details")
    assert history.get_attribute("open") is None
    assert not history.locator("p").is_visible()
    history.locator("summary").focus()
    page.keyboard.press("Enter")
    assert history.get_attribute("open") is not None
    assert REPORT["period"] in history.inner_text()
    for _, _, _, amount, set_name, _ in same_card:
        assert page.locator("#market-card-sales li").filter(has_text=set_name).filter(has_text=usd(amount)).count() > 0
    page.locator("#market-card-current").wait_for(state="visible")
    for quote in [r for r in SNAPSHOT["rows"] if r["card_id"] == cid]:
        product = page.locator(f'#market-card-current li[data-product-id="{quote["product_id"]}"]')
        assert quote["set_name"] in product.inner_text() and quote["rarity"] in product.inner_text()
        assert product.filter(has_text=maybe_usd(quote["market_price"])).count() > 0
        assert product.locator(f'a[href="{quote["url"]}"]').count() > 0
    # Verify a concrete user-reported card has independent rarities; amounts may update daily.
    rabbit = next((c for c in CATALOG if c[1] == "Funny Dark Rabbit"), None)
    if rabbit:
        rabbit_quotes = [r for r in SNAPSHOT["rows"] if r["card_id"] == rabbit[0] and r["number"] == "MAMS-EN039"]
        if rabbit_quotes:
            page.goto(url + f"#card/{rabbit[0]}")
            page.locator("#market-card-current").wait_for(state="visible")
            for r in rabbit_quotes:
                row = page.locator(f'#market-card-current li[data-product-id="{r["product_id"]}"]')
                assert r["rarity"] in row.inner_text()
                assert maybe_usd(r["market_price"]) in row.inner_text()
                assert row.locator("a").get_attribute("href") == r["url"]
    ash = next((c for c in CATALOG if c[1] == "Ash Blossom & Joyous Spring"), None)
    if ash:
        page.goto(url + f"#card/{ash[0]}")
        page.locator("#market-card-current").wait_for(state="visible")
        current = page.locator("#market-card-current")
        assert current.locator("h2").inner_text() == "Market prices"
        assert len(current.locator(".market-snapshot").inner_text()) <= 90
        assert not current.locator(".data-details p").is_visible()
        for quote in [r for r in SNAPSHOT["rows"] if r["card_id"] == ash[0]]:
            row = current.locator(f'li[data-product-id="{quote["product_id"]}"]')
            assert row.locator("b").inner_text() == quote["set_name"]
            assert quote["product_name"] not in row.inner_text()
            assert maybe_usd(quote["market_price"]) in row.inner_text()
        current.locator("summary").click()
        assert "ranked sets only" in current.locator(".data-details p").inner_text()
        current.locator("summary").click()
        assert not current.locator(".data-details p").is_visible()
        exact_text = CARD_TEXT[str(ash[0])]
        page.wait_for_function("text => document.querySelector('#t').textContent === text", arg=exact_text)
        fits(page, "Ash Blossom card")
    print(f"Verified {len(same_card)} separate market values versus catalog for card {cid} ({'phone' if mobile else 'desktop'})")


def open_screen(page, url, hash_, ready):
    page.goto(url + hash_)
    page.locator(ready).first.wait_for()
    fits(page, hash_)


def badge_expected(card, fmt, all_statuses=False):
    if fmt == "Genesys":
        if any(word in card[2] for word in ("Link", "Pendulum", "Token")):
            return "Not allowed in Genesys", "⊘"
        points = FORMAT_VALUES["Genesys"].get(card[0], card[11])
        if points is not None and (points > 0 or all_statuses):
            return f"{points} Genesys points per copy", str(points)
        return None
    n = FORMAT_VALUES[fmt].get(card[0], card[9 if fmt == "TCG" else 10])
    if n is None or (n == 3 and not all_statuses):
        return None
    return f"{('Banned', 'Limited', 'Semi-Limited', 'Unlimited')[n]} in {fmt}", str(n or "⊘")


def check_card_badges(page, url):
    page.goto(url + "#cards")
    page.locator(".ygo-rank").first.wait_for()
    for fmt in ("TCG", "OCG", "Genesys"):
        page.locator(f'[data-fmt="{fmt}"]').click()
        page.locator(".ygo-rank").first.wait_for()
        rows = page.locator(".ygo-item").evaluate_all("""items => items.map(item => {
            const art = item.querySelector('.ygo-art').getBoundingClientRect();
            const read = badge => {
                if(!badge) return null;
                const r = badge.getBoundingClientRect(), style = getComputedStyle(badge);
                const icon = badge.querySelector('.ban-symbol');
                const s = icon?.getBoundingClientRect();
                const centered = s ? Math.abs((s.left+s.right-r.left-r.right)/2) < .6 &&
                    Math.abs((s.top+s.bottom-r.top-r.bottom)/2) < .6 : false;
                return {role:badge.getAttribute('role'), label:badge.getAttribute('aria-label'),
                        value:icon ? '⊘' : badge.textContent,
                        icon:!!icon, centered, iconSemantics:icon?.getAttribute('aria-hidden') === 'true' &&
                            !!icon.querySelector('circle[cx="8"][cy="8"]') && !!icon.querySelector('path'),
                        inside:r.left >= art.left && r.right <= art.right &&
                        r.top >= art.top && r.bottom <= art.bottom, height:r.height, border:style.borderTopWidth};
            };
            return {id:Number(item.dataset.card), rank:read(item.querySelector('.ygo-rank')),
                    badge:read(item.querySelector('.ban-badge'))};
        })""")
        assert rows
        for i, row in enumerate(rows, 1):
            rank, badge = row["rank"], row["badge"]
            assert rank["label"] == f"Popularity rank {i}" and rank["value"] == f"#{i}"
            assert rank["role"] == "img" and rank["inside"] and rank["border"] == "1px" and rank["height"] <= 22
            expected = badge_expected(CARD_BY_ID[row["id"]], fmt)
            if expected is None:
                assert badge is None
            else:
                assert (badge["label"], badge["value"]) == expected
                assert badge["role"] == "img" and badge["inside"] and badge["border"] == "1px" and badge["height"] <= 22
                if expected[1] == "⊘":
                    assert badge["icon"] and badge["centered"] and badge["iconSemantics"]
                else:
                    assert not badge["icon"]
        fits(page, f"{fmt} popularity badges")
    called = next(c for c in CATALOG if c[1] == "Called by the Grave")
    page.goto(url + f"#card/{called[0]}")
    page.locator(".card-statuses").wait_for()
    for fmt, status in zip(("TCG", "OCG", "Genesys"), page.locator(".card-status").all()):
        expected = badge_expected(called, fmt, True)
        if expected:
            badge = status.locator(".ban-badge")
            assert badge.get_attribute("aria-label") == expected[0]
            assert badge.get_attribute("role") == "img"
            if expected[1] == "⊘":
                icon = badge.locator(".ban-symbol")
                assert icon.get_attribute("aria-hidden") == "true"
                assert icon.locator('circle[cx="8"][cy="8"]').count() == 1 and icon.locator("path").count() == 1
                outer, inner = badge.bounding_box(), icon.bounding_box()
                assert abs(outer["x"] + outer["width"]/2 - inner["x"] - inner["width"]/2) < .6
                assert abs(outer["y"] + outer["height"]/2 - inner["y"] - inner["height"]/2) < .6
            else:
                assert badge.inner_text() == expected[1]
        else:
            assert "Not available" in status.inner_text()
    fits(page, "Card restriction details")


def check_market_search(page, url, mobile=False):
    page.goto(url + "#market")
    page.locator(".sales .sale").first.wait_for()
    bands = page.locator("[data-band]")
    bands.last.click()
    search = page.get_by_role("searchbox", name="Search rankings")
    # Use the owner's example if present, including its distinct rarities across bands.
    first = next((full for band in REPORT["bands"] for _, full, _, _ in band["cards"] if full == "Funny Dark Rabbit"), REPORT["bands"][0]["cards"][0][1])
    def norm(value):
        value = "".join(c for c in unicodedata.normalize("NFKD", value.lower()) if not unicodedata.combining(c))
        return re.sub(r"[^a-z0-9]+", " ", value).strip()
    def verify(query):
        words = norm(query).split()
        expected = []
        for band in REPORT["bands"]:
            rows = []
            for rank, full, set_name, amount in band["cards"]:
                quoted = exact_rows(full, set_name)
                text = norm(" ".join([full, set_name] + [str(r.get(k) or "") for r in quoted for k in ("number", "rarity", "edition")]))
                if all(word in text for word in words):
                    rows.append((rank, full, set_name, amount))
            if rows:
                expected.append((band["label"], rows))
        search.fill(query)
        assert page.locator(".bands").is_hidden()
        assert page.locator(".market-band-heading").all_inner_texts() == ["Report avg. " + label for label, _ in expected]
        assert page.locator(".sales").count() == len(expected)
        for group, (_, rows) in zip(page.locator(".sales").all(), expected):
            assert group.locator(".sale").count() == len(rows)
            for row, (rank, full, set_name, amount) in zip(group.locator(".sale").all(), rows):
                assert row.locator(".sale-rank").inner_text() == str(rank)
                assert row.get_attribute("data-sale-product") == full or row.locator(".sale-copy b").inner_text() in full
                assert set_name in row.inner_text()
                assert row.locator(".historical-price").inner_text() == "Report avg. " + usd(amount)
                quoted = exact_rows(full, set_name)
                if quoted:
                    assert [read_price(r) for r in row.locator(".market-value").all()] == [maybe_usd(r["market_price"]) for r in quoted]
        if not expected:
            assert page.get_by_text("No matching ranked products.").is_visible()
        fits(page, "Market search")
    if not mobile:
        page.keyboard.press("/")
        assert search.evaluate("e => e === document.activeElement")
    verify(first)
    assert page.locator(".sale").count() > 0
    card = page.locator(".sales a.sale").first
    card.click()
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    search.wait_for()
    assert search.input_value() == first
    assert page.locator(".sales a.sale").count() > 0
    quote = next((r for r in SNAPSHOT["rows"] if r.get("number") and any(r in exact_rows(full, set_name) for band in REPORT["bands"] for _, full, set_name, _ in band["cards"])), None)
    if quote:
        verify(quote["number"])
        assert page.locator(".sale").count() > 0
    verify("zzzzzz nonexistent card 123456789")
    search.fill("")
    assert not page.locator(".bands").is_hidden()
    assert bands.last.get_attribute("aria-pressed") == "true"
    assert page.locator(".sale").count() == len(REPORT["bands"][-1]["cards"])
    print(f"Verified cross-band Market search, prices, Back and clear ({'phone' if mobile else 'desktop'})")


def check_catalog_overlay(page, url):
    # Use a fixture response, never edit the actual published snapshot.
    probe = list(next(row for row in CATALOG if row[1] == "Ash Blossom & Joyous Spring"))
    probe[1] = "Catalog Overlay Fixture"
    fake = {"version": 1, "cards": [r for r in DELTA["cards"] if r[0] != probe[0]] + [probe],
            "texts": {**DELTA["texts"], str(probe[0]): "Verified fixture text from overlay"},
            "sources": {"catalog_date": "2026-12-23", "catalog_version": "148.50",
                        "format_date": "2026-12-23", "prior_fields_retained": 1}}
    pattern = "**/data/catalog_delta.json*"
    page.wait_for_load_state("networkidle")
    page.route(pattern, lambda route: route.fulfill(json=fake))
    page.goto(url + f"?fixture=1#card/{probe[0]}")
    page.locator(".card-page h1").wait_for()
    assert page.locator(".card-page h1").inner_text() == "Catalog Overlay Fixture"
    page.wait_for_function("document.querySelector('#t').textContent === 'Verified fixture text from overlay'")
    foot = page.locator("#snap").text_content()
    assert "Cards " in foot and "Format fields " in foot and "(partial)" in foot
    assert "Tournaments through" in foot and "unverified prior fields retained" in page.locator("#snap").get_attribute("title")
    assert len(CATALOG) >= len(CARD_DATA["cards"])
    page.wait_for_load_state("networkidle")
    page.unroute(pattern)
    page.goto(url + "#home")
    page.wait_for_load_state("networkidle")


def expected_list_type(type_name):
    if type_name == "Spell Card":
        return 0
    if type_name == "Trap Card":
        return 1
    if "Monster" not in type_name:
        return 7
    for word, rank in (("Fusion", 3), ("Synchro", 4), ("XYZ", 5), ("Link", 6)):
        if word in type_name:
            return rank
    return 2


def check_banlists(page, url, mobile=False):
    page.goto(url + "#home")
    link = page.locator('nav a[href="#banlist"]')
    link.wait_for()
    if mobile:
        link.tap()
    else:
        link.focus()
        page.keyboard.press("Enter")
    page.locator(".banlist-group").first.wait_for()
    assert link.get_attribute("aria-current") == "page"
    ranks = {str(cid): expected_list_type(card[2]) for cid, card in CARD_BY_ID.items()}
    def dense_layout(width, columns, max_art):
        page.set_viewport_size({"width": width, "height": 844 if mobile else 900})
        grid = page.locator(".banlist-group .ygo-grid").first
        grid.wait_for()
        assert grid.evaluate("g => getComputedStyle(g).gridTemplateColumns.split(' ').length") == columns
        art = grid.locator(".ygo-art").first.bounding_box()
        tile = grid.locator(".ygo-item").first.bounding_box()
        assert 44 <= art["width"] <= max_art and tile["width"] >= 44 and tile["height"] >= 44
        assert abs(art["width"] / art["height"] - 421/614) < .03
        fits(page, f"{width}px compact lists")
    if mobile:
        dense_layout(390, 5, 72)
        dense_layout(430, 5, 80)
        dense_layout(390, 5, 72)
    else:
        dense_layout(1440, 14, 102)
        dense_layout(768, 10, 75)
        dense_layout(1440, 14, 102)
    for fmt in ("TCG", "OCG", "Genesys"):
        page.locator(f'[data-fmt="{fmt}"]').click()
        expected = FORMAT_VALUES[fmt]
        groups = page.locator(".banlist-group").evaluate_all("""(groups,ranks) => groups.map(group => {
            const items = [...group.querySelectorAll('.ygo-item')];
            const names = items.map(a => a.querySelector('.ygo-name').textContent);
            return {
                value: Number(group.dataset.limit),
                kinds: [...group.querySelectorAll('.banlist-type')].map(s => Number(s.dataset.kind)),
                sorted: [...group.querySelectorAll('.banlist-type')].every(s => {
                    const typeItems = [...s.querySelectorAll('.ygo-item')];
                    return typeItems.every((a,i) => ranks[a.dataset.card] === Number(s.dataset.kind) &&
                        a.title === a.querySelector('.ygo-name').textContent &&
                        (i === 0 || typeItems[i-1].title.localeCompare(a.title,'en',{sensitivity:'base'}) <= 0));
                }),
                rows: items.map(a => {
                    const badge = a.querySelector('.ban-badge');
                    const img = a.querySelector('img');
                    return {id:Number(a.dataset.card), href:a.getAttribute('href'), src:img.getAttribute('src'),
                            lazy:img.loading, label:badge?.getAttribute('aria-label'),
                            mark:badge?.querySelector('.ban-symbol') ? '⊘' : badge?.textContent};
                })
            };
        })""", ranks)
        order = sorted(set(expected.values()), reverse=True) if fmt == "Genesys" else [v for v in (1, 2, 0) if v in expected.values()]
        assert [g["value"] for g in groups] == order
        assert page.locator(".list-about").count() == 1 and not page.locator(".list-about").evaluate("d => d.open")
        if fmt == "Genesys":
            select = page.locator(".list-point-picker")
            select.select_option(f"list-group-{order[-1]}")
            assert page.locator(f"#list-group-{order[-1]}").evaluate("h => h === document.activeElement")
        else:
            assert page.locator(".list-limit-jumps button").all_inner_texts() == ["Limited", "Semi-Limited", "Forbidden"]
            btn = page.locator('[data-list-jump="list-group-0"]')
            if mobile:
                btn.tap()
            else:
                btn.focus()
                page.keyboard.press("Enter")
            heading = page.locator("#list-group-0")
            assert heading.evaluate("h => h === document.activeElement")
            assert heading.bounding_box()["y"] >= page.locator(".topbar").bounding_box()["y"] + page.locator(".topbar").bounding_box()["height"] - 1
            btn = page.locator(".banlist-group[data-limit='0'] .list-type-jumps button").last
            target = btn.get_attribute("data-list-jump")
            btn.click()
            assert page.locator("#" + target).evaluate("h => h === document.activeElement")
        assert page.evaluate("location.hash") == "#banlist"
        name = page.locator(".banlist-type .ygo-name").first
        assert name.evaluate("n => getComputedStyle(n).webkitLineClamp") == "2"
        actual = {}
        for group in groups:
            assert group["sorted"]
            kinds = {ranks[str(cid)] for cid, value in expected.items() if value == group["value"]}
            assert group["kinds"] == [k for k in (2, 3, 4, 5, 6, 0, 1, 7) if k in kinds]
            for row in group["rows"]:
                cid = row["id"]
                assert cid not in actual and cid in CARD_BY_ID
                actual[cid] = group["value"]
                assert row["href"] == f"#card/{cid}"
                assert row["src"].endswith(f"/cards_small/{cid}.jpg")
                assert row["lazy"] == "lazy"
                assert (row["label"], row["mark"]) == badge_expected(CARD_BY_ID[cid], fmt)
        assert actual == expected
        assert len(actual) == len(FORMAT_LISTS[fmt]["rows"])
        fits(page, f"{fmt} ban/point list")
    # Click a card deep inside a list and return via the card's own Back control.
    page.locator('[data-fmt="TCG"]').click()
    page.locator('[data-list-jump="list-group-0"]').click()
    card_link = page.locator('.banlist-group[data-limit="0"] .ygo-item').nth(25)
    card_link.scroll_into_view_if_needed()
    page.wait_for_timeout(150)
    previous_scroll = page.evaluate("scrollY")
    cid = card_link.get_attribute("data-card")
    card_link.click()
    page.wait_for_url(f"**#card/{cid}")
    back = page.locator(".card-page").locator("xpath=preceding-sibling::a[contains(@class,'back')]")
    assert back.get_attribute("href") == "#banlist" and "Lists" in back.inner_text()
    back.click()
    page.wait_for_url("**#banlist")
    page.locator(".banlist-group").first.wait_for()
    page.wait_for_timeout(150)
    assert abs(page.evaluate("scrollY") - previous_scroll) < 5, (page.evaluate("scrollY"), previous_scroll)
    assert page.locator('[data-fmt="TCG"]').get_attribute("aria-pressed") == "true"
    # Exercise a listed card with an older/missing catalog field where available.
    for fmt, index in (("Genesys", 11), ("TCG", 9)):
        page.goto(url + "#banlist")
        page.locator("#q").fill("")
        page.locator(f'[data-fmt="{fmt}"]').click()
        values = FORMAT_VALUES[fmt]
        cid = next((i for i, n in values.items() if CARD_BY_ID[i][index] != n), next(iter(values)))
        page.locator("#q").fill(CARD_BY_ID[cid][1])
        page.locator(f'.ygo-item[data-card="{cid}"]').click()
        page.locator(".card-statuses").wait_for()
        found = page.locator(".card-status").nth(2 if fmt == "Genesys" else 0).locator(".ban-badge")
        assert found.get_attribute("aria-label") == badge_expected(CARD_BY_ID[cid], fmt)[0]
    if mobile:
        page.set_viewport_size({"width":320, "height":844})
        page.goto(url + "#banlist")
        page.locator("#q").fill("")
        page.locator(".banlist-group").first.wait_for()
        dense_layout(320, 4, 66)
        fits(page, "320px banlist and navigation")
        assert page.locator("nav a").count() == 6
        page.set_viewport_size({"width":390, "height":844})
    # The same explicit status must be used in search, sample copy caps, and deck totals.
    changed = {i for i, n in FORMAT_VALUES["TCG"].items() if CARD_BY_ID[i][9] != n and n < 3}
    if changed:
        cid = next(iter(changed))
        page.goto(url + "#cards")
        page.locator('[data-fmt="TCG"]').click()
        page.locator("#q").fill(CARD_BY_ID[cid][1])
        page.locator(f'.ygo-item[data-card="{cid}"]').wait_for()
        assert page.locator(f'.ygo-item[data-card="{cid}"] .ban-badge').get_attribute("aria-label") == badge_expected(CARD_BY_ID[cid], "TCG")[0]
        page.locator("#q").fill("")
    aliases = CARD_DATA["aliases"]
    def pairs(deck):
        return [(aliases.get(str(i), i), n) for part in deck[8:] for i,n in zip(part[::2], part[1::2])]
    candidate = next((d for d in DECK_DATA["decks"] if DECK_DATA["events"][d[1]][2] == "TCG"
                      and 40 <= sum(d[8][1::2]) <= 60 and any(i in changed for i,_ in pairs(d))), None)
    if candidate:
        page.goto(url + "#type/TCG/" + quote(candidate[3], safe=""))
        page.locator(".sample-deck").wait_for()
        quantities = {}
        # Only the Main and Extra sections make the sample deck. Historical
        # alternatives and Side Deck picks are separate candidate cards, not
        # additions to its copy counts (the same card can appear in both).
        for section in page.locator(".sample-deck .sample-section").all():
            label = section.locator(".sample-label").inner_text()
            actual = label.startswith(("Main Deck", "Extra Deck"))
            if not actual:
                assert label in ("Also played", "Side Deck picks")
            for row in section.locator(".ygo-item").all():
                cid = int(row.get_attribute("data-card"))
                qty = int(row.locator(".ygo-qty").inner_text().rstrip("x"))
                if actual:
                    quantities[cid] = quantities.get(cid, 0) + qty
                else:
                    raw = CARD_BY_ID.get(cid, [None]*12)[9]
                    assert qty > 0 and FORMAT_VALUES["TCG"].get(cid, raw if raw is not None else 3) > 0
        assert quantities, "the sample deck has cards"
        for cid, qty in quantities.items():
            raw = CARD_BY_ID.get(cid, [None]*12)[9]
            assert qty <= FORMAT_VALUES["TCG"].get(cid, raw if raw is not None else 3)
    gen = FORMAT_VALUES["Genesys"]
    candidate = next((d for d in DECK_DATA["decks"] if DECK_DATA["events"][d[1]][2] == "Genesys"
                      and any(i in gen and CARD_BY_ID[i][11] != gen[i] for i,_ in pairs(d))), None)
    if candidate:
        vals = [(gen.get(i, CARD_BY_ID.get(i, [None]*12)[11]), n) for i,n in pairs(candidate)]
        points = sum(p*n for p,n in vals if p is not None)
        partial = any(p is None for p,_ in vals)
        page.goto(url + f"#deck/{candidate[0]}")
        pill = page.locator(".deck-meta span").filter(has_text="Genesys points")
        pill.wait_for()
        assert pill.inner_text() == f"Genesys points: {points}" + (" (partial)" if partial else "")
    print(f"Verified all ban/point list IDs, categories, artwork links and detail badges ({'phone' if mobile else 'desktop'})")


def smoke_screens(page, url, mobile=False):
    for route, ready in (("#home", "#find"), ("#cards", ".ygo-item"), ("#types", ".tile.type"),
                         ("#events", ".tile"), ("#market", ".sales .sale")):
        open_screen(page, url, route, ready)
        if route == "#home" and mobile:
            page.locator(".news-tile").first.wait_for()
            for tile in (".tiles .tile", ".news-grid .news-tile"):
                boxes = page.locator(tile).evaluate_all("els => els.map(e => ({w:e.offsetWidth,h:e.offsetHeight}))")
                assert boxes and all(b["w"] > 300 and b["w"] > 2 * b["h"] for b in boxes), (tile, boxes)
            assert page.locator("#find").bounding_box()["height"] >= 44
            fits(page, "phone Home rows")
            page.locator("#find").fill("Ash Blossom")
            page.locator(".ygo-item").first.click()
            page.locator(".card-page").wait_for()
            page.locator(".back").click()
            page.wait_for_url("**#home")
            assert page.locator("#find").input_value() == "Ash Blossom"
            page.locator("#find").fill("")
    page.goto(url + "#cards")
    page.locator("#sort").select_option("Price: high to low")
    page.get_by_text("Catalog estimates in USD", exact=False).first.wait_for()
    page.locator("#q").focus()
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement !== document.body")
    page.locator(".ygo-item").first.click()
    page.locator(".card-page").wait_for()
    open_screen(page, url, "#types", ".tile.type")
    link = page.locator(".tile.type").first.get_attribute("href")
    open_screen(page, url, link, ".sample-deck, .tile")
    open_screen(page, url, "#events", ".tile")
    link = page.locator(".tile").first.get_attribute("href")
    open_screen(page, url, link, ".event-heading")
    deck_href = page.locator('a[href^="#deck/"]').first.get_attribute("href")
    open_screen(page, url, deck_href, ".deck-header")
    assert page.locator(".ygo-qty").count() > 0
    assert page.locator(".ygo-rank").count() == 0



def check_event_result_search(page, url, mobile=False):
    def norm(value):
        bare = "".join(c for c in unicodedata.normalize("NFKD", value).lower()
                       if not unicodedata.category(c).startswith("M"))
        return re.sub(r"[^a-z0-9]+", " ", bare).strip()

    # Choose a populated event from the snapshot and independently compute exact matches.
    counts = Counter(d[1] for d in DECK_DATA["decks"])
    event, total = counts.most_common(1)[0]
    decks = [d for d in DECK_DATA["decks"] if d[1] == event]
    common = Counter(d[3] for d in decks if norm(d[3]) and d[3] != "Unknown").most_common(1)[0][0]
    query = common.upper()
    aliases = CARD_DATA["aliases"]
    def matches_text(d, q):
        names = [CARD_BY_ID[cid][1] for part in d[8:11] for code in part[::2]
                 if (cid := aliases.get(str(code), code)) in CARD_BY_ID]
        return norm(q) in norm(f"{d[2] or ''} {d[3] or ''} {DECK_DATA['events'][d[1]][0]}") or any(norm(q) in norm(name) for name in names)
    matches = {f"#deck/{d[0]}" for d in decks if matches_text(d, query)}
    assert 1 < len(matches) < total
    open_screen(page, url, f"#event/{event}", "#event-find")
    box = page.get_by_label("Find a player, deck or card")
    rows = page.locator("#event-results a.tile.row")
    original = rows.evaluate_all("els => els.map(e => e.getAttribute('href'))")
    assert set(original) == {f"#deck/{d[0]}" for d in decks}
    expected = [href for href in original if href in matches]
    expected_groups = page.locator("#event-results").evaluate("""(list, links) => {
        const groups = []; let title = null;
        for (const el of list.children) {
            if (el.tagName === 'H3') title = el.textContent;
            else if (links.includes(el.getAttribute('href')) && !groups.includes(title)) groups.push(title);
        }
        return groups;
    }""", expected)
    archetypes = page.locator(".event-heading .spread a").evaluate_all("els => els.map(e => e.getAttribute('href'))")

    if not mobile:
        page.locator("#view").focus()
        page.keyboard.press("/")
        assert page.evaluate("document.activeElement.id") == "event-find"
    box.fill(query)
    assert rows.evaluate_all("els => els.map(e => e.getAttribute('href'))") == expected
    assert page.locator(".tournament-placement-group").all_text_contents() == expected_groups
    assert page.locator("#event-matches").inner_text() == f"{len(matches)} of {total} decks"
    assert page.locator(".event-heading .spread a").evaluate_all("els => els.map(e => e.getAttribute('href'))") == archetypes
    fits(page, "filtered tournament results")
    last = rows.last
    last.scroll_into_view_if_needed()
    # WebKit can scroll further during a tap; the route saves the actual
    # position at activation, so take the reference at the same point.
    last.evaluate("el => el.addEventListener('click', () => { window.__eventBackY = scrollY; }, {once:true})")
    last.click()
    page.wait_for_url("**" + expected[-1])
    page.locator(".deck-header").wait_for()
    offset = page.evaluate("window.__eventBackY")
    back = page.locator(".back")
    assert back.get_attribute("href") == f"#event/{event}"
    back.click()
    page.wait_for_url(f"**#event/{event}")
    box.wait_for()
    assert box.input_value() == query
    assert rows.evaluate_all("els => els.map(e => e.getAttribute('href'))") == expected
    # The event content is rendered synchronously; Back restores its scroll.
    if offset > 0:
        page.wait_for_function("y => Math.abs(scrollY - y) <= 8", arg=offset)
        assert abs(page.evaluate("scrollY") - offset) <= 8
    box.fill("zzzzzz-not-a-deck-000000")
    assert rows.count() == 0 and page.locator(".tournament-placement-group").count() == 0
    assert page.locator("#event-matches").inner_text() == "No matching decks."
    # A different event begins unfiltered; the previous event keeps only its own query.
    other = next(i for i, n in counts.most_common() if i != event and n > 1)
    open_screen(page, url, f"#event/{other}", "#event-find")
    assert box.input_value() == "" and rows.count() == counts[other]
    open_screen(page, url, f"#event/{event}", "#event-find")
    assert box.input_value() == "zzzzzz-not-a-deck-000000"
    # Player search, then clear to restore the original order and placements.
    player = next(d[2] for d in decks if d[2] and norm(d[2]))
    box.fill(player)
    player_matches = {f"#deck/{d[0]}" for d in decks if matches_text(d, player)}
    assert rows.evaluate_all("els => els.map(e => e.getAttribute('href'))") == [href for href in original if href in player_matches]
    box.fill("")
    assert rows.evaluate_all("els => els.map(e => e.getAttribute('href'))") == original
    assert page.locator("#event-matches").inner_text() == ""
    print(f"Verified event-specific player and deck search, placements, Back and clearing ({'phone' if mobile else 'desktop'})")


def check_event_card_search(page, url, mobile=False):
    aliases = CARD_DATA["aliases"]
    event_lists = {}
    for d in DECK_DATA["decks"]:
        event_lists.setdefault(d[1], []).append(d)
    def ids(d):
        return {aliases.get(str(code), code) for part in d[8:11] for code in part[::2]}
    # Find a Side Deck card used in a recent tournament but absent from its winner.
    match_by_event = None
    for i in sorted(event_lists, key=lambda e: DECK_DATA["events"][e][1], reverse=True):
        ds = event_lists[i]
        if DECK_DATA["events"][i][2] != "TCG" or len(ds) < 3:
            continue
        winner = next((d for d in ds if (d[4] or "").lower() in ("winner", "champion", "1st place")), None)
        if winner is None:
            continue
        for card in (aliases.get(str(code), code) for d in ds for code in d[10][::2]):
            if card in CARD_BY_ID and card not in ids(winner):
                by = {e: [d for d in rows if card in ids(d)] for e, rows in event_lists.items()
                      if DECK_DATA["events"][e][2] == "TCG"}
                ranked = sorted((e for e in by if by[e]), key=lambda e: (-int(DECK_DATA['events'][e][1].replace('-','')), -len(by[e]), DECK_DATA['events'][e][0]))
                if i in ranked[:24] and 0 < len(by[i]) < len(ds):
                    match_by_event = by
                    break
        if match_by_event is not None:
            break
    assert match_by_event is not None
    query = str(card)
    open_screen(page, url, "#events", "#q")
    page.locator('.seg [data-fmt="TCG"]').click()
    box = page.get_by_label("Search events")
    box.fill(query)
    tiles = page.locator('#out .tile')
    assert tiles.evaluate_all("els => els.map(e => Number(e.hash.slice(7)))") == ranked[:24]
    tile = page.locator(f'#out .tile[href="#event/{i}"]')
    assert f"{len(match_by_event[i])} of {len(ds)} decks" in tile.inner_text()
    assert tile.locator(".won").inner_text() == "Won by " + (winner[3] if winner[3] != "Unknown" else winner[2] or "unknown player")
    fits(page, "card-matching tournament listing")
    if mobile: tile.tap()
    else: tile.focus(); page.keyboard.press("Enter")
    page.wait_for_url(f"**#event/{i}")
    local = page.get_by_label("Find a player, deck or card")
    assert local.input_value() == query
    rows = page.locator("#event-results a.tile.row")
    assert set(rows.evaluate_all("els => els.map(e => Number(e.hash.slice(6)))")) == {d[0] for d in match_by_event[i]}
    assert page.locator("#event-matches").inner_text() == f"{len(match_by_event[i])} of {len(ds)} decks"
    local.fill(CARD_BY_ID[card][1])
    assert {d[0] for d in match_by_event[i]} <= set(rows.evaluate_all("els => els.map(e => Number(e.hash.slice(6)))"))
    local.fill(query)
    rows.first.click()
    page.locator(".deck-header").wait_for()
    page.locator(".back").click()
    local.wait_for()
    assert local.input_value() == query
    assert set(rows.evaluate_all("els => els.map(e => Number(e.hash.slice(6)))")) == {d[0] for d in match_by_event[i]}
    local.fill("")
    assert rows.count() == len(ds)
    page.locator(".back").click()
    box.wait_for()
    assert box.input_value() == query
    box.fill("")
    open_screen(page, url, "#home", "#find")
    home = page.get_by_label("Search cards by name or ID, decks, players and tournaments")
    home.fill(query)
    event_link = page.locator('#out a[data-find][href="#events"]')
    event_link.wait_for()
    assert event_link.inner_text().startswith("See ")
    event_link.click()
    box.wait_for()
    assert box.input_value() == query
    assert page.locator('[data-fmt="All"]').get_attribute("aria-pressed") == "true"
    assert page.locator('#out .tile').count() > 0
    box.fill("")
    page.goto(url + "#home")
    home.wait_for()
    home.fill("")
    print(f"Verified card search through tournaments, true totals/winner, exact ID, name, Home and Back ({'phone' if mobile else 'desktop'})")


def check_missing_card_list(page, url, mobile=False):
    # Work entirely from a verified recorded list and synthetic owned copies.
    aliases = CARD_DATA["aliases"]
    canonical = lambda code: aliases.get(str(code), code)
    deck = next(d for d in reversed(DECK_DATA["decks"])
                if DECK_DATA["events"][d[1]][2] == "TCG" and d[9] and d[10]
                and sum(d[8][1::2]) >= 40
                and all(canonical(code) in CARD_BY_ID for part in d[8:] for code in part[::2]))
    required = Counter()
    for part in deck[8:10]:
        for code, qty in zip(part[::2], part[1::2]):
            required[canonical(code)] += qty
    owned_codes = [code for code, qty in zip(deck[8][::2], deck[8][1::2]) for _ in range(qty)][:20]
    have = Counter(canonical(code) for code in owned_codes)
    missing = required - have
    assert missing and have
    text = "#main\n" + "\n".join(map(str, owned_codes)) + "\n4294967295\n"
    open_screen(page, url, "#owned", "#owned-text")
    page.reload()  # discard any intercepted deck snapshot from an earlier test
    page.locator("#owned-text").wait_for()
    page.locator("#owned-text").fill(text)
    page.get_by_text("20 cards saved in this browser", exact=True).wait_for()
    page.locator("#owned-unread").get_by_text("Card #4294967295", exact=False).wait_for()
    page.locator("#out .tiles a").first.wait_for()
    fits(page, "owned deck matches")
    # Calculate expected collection rankings independently from the public fixtures.
    def ranked(by_price, budget=None):
        latest = max(datetime.fromisoformat(e[1]) for e in DECK_DATA["events"])
        since = (latest - timedelta(days=183)).date().isoformat()
        candidates = {}
        for d in DECK_DATA["decks"]:
            e = DECK_DATA["events"][d[1]]
            if e[2] != "TCG" or e[1] < since or sum(d[8][1::2]) < 40:
                continue
            needed = Counter()
            for part in d[8:10]:
                for code, qty in zip(part[::2], part[1::2]):
                    needed[canonical(code)] += qty
            remaining = needed - have
            left = sum(remaining.values())
            if 1 - left / sum(needed.values()) < .25:
                continue
            prices = [CARD_BY_ID.get(code, [None] * 12)[8] for code in remaining]
            value = round(sum(qty * price for qty, price in zip(remaining.values(), prices)), 2) if all(p and p > 0 for p in prices) else None
            if budget is not None and (value is None or value > budget):
                continue
            key = (left, -d[0]) if not by_price else (value is None, value or 0, left, -d[0])
            group = d[0] if d[3] == "Unknown" else d[3]
            if group not in candidates or candidates[group][0] > key:
                candidates[group] = (key, d[0], value)
        return sorted(candidates.values())[:12]
    rows = page.locator("#out .tiles a")
    def check_order(by_price, budget=None):
        expected = ranked(by_price, budget)
        assert [int(row.get_attribute("href").split("/")[-1]) for row in rows.all()] == [r[1] for r in expected]
        for row, (_, _, value) in zip(rows.all(), expected):
            if value is None:
                assert "No full estimate" in row.inner_text()
            elif value:
                assert usd(value) in row.inner_text()
    check_order(False)
    select = page.get_by_label("Sort by")
    if mobile:
        select.select_option("price")
    else:
        select.focus()
        page.keyboard.press("End")
        page.keyboard.press("Enter")
    assert select.input_value() == "price"
    check_order(True)
    fits(page, "lowest missing price")
    assert page.locator("#owned-text").input_value() == text
    budget_select = page.get_by_label("Max missing cost (USD)")
    assert budget_select.input_value() == ""
    if mobile:
        budget_select.select_option("0")
    else:
        budget_select.focus()
        page.keyboard.press("Home")
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
    assert budget_select.input_value() == "0"
    check_order(True, 0)
    assert not rows.count()
    page.get_by_text("No decks with a full missing-card estimate within budget.").wait_for()
    cap = next(cap for cap in (5, 10, 25, 50, 100, 200) if ranked(True, cap))
    budget_select.select_option(str(cap))
    check_order(True, cap)
    fits(page, "owned deck budget")
    select.select_option("")
    check_order(False, cap)
    select.select_option("price")
    check_order(True, cap)
    first = rows.first.get_attribute("href")
    rows.first.click()
    page.wait_for_url("**" + first)
    page.locator(".deck-header").wait_for()
    back = page.locator(".back")
    assert back.get_attribute("href") == "#owned"
    assert "Decks I can build" in back.inner_text()
    back.click()
    page.wait_for_url("**#owned")
    select.wait_for()
    assert select.input_value() == "price"
    assert page.locator('[data-fmt="TCG"]').get_attribute("aria-pressed") == "true"
    assert page.locator("#owned-text").input_value() == text
    assert budget_select.input_value() == str(cap)
    check_order(True, cap)
    budget_select.select_option("")
    check_order(True)
    select.select_option("")
    check_order(False)
    # The deck-detail action remains tucked into its existing collapsed panel.
    open_screen(page, url, f"#deck/{deck[0]}", ".deck-header")
    panel = page.locator("#need")
    button = panel.get_by_role("button", name="Download missing cards")
    panel.locator("summary").wait_for()
    assert f"{sum(missing.values())} more card" in panel.locator("summary").inner_text()
    assert not button.is_visible()
    if mobile:
        panel.locator("summary").tap()
    else:
        panel.locator("summary").focus()
        page.keyboard.press("Enter")
    button.wait_for()
    assert "Unrecognized owned cards not counted." in panel.locator(".caption").inner_text()
    expected = {CARD_BY_ID[code][1]: qty for code, qty in missing.items()}
    with page.expect_download() as received:
        if mobile:
            button.tap()
        else:
            button.focus(); page.keyboard.press("Enter")
    download = received.value
    assert re.fullmatch(r"missing-[a-z0-9-]+\.txt", download.suggested_filename)
    lines = download.path().read_text(encoding="utf-8").splitlines()
    actual = {name: int(n) for n, name in (line.split(" ", 1) for line in lines)}
    assert len(lines) == len(actual) and actual == expected
    fits(page, "missing cards")
    # An incomplete recorded deck must not offer a partial shopping list as complete.
    bad = json.loads(json.dumps(DECK_DATA))
    affected = next(d for d in bad["decks"] if d[0] == deck[0])
    affected[8][-2] = 0xffffffff
    pattern = "**/data/decks.json*"
    page.route(pattern, lambda route: route.fulfill(json=bad))
    page.reload()
    panel.locator("summary").wait_for()
    panel.locator("summary").click()
    panel.locator(".caption").get_by_text("Incomplete tournament list.", exact=False).wait_for()
    assert button.count() == 0
    page.unroute(pattern)
    # With all necessary cards saved, no unnecessary export appears; reload preserves them.
    every = "#main\n" + "\n".join(str(code) for code, n in required.items() for _ in range(n))
    page.evaluate("text => localStorage.setItem('decklab-owned', text)", every)
    page.reload()
    panel.locator("summary").get_by_text("You own this Main and Extra Deck", exact=True).wait_for()
    assert button.count() == 0
    page.evaluate("localStorage.removeItem('decklab-owned')")
    page.reload()
    page.locator(".deck-header").wait_for()
    assert not panel.is_visible()
    print(f"Verified missing-card text, saved ownership and fail-closed export ({'phone' if mobile else 'desktop'})")


def check_text_search(page, url, mobile=False):
    # Reload to verify ordinary name search never downloads the 4MB text catalog.
    calls = []
    fail_once = True
    def serve_text(route):
        nonlocal fail_once
        calls.append(route.request.url)
        if fail_once:
            fail_once = False
            route.fulfill(status=200, content_type="application/json", body="null")
        else:
            route.continue_()
    page.route("**/data/text.json*", serve_text)
    page.goto(url + "#cards")
    # Wait for the first catalog request; otherwise WebKit logs its cancellation on reload.
    page.locator("#search-in").wait_for()
    page.reload()
    mode, query = page.locator("#search-in"), page.locator("#q")
    mode.wait_for()
    assert mode.input_value() == "Name"
    query.fill("Ash Blossom")
    page.locator("#out .ygo-item").first.wait_for()
    assert not calls
    query.fill("")
    mode.select_option("Card text")
    assert not calls
    query.fill("BANISH 1 DRAGON")
    page.get_by_text("Card text unavailable.", exact=True).wait_for()
    assert page.locator("#out .ygo-item").count() == 0
    page.locator("#retry-text").click()
    page.locator("#out .ygo-item").first.wait_for()
    def norm(s):
        return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in unicodedata.normalize("NFKD", s).lower()
                      if not unicodedata.category(c).startswith("M"))).strip()
    def expected(fmt, kind=None):
        return {c[0] for c in CATALOG if "banish 1 dragon" in norm(CARD_TEXT.get(str(c[0]), ""))
                and FORMAT_VALUES[fmt].get(c[0], c[{"TCG":9,"OCG":10,"Genesys":11}[fmt]]) is not None
                and (kind is None or kind in c[2])}
    def ids():
        return set(page.locator("#out .ygo-item").evaluate_all("els => els.map(e => Number(e.dataset.card))"))
    assert len(calls) == 2 and expected("TCG") and ids() == expected("TCG")
    page.locator('[data-fmt="OCG"]').click()
    assert ids() == expected("OCG")
    page.locator("#kind").select_option("Spells")
    assert ids() == expected("OCG", "Spell")
    page.locator("#kind").select_option("All cards")
    page.locator("#out .ygo-item").first.click()
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    page.wait_for_url("**#cards")
    assert mode.input_value() == "Card text" and query.input_value() == "BANISH 1 DRAGON"
    assert ids() == expected("OCG")
    fits(page, "card text search")
    mode.select_option("Name")
    assert not ids()
    query.fill("")
    page.locator('[data-fmt="TCG"]').click()
    assert page.locator(".ygo-rank").count() == 32
    assert len(calls) == 2
    page.unroute("**/data/text.json*", serve_text)
    print(f"Verified lazy card text search, retry, phrase matches, type/format and Back ({'phone' if mobile else 'desktop'})")


def check_card_id_search(page, url, mobile=False):
    ash = next(c for c in CATALOG if c[1] == "Ash Blossom & Joyous Spring")
    alias, canonical = next((int(a), c) for a, c in CARD_DATA["aliases"].items()
                            if a.isdigit() and int(a) not in CARD_BY_ID and c in CARD_BY_ID
                            and FORMAT_VALUES["TCG"].get(c) in (1, 2)
                            and not any(t in CARD_BY_ID[c][2] for t in ("Skill", "Token")))
    small = next(c for c in CATALOG if 0 < c[0] < 10_000_000
                 and FORMAT_VALUES["TCG"].get(c[0], c[9]) is not None)
    def ids(selector="#out .ygo-item"):
        return [int(i) for i in page.locator(selector).evaluate_all("els => els.map(e => e.dataset.card)")]

    page.goto(url + "#cards")
    query = page.locator("#q")
    query.wait_for()
    for value, cid in ((str(ash[0]), ash[0]), (str(alias), canonical), (f"{small[0]:08d}", small[0])):
        query.fill(value)
        assert ids() == [cid], (value, ids())
    query.fill("Number 39: Utopia")
    assert 84013237 in ids()
    query.fill("4294967296")
    assert not ids()
    query.fill(str(alias))
    page.locator("#kind").select_option("Spells" if "Monster" in CARD_BY_ID[canonical][2] else "Monsters")
    assert not ids(), "ID search must respect card-type filters"
    page.locator("#kind").select_option("All cards")
    panel = page.locator(".monster-filters")
    panel.locator("summary").click()
    # An incompatible previous filter must not leak into a new Home search.
    wrong_attr = "FIRE" if CARD_BY_ID[canonical][4] != "FIRE" else "DARK"
    page.locator("#monster-attribute").select_option(wrong_attr)
    assert not ids()
    page.goto(url + "#home")
    page.locator("#find").fill(str(alias))
    assert ids() == [canonical]
    more = page.locator('#out a[data-find][href="#cards"]')
    if mobile:
        more.tap()
    else:
        more.focus()
        page.keyboard.press("Enter")
    page.wait_for_url("**#cards")
    assert query.input_value() == str(alias) and ids() == [canonical]
    assert not panel.get_attribute("open") and page.locator("#monster-attribute").input_value() == ""
    page.locator("#out .ygo-item").click()
    page.get_by_role("heading", name=CARD_BY_ID[canonical][1], exact=True).wait_for()
    page.locator(".back").click()
    page.wait_for_url("**#cards")
    assert query.input_value() == str(alias) and ids() == [canonical]
    query.fill("")
    fits(page, "ID search")

    page.goto(url + "#banlist")
    page.locator('[data-fmt="TCG"]').click()
    page.locator("#q").fill(str(alias))
    assert ids() == [canonical]
    assert page.locator(".banlist-group").get_attribute("data-limit") == str(FORMAT_VALUES["TCG"][canonical])
    page.locator("#q").fill("")
    fits(page, "restriction ID search")

    page.goto(url + "#check")
    page.get_by_role("button", name="Build a deck").click()
    page.get_by_label("Add a card").fill(str(alias))
    tile = page.locator("#add-found [data-card]")
    assert ids("#add-found [data-card]") == [canonical]
    if mobile:
        tile.tap()
    else:
        tile.focus()
        page.keyboard.press("Enter")
    # A search alias selects its canonical card. Existing imported artwork IDs are untouched.
    assert page.locator(f'[data-edit$="-{canonical}-less"]').count() == 1
    page.get_by_role("button", name="Undo", exact=True).click()
    assert not page.locator(f'[data-edit$="-{canonical}-less"]').count()
    page.get_by_role("button", name="Done editing").click()
    page.goto(url + "#home")
    page.locator("#find").fill("")
    page.goto(url + "#cards")
    # Same-document hash navigation can complete before the target route renders.
    page.locator(".ygo-rank").last.wait_for()
    assert page.locator(".ygo-rank").count() == 32
    print(f"Verified passcode search, aliases, filters, Home handoff, Back, list and deck edits ({'phone' if mobile else 'desktop'})")


def check_monster_filters(page, url, mobile=False):
    page.goto(url + "#cards")
    panel = page.locator(".monster-filters")
    panel.wait_for()
    assert panel.get_attribute("open") is None
    assert page.locator(".ygo-rank").count() == 32
    if mobile:
        panel.locator("summary").tap()
    else:
        panel.locator("summary").focus()
        page.keyboard.press("Enter")
    attr, race, scale = (page.locator("#monster-" + key) for key in ("attribute", "race", "scale"))
    assert attr.is_visible() and race.is_visible() and scale.is_visible()
    assert all(c.bounding_box()["height"] >= 44 for c in (attr, race, scale))
    page.locator('[data-fmt="TCG"]').click()
    attr.select_option("DARK"); race.select_option("Dragon")
    scale.select_option("Level 4")
    page.locator("#sort").select_option("Name A–Z")

    def expected(fmt, scale_label, query=""):
        kind, amount = scale_label.split()
        def matches(c):
            actual = "Link" if "Link" in c[2] else "Rank" if "XYZ" in c[2] else "Level"
            return ("Monster" in c[2] and c[4] == "DARK" and c[3] == "Dragon" and c[5] == int(amount)
                    and actual == kind and query.lower() in c[1].lower()
                    and FORMAT_VALUES[fmt].get(c[0], c[{"TCG":9,"OCG":10,"Genesys":11}[fmt]]) is not None)
        return {c[0] for c in CATALOG if matches(c)}

    def ids():
        return set(page.locator("#out .ygo-item").evaluate_all("els => els.map(e => Number(e.dataset.card))"))
    matching = expected("TCG", "Level 4")
    assert 0 < len(matching) <= 80 and ids() == matching
    assert "3 active" in panel.locator("summary").inner_text()
    panel.locator("summary").click()
    assert panel.get_attribute("open") is None and ids() == matching
    page.locator("#out .ygo-item").first.click()
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    page.wait_for_url("**#cards")
    panel.wait_for()
    assert ids() == matching and panel.get_attribute("open") is None
    panel.locator("summary").click()
    assert (attr.input_value(), race.input_value(), scale.input_value()) == ("DARK","Dragon","Level 4")
    page.locator('[data-fmt="OCG"]').click()
    assert ids() == expected("OCG", "Level 4")
    page.locator("#kind").select_option("Extra Deck")
    scale.select_option("Rank 4")
    assert ids() == expected("OCG", "Rank 4") and ids()
    query = CARD_BY_ID[next(iter(ids()))][1]
    page.locator("#q").fill(query)
    assert ids() == expected("OCG", "Rank 4", query)
    page.locator("#q").fill("")
    fits(page, "monster filters")
    page.locator("#monster-clear").click()
    assert attr.input_value() == race.input_value() == scale.input_value() == ""
    assert page.evaluate("document.activeElement.id === 'monster-attribute'")
    attr.select_option("DARK")
    page.locator("#kind").select_option("Spells")
    assert not panel.is_visible() and ids() and all("Spell" in CARD_BY_ID[i][2] for i in ids())
    page.locator("#kind").select_option("All cards")
    assert panel.is_visible() and panel.get_attribute("open") is None
    assert attr.input_value() == ""
    page.locator("#sort").select_option("Most played")
    assert page.locator(".ygo-rank").count() == 32
    print(f"Verified monster filters, combined search and Back ({'phone' if mobile else 'desktop'})")


def check_genesys_points(page, url, mobile=False):
    page.goto(url + "#cards")
    point = page.locator("#genesys-points")
    assert point.is_hidden()
    fmt = page.locator('[data-fmt="Genesys"]')
    if mobile:
        fmt.tap()
    else:
        fmt.focus()
        page.keyboard.press("Enter")
    assert point.is_visible() and point.input_value() == ""
    assert point.bounding_box()["height"] >= 44
    q = page.locator("#q")
    q.fill("Blue-Eyes")
    page.locator("#sort").select_option("Name A–Z")
    def expected(cap):
        return {c[0] for c in CATALOG
                if "blue-eyes" in c[1].lower()
                and not re.search(r"Link|Pendulum|Token", c[2], re.I)
                and (p := FORMAT_VALUES["Genesys"].get(c[0], c[11])) is not None
                and 0 <= p <= cap}
    def ids():
        return set(page.locator("#out .ygo-item").evaluate_all("els => els.map(e => Number(e.dataset.card))"))
    if mobile:
        point.select_option("0")
    else:
        point.focus()
        page.keyboard.press("Home")
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
    assert point.input_value() == "0"
    assert ids() == expected(0) and ids()
    fits(page, "Genesys zero points")
    point.select_option("5")
    assert ids() == expected(5) and expected(5) > expected(0)
    page.locator("#out .ygo-item").first.click()
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    point.wait_for()
    assert point.input_value() == "5" and ids() == expected(5)
    page.locator('[data-fmt="TCG"]').click()
    assert point.is_hidden()
    tcg = {c[0] for c in CATALOG if "blue-eyes" in c[1].lower() and
           FORMAT_VALUES["TCG"].get(c[0], c[9]) is not None}
    assert ids() == tcg
    page.locator('[data-fmt="Genesys"]').click()
    assert point.input_value() == "5" and ids() == expected(5)
    point.select_option("20")
    assert ids() == expected(20) and expected(20) > expected(5)
    q.fill("Ash Blossom & Joyous Spring")
    point.select_option("0")
    assert not ids()
    point.select_option("20")
    assert len(ids()) == 1
    point.select_option("")
    q.fill("")
    page.locator("#sort").select_option("Most played")
    assert page.locator(".ygo-rank").count() == 32
    page.locator('[data-fmt="OCG"]').click()
    assert point.is_hidden()
    print(f"Verified Genesys points cap, known zero, format and Back ({'phone' if mobile else 'desktop'})")


def check_card_limit(page, url, mobile=False):
    page.goto(url + "#cards")
    limit = page.locator("#card-limit")
    point = page.locator("#genesys-points")
    page.locator('[data-fmt="TCG"]').click()
    assert limit.is_visible() and limit.input_value() == "" and point.is_hidden()
    assert limit.bounding_box()["height"] >= 44
    q = page.locator("#q")
    q.fill("Dragon")
    page.locator("#sort").select_option("Name A–Z")

    def ids():
        return set(page.locator("#out .ygo-item").evaluate_all("els => els.map(e => Number(e.dataset.card))"))

    def expected(fmt, value, word="dragon", kind=None):
        i = 9 if fmt == "TCG" else 10
        return {c[0] for c in CATALOG if word in c[1].lower()
                and FORMAT_VALUES[fmt].get(c[0], c[i]) == value
                and (kind is None or kind in c[2])}

    if mobile:
        limit.select_option("0")
    else:
        limit.focus()
        page.keyboard.press("Home")
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
    assert limit.input_value() == "0" and ids() == expected("TCG", 0) and ids()
    fits(page, "TCG restriction")
    limit.select_option("1")
    assert ids() == expected("TCG", 1) and ids()
    page.locator("#out .ygo-item").first.click()
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    limit.wait_for()
    assert limit.input_value() == "1" and q.input_value() == "Dragon" and ids() == expected("TCG", 1)
    page.locator('[data-fmt="OCG"]').click()
    assert ids() == expected("OCG", 1) and ids()
    limit.select_option("0")
    assert ids() == expected("OCG", 0) and ids()
    page.locator('[data-fmt="Genesys"]').click()
    assert limit.is_hidden() and point.is_visible()
    page.locator('[data-fmt="TCG"]').click()
    assert limit.is_visible() and limit.input_value() == "0" and point.is_hidden()
    assert ids() == expected("TCG", 0)

    # Known Unlimited values and unknowns must not be conflated.
    q.fill("Blue-Eyes")
    limit.select_option("3")
    assert ids() == expected("TCG", 3, "blue-eyes") and ids()
    page.locator("#kind").select_option("Spells")
    assert ids() == expected("TCG", 3, "blue-eyes", "Spell")
    page.locator("#kind").select_option("All cards")
    q.fill("")
    limit.select_option("2")
    assert ids() == expected("TCG", 2, "") and ids()
    page.locator("#kind").select_option("Spells")
    assert ids() == expected("TCG", 2, "", "Spell") and ids()
    page.locator("#search-in").select_option("Card text")
    q.fill("draw 1 card")
    page.locator("#out .ygo-item").first.wait_for()
    def normalized(value):
        return re.sub(r"[^a-z0-9]+", " ", "".join(x for x in unicodedata.normalize("NFKD", value.lower()) if not unicodedata.combining(x))).strip()
    expected_effect = {i for i in expected("TCG", 2, "", "Spell")
                       if "draw 1 card" in normalized(CARD_TEXT.get(str(i), ""))}
    assert ids() == expected_effect and ids()
    page.locator("#search-in").select_option("Name")
    page.locator("#kind").select_option("All cards")
    # The Home "All matches" handoff clears a prior restriction.
    page.goto(url + "#home")
    find = page.locator("#find")
    find.fill("Blue-Eyes")
    page.locator('#out a[data-find][href="#cards"]').click()
    limit.wait_for()
    assert limit.input_value() == "" and q.input_value() == "Blue-Eyes"
    assert ids() == {c[0] for c in CATALOG if "blue-eyes" in c[1].lower()
                     and FORMAT_VALUES["TCG"].get(c[0], c[9]) is not None}
    page.locator("#sort").select_option("Name A–Z")
    limit.select_option("1")
    # Empty results, then clear returns to the default most played grid.
    q.fill("zzzzzz no card")
    assert not ids()
    limit.select_option("")
    q.fill("")
    page.locator("#sort").select_option("Most played")
    assert page.locator(".ygo-rank").count() == 32
    page.goto(url + "#home")
    page.locator("#find").fill("")
    page.locator(".news-tile").first.wait_for()
    print(f"Verified exact card restrictions, combined search, format and Back ({'phone' if mobile else 'desktop'})")


def check_deck_trends(page, url, mobile=False):
    events, decks = DECK_DATA["events"], DECK_DATA["decks"]
    latest = datetime.fromisoformat(max(e[1] for e in events))

    def totals(fmt):
        ages = [(latest - datetime.fromisoformat(events[d[1]][1])).days
                for d in decks if events[d[1]][2] == fmt]
        return sum(30 <= age < 60 for age in ages), sum(0 <= age < 30 for age in ages)

    page.goto(url + "#types")
    panel = page.locator(".deck-trends")
    panel.wait_for()
    assert panel.get_attribute("open") is None
    assert not panel.locator("#deck-trends").is_visible()
    summary = panel.locator("summary")
    if mobile:
        summary.tap()
    else:
        summary.focus()
        page.keyboard.press("Enter")
    panel.locator(".trend-periods").wait_for()
    for fmt in ("TCG", "OCG", "Genesys"):
        page.locator(f'[data-fmt="{fmt}"]').click()
        prior, recent = totals(fmt)
        periods = panel.locator(".trend-periods span")
        assert f"{prior:,} deck" in periods.nth(0).inner_text()
        assert f"{recent:,} deck" in periods.nth(1).inner_text()
        if prior < 10 or recent < 10:
            assert "At least 10 recorded decks" in panel.inner_text()
        else:
            assert panel.locator(".compare-group").count() == 2
            for group in panel.locator(".compare-group").all():
                assert group.locator("li").count() <= 5
                for row in group.locator("li").all():
                    assert "pp" in row.locator("b").inner_text()
                    assert "→" in row.locator("small").inner_text()
                    assert row.locator("a").get_attribute("href").startswith(f"#type/{fmt}/")
        fits(page, f"{fmt} deck trends")
    page.locator('[data-fmt="All"]').click()
    panel.get_by_text("Choose one format to compare.", exact=True).wait_for()
    assert panel.locator(".trend-periods").count() == 0
    page.locator('[data-fmt="TCG"]').click()
    panel.locator(".trend-periods").wait_for()
    before = panel.locator("#deck-trends").inner_text()
    page.locator("#q").fill("zz-no-such-archetype-zz")
    assert panel.locator("#deck-trends").inner_text() == before
    assert page.locator(".tile.type").count() == 0
    page.locator("#q").fill("")
    assert page.locator(".tile.type").count() > 0
    trend_link = panel.locator(".compare-group a").first
    if trend_link.count():
        trend_link.click()
        page.locator(".sample-deck, .tile").first.wait_for()
        fits(page, "Trend archetype link")
    print(f"Verified historical deck trends, format and search controls ({'phone' if mobile else 'desktop'})")


def check_deck_type_period(page, url, mobile=False):
    """Deck type rankings use the selected historical window, not stale price claims."""
    from urllib.parse import unquote
    events, decks = DECK_DATA["events"], DECK_DATA["decks"]
    latest = datetime.fromisoformat(max(e[1] for e in events))
    oldest = min(datetime.fromisoformat(events[d[1]][1]) for d in decks)

    def placing(p):
        if p.lower() in ("winner", "champion", "1st place"):
            return 1
        if p.lower() in ("runner-up", "finalist"):
            return 2
        hit = re.search(r"\d+", p)
        return int(hit.group()) if hit else 9999

    def groups(fmt, days):
        counts, wins = Counter(), Counter()
        for d in decks:
            event = events[d[1]]
            if d[3] == "Unknown" or (fmt != "All" and event[2] != fmt):
                continue
            if days is not None and (latest - datetime.fromisoformat(event[1])).days > days:
                continue
            key = (event[2], d[3])
            counts[key] += 1
            if placing(d[4]) == 1:
                wins[key] += 1
        return counts, wins

    def date_label(d):
        return f"{d:%b} {d.day}, {d.year}"

    def activate(button):
        if mobile:
            button.tap()
        else:
            button.focus()
            page.keyboard.press("Enter")

    open_screen(page, url, "#types", "#type-period")
    period = page.get_by_label("Period")
    sort = page.get_by_label("Sort by")
    window = page.locator("#type-window")
    tiles = page.locator("#out .tile.type")
    assert period.input_value() == "30"
    assert period.locator("option").all_inner_texts() == ["30 days", "90 days", "All recorded"]

    def check_window(fmt, days, by_wins=False):
        counts, wins = groups(fmt, days)
        start = oldest if days is None else latest - timedelta(days=days)
        assert window.inner_text() == f"{date_label(start)} – {date_label(latest)}" + (" · Estimated prices" if days == 30 else "")
        assert tiles.count() == min(24, len(counts))
        scores = []
        for tile in tiles.all():
            path = tile.get_attribute("href").split("/", 2)
            key = path[1], unquote(path[2])
            assert key in counts
            shown = tile.inner_text()
            assert re.search(rf"\b{counts[key]:,} deck(?:s)?\b", shown), shown
            assert tile.locator(".won").all_inner_texts() == ([f"{wins[key]} win{'s' if wins[key] != 1 else ''}"] if wins[key] else [])
            if days != 30:
                assert tile.locator(".nowrap").count() == 0
            scores.append(wins[key] if by_wins else counts[key])
        assert scores == sorted(scores, reverse=True)
        fits(page, f"deck type period {fmt}, {days}")

    check_window("TCG", 30)
    sort.select_option("price")
    assert sort.input_value() == "price"
    period.select_option("90")
    assert sort.input_value() == ""
    assert sort.locator('option[value="price"]').evaluate('e => e.disabled && e.hidden')
    check_window("TCG", 90)
    sort.select_option("wins")
    check_window("TCG", 90, by_wins=True)
    period.select_option("all")
    assert sort.input_value() == "wins"
    check_window("TCG", None, by_wins=True)
    activate(page.locator('[data-fmt="All"]'))
    check_window("All", None, by_wins=True)
    activate(page.locator('[data-fmt="TCG"]'))
    check_window("TCG", None, by_wins=True)

    # Archetypes absent from the latest month become discoverable in longer windows.
    last30, _ = groups("TCG", 30)
    last90, _ = groups("TCG", 90)
    all_time, _ = groups("TCG", None)
    ninety_only = next((key for key in last90 if key not in last30 and re.fullmatch(r"[a-zA-Z0-9 ]+", key[1])))
    older = next((key for key in all_time if key not in last90 and re.fullmatch(r"[a-zA-Z0-9 ]+", key[1])))
    query = page.locator("#q")
    def tile_for(key):
        return page.locator(f'#out .tile.type[href="#type/{key[0]}/{quote(key[1], safe="")}"]')
    query.fill(ninety_only[1])
    period.select_option("30")
    assert tile_for(ninety_only).count() == 0
    assert sort.locator('option[value="price"]').evaluate('e => !e.disabled && !e.hidden')
    period.select_option("90")
    tile_for(ninety_only).wait_for()
    assert f"{last90[ninety_only]:,} deck" in tile_for(ninety_only).inner_text()
    query.fill(older[1])
    assert tile_for(older).count() == 0
    period.select_option("all")
    tile = tile_for(older)
    tile.wait_for()
    assert f"{all_time[older]:,} deck" in tile.inner_text()
    route = tile.get_attribute("href")
    activate(tile)
    page.wait_for_url("**" + route)
    page.locator(".sample-deck, #out .tile").first.wait_for()
    activate(page.locator(".back"))
    page.wait_for_url("**#types")
    period.wait_for()
    assert period.input_value() == "all"
    assert sort.input_value() == "wins"
    assert query.input_value() == older[1]
    assert tile_for(older).count() == 1
    query.fill("")
    period.select_option("30")
    sort.select_option("")
    check_window("TCG", 30)
    print(f"Verified deck type date periods, exact counts/wins, older archetypes, recent-only prices and Back ({'phone' if mobile else 'desktop'})")


def check_type_return(page, url, mobile=False):
    # A long deck type's sort, page and position should survive opening a result.
    events, decks = DECK_DATA["events"], DECK_DATA["decks"]
    counts = Counter((events[d[1]][2], d[3]) for d in decks if d[3] not in ("Unknown", ""))
    (fmt, name), n = counts.most_common(1)[0]
    assert n > 24
    route = f"#type/{fmt}/{quote(name, safe='')}"
    open_screen(page, url, route, "#out .tile")
    select = page.get_by_label("Sort by")
    select.select_option("wins")
    page.locator('#out [data-step="1"]').click()
    rows = page.locator("#out .tile")
    assert "Page 2 of" in page.locator("#out .pager").inner_text()
    expected = rows.evaluate_all("els => els.map(e => e.getAttribute('href'))")
    last = rows.last
    last.scroll_into_view_if_needed()
    last.evaluate("el => el.addEventListener('click', () => { window.__deckBackY = scrollY; }, {once:true})")
    href = last.get_attribute("href")
    if mobile:
        last.tap()
    else:
        last.focus()
        page.keyboard.press("Enter")
    page.wait_for_url("**" + href)
    page.locator(".deck-header").wait_for()
    offset = page.evaluate("window.__deckBackY")
    assert offset > 0
    back = page.locator(".back")
    assert back.get_attribute("href") == route
    assert "Deck type" in back.inner_text()
    back.focus()
    page.keyboard.press("Enter")
    page.wait_for_url("**" + route)
    select.wait_for()
    assert select.input_value() == "wins"
    assert "Page 2 of" in page.locator("#out .pager").inner_text()
    assert rows.evaluate_all("els => els.map(e => e.getAttribute('href'))") == expected
    assert abs(page.evaluate("scrollY") - offset) <= 8
    fits(page, "deck type return")

    # Opening the same list in a new tab has no navigation origin.
    direct = page.context.new_page()
    try:
        deck_id = int(href.rsplit("/", 1)[-1])
        record = next(d for d in decks if d[0] == deck_id)
        direct.goto(url + href)
        direct.locator(".deck-header").wait_for()
        assert direct.locator(".back").get_attribute("href") == f"#event/{record[1]}"
        direct.locator(".back").click()
        direct.locator(".event-heading").wait_for()
    finally:
        direct.close()
    print(f"Verified deck-type sort, page and scroll return, direct deck fallback ({'phone' if mobile else 'desktop'})")



def check_type_result_search(page, url, mobile=False):
    events, decks = DECK_DATA["events"], DECK_DATA["decks"]
    aliases = CARD_DATA["aliases"]
    counts = Counter((events[d[1]][2], d[3]) for d in decks if d[3] not in ("Unknown", ""))
    (fmt, name), n = counts.most_common(1)[0]
    all_decks = sorted((d for d in decks if d[3] == name and events[d[1]][2] == fmt),
                       key=lambda d: (events[d[1]][1], d[0]), reverse=True)
    def norm(value):
        value = "".join(c for c in unicodedata.normalize("NFKD", str(value).lower()) if not unicodedata.combining(c))
        return re.sub(r"[^a-z0-9]+", " ", value).strip()
    def card_names(d):
        return [CARD_BY_ID[aliases.get(str(i), i)][1] for part in d[8:] for i in part[::2]
                if aliases.get(str(i), i) in CARD_BY_ID]
    # Find a card used in some but not all lists, and a real player/event.
    card_count = Counter(name for d in all_decks for name in set(card_names(d)))
    card_name = next(x for x, count in card_count.most_common() if max(12, n // 4) < count < 3 * n // 4)
    chosen = next(d for d in all_decks if d[2])
    route = f"#type/{fmt}/{quote(name, safe='')}"
    open_screen(page, url, route, "#out .tile")
    search = page.get_by_role("searchbox", name="Find a tournament deck")
    select = page.get_by_label("Sort by")
    select.select_option("")
    if page.locator('#out [data-step="1"]').count():
        page.locator('#out [data-step="1"]').click()
    if not mobile:
        page.locator("#out .tile").first.focus()
        page.keyboard.press("/")
        assert search.evaluate("e => e === document.activeElement")
    def verify(query):
        search.fill(query)
        q = norm(query)
        expected = [d for d in all_decks if q in norm(" ".join(str(x or "") for x in (d[2], d[3], events[d[1]][0])))
                    or any(q in norm(c) for c in card_names(d))]
        links = page.locator("#out .tile").evaluate_all("els => els.map(e => e.getAttribute('href'))")
        assert links == [f"#deck/{d[0]}" for d in expected[:12]]
        if q:
            assert page.locator("#type-matches").inner_text() == (f"{len(expected)} of {n} decks" if expected else "No matching decks.")
        fits(page, "deck type search")
        return expected
    verify(chosen[2])
    verify(events[chosen[1]][0])
    expected = verify(card_name)
    assert 12 < len(expected) < n
    def placing(d):
        place = str(d[4] or "").lower()
        if place in ("winner", "champion", "1st place"):
            return 1
        if place in ("runner-up", "finalist"):
            return 2
        digits = re.search(r"\d+", place)
        return int(digits.group()) if digits else 9999
    select.select_option("wins")
    assert search.input_value() == card_name
    assert page.locator("#out .tile").evaluate_all("els => els.map(e => e.getAttribute('href'))") == [
        f"#deck/{d[0]}" for d in sorted(expected, key=placing)[:12]]
    page.locator('#out [data-step="1"]').click()
    assert "Page 2 of" in page.locator("#out .pager").inner_text()
    links = page.locator("#out .tile").evaluate_all("els => els.map(e => e.getAttribute('href'))")
    last = page.locator("#out .tile").last
    href = last.get_attribute("href")
    last.scroll_into_view_if_needed()
    if mobile:
        last.tap()
    else:
        last.focus()
        page.keyboard.press("Enter")
    page.wait_for_url("**" + href)
    page.locator(".deck-header").wait_for()
    page.locator(".back").click()
    page.wait_for_url("**" + route)
    search.wait_for()
    assert search.input_value() == card_name
    assert select.input_value() == "wins"
    assert "Page 2 of" in page.locator("#out .pager").inner_text()
    assert page.locator("#out .tile").evaluate_all("els => els.map(e => e.getAttribute('href'))") == links
    select.select_option("")
    verify("zzzzz nonexistent card and player")
    verify("")
    assert page.locator("#type-matches").inner_text() == ""
    print(f"Verified deck type player, event, card search, paging and Back ({'phone' if mobile else 'desktop'})")

def check_peer_compare(page, url, mobile=False):
    decks, events = DECK_DATA["decks"], DECK_DATA["events"]
    aliases = CARD_DATA["aliases"]

    def valid(deck):
        sizes = [sum(raw[1::2]) for raw in deck[8:]]
        return 40 <= sizes[0] <= 60 and sizes[1] <= 15 and sizes[2] <= 15 and all(
            code in CARD_BY_ID or aliases.get(str(code)) in CARD_BY_ID
            for raw in deck[8:] for code in raw[::2]
        )

    def cohort(deck):
        _, day, fmt = events[deck[1]]
        selected = datetime.fromisoformat(day)
        return [d for d in decks if d[0] != deck[0] and d[3] == deck[3] and events[d[1]][2] == fmt
                and 0 <= (selected - datetime.fromisoformat(events[d[1]][1])).days < 90 and valid(d)]

    eligible = [d for d in decks if d[3] not in ("", "Unknown") and valid(d)]
    chosen = next(d for d in eligible if len(cohort(d)) >= 3)
    expected = cohort(chosen)
    page.goto(url + f"#deck/{chosen[0]}")
    panel = page.locator(".deck-compare")
    panel.wait_for()
    assert panel.get_attribute("open") is None
    assert not panel.locator("#peer-compare").is_visible()
    summary = panel.locator("summary")
    if mobile:
        summary.tap()
    else:
        summary.focus()
        page.keyboard.press("Enter")
    panel.locator(".peer-cohort").wait_for()
    assert f"{len(expected)} other" in panel.locator(".peer-cohort").inner_text()
    assert "prior 90 days" in panel.locator(".peer-cohort").inner_text()
    assert panel.locator(".compare-group").count() == 2
    for rows in panel.locator(".compare-group").all():
        assert rows.locator("li").count() <= 6
        for row in rows.locator("li").all():
            assert f"/{len(expected)} ·" in row.locator("b").inner_text()
    fits(page, "Open peer comparison")
    summary.click()
    assert not panel.locator("#peer-compare").is_visible()
    invalid = next(d for d in decks if not valid(d) or d[3] == "Unknown")
    page.goto(url + f"#deck/{invalid[0]}")
    panel.locator("summary").click()
    panel.locator("#peer-compare").get_by_text("verified deck", exact=False).wait_for()
    assert "verified deck" in panel.locator("#peer-compare").inner_text()
    fits(page, "Unavailable peer comparison")
    print(f"Verified historical peer comparison ({'phone' if mobile else 'desktop'})")


def check_saved_comparison(page, url, mobile=False):
    aliases = CARD_DATA["aliases"]
    def canonical(code):
        return code if code in CARD_BY_ID else aliases.get(str(code), code)
    deck = next(d for d in DECK_DATA["decks"] if DECK_DATA["events"][d[1]][2] == "TCG"
                and all(part and all(canonical(code) in CARD_BY_ID for code in part[::2]) for part in d[8:]))
    codes = [[code for code, qty in zip(part[::2], part[1::2]) for _ in range(qty)] for part in deck[8:]]
    def ydk(parts):
        return "#created by Deck Lab\n" + "".join(mark + "\n" + "\n".join(map(str, part)) + "\n"
                                                    for mark, part in zip(("#main", "#extra", "!side"), parts))
    original = [part[:] for part in codes]
    edited = [part[:] for part in codes]
    moved_main = edited[0].pop()
    edited[2].append(moved_main)
    moved_extra = edited[1].pop()
    edited[2].append(moved_extra)
    changed = [{"name": "<b>My copy</b>", "fmt": "TCG", "q": ydk(edited)},
               {"name": "Exact list", "fmt": "TCG", "q": ydk(original)},
               {"name": "Bad list", "fmt": "TCG", "q": "not a recognized card"},
               {"name": "OCG list", "fmt": "OCG", "q": ydk(original)}]
    open_screen(page, url, f"#deck/{deck[0]}", ".deck-header")
    old = page.evaluate("localStorage.getItem('decklab-decks')")
    draft = page.evaluate("localStorage.getItem('decklab-deck')")
    page.evaluate("(rows) => localStorage.setItem('decklab-decks', JSON.stringify(rows))", changed)
    page.reload()
    panel = page.locator(".saved-compare")
    panel.wait_for()
    assert not panel.evaluate("e => e.open")
    summary = panel.locator("summary")
    if mobile:
        summary.tap()
    else:
        summary.focus()
        page.keyboard.press("Enter")
    select = panel.get_by_label("Saved deck")
    assert select.locator("option").all_inner_texts() == ["<b>My copy</b>", "Exact list", "Bad list"]
    assert panel.locator("option b").count() == 0
    result = panel.locator("#saved-diff")
    def verify_differences():
        expected = []
        for section, mine, theirs in zip(("main", "extra", "side"), edited, original):
            mine = Counter(map(canonical, mine))
            theirs = Counter(map(canonical, theirs))
            if mine - theirs or theirs - mine:
                expected.append((section, mine - theirs, theirs - mine))
        assert result.locator(".saved-diff-part").count() == len(expected)
        for part, (section, mine, theirs) in zip(result.locator(".saved-diff-part").all(), expected):
            assert part.get_attribute("data-section") == section
            groups = part.locator(".compare-group")
            for group, want in zip(groups.all(), (mine, theirs)):
                got = {int(row.get_attribute("data-diff-card")): int(row.locator("span").inner_text().rstrip("×"))
                       for row in group.locator("li").all()}
                assert got == want
        fits(page, "saved deck comparison")
    result.locator(".saved-diff-part").first.wait_for()
    verify_differences()
    select.select_option("1")
    assert "Same cards and copy counts" in result.inner_text()
    select.select_option("2")
    assert "Fix the saved list" in result.inner_text()
    assert result.locator("li").count() == 0
    select.select_option("0")
    verify_differences()
    link = result.locator("a").first
    if mobile:
        link.tap()
    else:
        link.focus()
        page.keyboard.press("Enter")
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    panel.wait_for()
    assert panel.evaluate("e => e.open") and select.input_value() == "0"
    verify_differences()
    assert page.evaluate("JSON.parse(localStorage.getItem('decklab-decks'))") == changed
    assert page.evaluate("localStorage.getItem('decklab-deck')") == draft
    page.evaluate("(rows) => localStorage.setItem('decklab-decks', JSON.stringify(rows))", [changed[3]])
    page.reload()
    page.locator(".deck-header").wait_for()
    assert panel.count() == 0
    page.evaluate("(old) => old === null ? localStorage.removeItem('decklab-decks') : localStorage.setItem('decklab-decks', old)", old)
    print(f"Verified saved deck comparison, exact section differences, invalid list and Back ({'phone' if mobile else 'desktop'})")


def check_draft_saved_comparison(page, url, mobile=False):
    """Compare a current list with another saved version, never changing either."""
    aliases = CARD_DATA["aliases"]
    def canonical(code):
        return code if code in CARD_BY_ID else aliases.get(str(code), code)

    recorded = next(d for d in DECK_DATA["decks"] if DECK_DATA["events"][d[1]][2] == "TCG"
                    and all(part and all(canonical(code) in CARD_BY_ID for code in part[::2]) for part in d[8:]))
    baseline = [[code for code, qty in zip(part[::2], part[1::2]) for _ in range(qty)] for part in recorded[8:]]
    draft = [part[:] for part in baseline]
    draft[2].append(draft[0].pop())
    draft[2].append(draft[1].pop())

    def ydk(parts):
        return "#created by Deck Lab\n" + "".join(mark + "\n" + "\n".join(map(str, part)) + "\n"
                                                 for mark, part in zip(("#main", "#extra", "!side"), parts))

    current_text = ydk(draft)
    saved = [{"name": "Current", "fmt": "TCG", "q": current_text},
             {"name": "<b>Baseline</b>", "fmt": "TCG", "q": ydk(baseline)},
             {"name": "Same list", "fmt": "TCG", "q": current_text},
             {"name": "Bad list", "fmt": "TCG", "q": "not a recognized card"},
             {"name": "OCG version", "fmt": "OCG", "q": ydk(baseline)}]
    keys = ["decklab-deck", "decklab-draft-meta", "decklab-decks"]
    page.goto(url + "#check")
    page.locator("#deck-text").wait_for()
    old = page.evaluate("ks => Object.fromEntries(ks.map(k => [k, localStorage.getItem(k)]))", keys)
    page.evaluate("""({q, rows}) => {
      localStorage.setItem('decklab-deck', q);
      localStorage.setItem('decklab-draft-meta',JSON.stringify({q,fmt:'TCG',name:'Current'}));
      localStorage.setItem('decklab-decks',JSON.stringify(rows));
    }""", {"q": current_text, "rows": saved})
    page.reload()
    panel = page.locator(".draft-compare")
    panel.wait_for()
    assert not panel.evaluate("e => e.open")
    assert panel.locator("summary").inner_text() == "Compare with saved deck"

    def activate(button):
        if mobile:
            button.tap()
        else:
            button.focus()
            page.keyboard.press("Enter")

    activate(panel.locator("summary"))
    select = panel.get_by_label("Saved deck")
    result = panel.locator("#saved-diff")
    assert select.locator("option").all_inner_texts() == ["<b>Baseline</b>", "Same list", "Bad list"]
    assert panel.locator("option b").count() == 0

    def verify_differences():
        expected = []
        for section, before, after in zip(("main", "extra", "side"), baseline, draft):
            before, after = Counter(map(canonical, before)), Counter(map(canonical, after))
            if before - after or after - before:
                expected.append((section, before - after, after - before))
        rows = result.locator(".saved-diff-part")
        assert rows.count() == len(expected)
        for row, (section, before, after) in zip(rows.all(), expected):
            assert row.get_attribute("data-section") == section
            for group, label, copies in zip(row.locator(".compare-group").all(), ("More in saved", "More in current"), (before, after)):
                assert group.locator("h4").inner_text() == f"{label} · {sum(copies.values())}"
                got = {int(item.get_attribute("data-diff-card")): int(item.locator("span").inner_text().rstrip("×"))
                       for item in group.locator("li").all()}
                assert got == copies
        fits(page, "draft saved comparison")

    result.locator(".saved-diff-part").first.wait_for()
    verify_differences()
    select.select_option(label="Same list")
    assert "Same cards and copy counts" in result.inner_text()
    select.select_option(label="Bad list")
    assert "Fix the saved list" in result.inner_text()
    assert result.locator("li").count() == 0
    select.select_option(label="<b>Baseline</b>")
    verify_differences()
    href = result.locator("a").first.get_attribute("href")
    activate(result.locator("a").first)
    page.wait_for_url("**" + href)
    page.locator(".card-page").wait_for()
    assert page.locator(".back").inner_text() == "← Your deck"
    page.locator(".back").click()
    page.wait_for_url("**#check")
    panel.wait_for()
    assert panel.evaluate("e => e.open")
    assert select.locator("option:checked").inner_text() == "<b>Baseline</b>"
    verify_differences()
    assert page.evaluate("localStorage.getItem('decklab-deck')") == current_text
    assert page.evaluate("JSON.parse(localStorage.getItem('decklab-decks'))") == saved
    assert page.evaluate("JSON.parse(localStorage.getItem('decklab-draft-meta')).name") == "Current"

    # Format and editing mode don't bring unrelated, invalid or stale lists into the panel.
    activate(page.locator('.verdicts [data-fmt="Genesys"]'))
    assert panel.count() == 0
    activate(page.locator('.verdicts [data-fmt="OCG"]'))
    panel.wait_for()
    activate(panel.locator("summary"))
    assert select.locator("option").all_inner_texts() == ["OCG version"]
    verify_differences()
    activate(page.locator('.verdicts [data-fmt="TCG"]'))
    assert select.locator("option:checked").inner_text() == "<b>Baseline</b>"
    activate(page.locator("#edit"))
    assert panel.count() == 0
    activate(page.locator("#edit"))
    panel.wait_for()
    assert panel.evaluate("e => e.open")
    verify_differences()

    # Deleting the selected version refreshes the comparison without replacing the draft.
    decks = page.locator("#my-decks")
    if not decks.evaluate("e => e.open"):
        activate(decks.locator("summary"))
    page.once("dialog", lambda d: d.accept())
    activate(decks.get_by_role("button", name="Delete <b>Baseline</b>", exact=True))
    assert select.locator("option").all_inner_texts() == ["Same list", "Bad list"]
    assert "Same cards and copy counts" in result.inner_text()
    assert page.evaluate("localStorage.getItem('decklab-deck')") == current_text

    # Saving a renamed current list must still exclude that exact saved item.
    page.once("dialog", lambda d: d.accept())
    activate(decks.get_by_role("button", name="Delete Current", exact=True))
    activate(page.locator("#save"))
    page.locator("#save-name").fill("Latest")
    activate(page.locator("#save-form button"))
    assert select.locator("option").all_inner_texts() == ["Same list", "Bad list"]
    assert page.evaluate("JSON.parse(localStorage.getItem('decklab-decks')).find(x=>x.name==='Latest').q") == current_text

    # Shared links must not expose saved local lists, even for the same format.
    chars = lambda part: base64.urlsafe_b64encode(b"".join(struct.pack("<I", code) for code in part)).decode().rstrip("=")
    page.goto(url + "#check/TCG/" + ".".join(chars(part) for part in draft))
    page.get_by_role("heading", name="Shared deck").wait_for()
    assert panel.count() == 0
    page.goto(url + "#check")
    page.get_by_label("Your deck").fill("not a recognized card")
    assert panel.count() == 0

    page.evaluate("old => Object.entries(old).forEach(([k,v]) => v===null ? localStorage.removeItem(k) : localStorage.setItem(k,v))", old)
    page.reload()
    print(f"Verified private draft comparison, exact section differences, edits, format, save/delete, shared links and Back ({'phone' if mobile else 'desktop'})")


def check_hand_panel(page, mobile=False):
    panel = page.locator(".test-hand")
    assert panel.count() == 1 and panel.get_attribute("open") is None
    summary = panel.locator("summary")
    if mobile:
        summary.tap()
    else:
        summary.focus()
        page.keyboard.press("Enter")
    hand = panel.locator(".ygo-grid .ygo-item")
    hand.first.wait_for()
    assert hand.count() == 5
    main = page.locator(".deck-section").first
    counts = {int(item.get_attribute("data-card")): int(item.locator(".ygo-qty").inner_text().rstrip("x"))
              for item in main.locator(".ygo-item").all()}
    total = sum(counts.values())
    assert panel.locator("[data-hand-status]").inner_text() == f"5 in hand · {total - 5} left"
    starters = panel.locator("[data-starter]")
    clear = panel.get_by_role("button", name="Clear picks")
    assert not clear.is_visible()
    options = starters.evaluate_all("els => els.map(e => +e.dataset.starter)")
    assert set(options) == set(counts) and len(options) == len(counts)
    box = starters.first.bounding_box()
    assert box["width"] >= 44 and box["height"] >= 44, box
    assert "Tap the cards" in panel.locator("[data-odds]").inner_text()
    # Verify exact hypergeometric formula for one card, then for either of two, using independent integer combinations.
    copies = 0
    for button, id in ((starters.first, options[0]), (starters.last, options[-1])):
        if mobile:
            button.tap()
        else:
            button.focus()
            page.keyboard.press("Space")
        assert button.get_attribute("aria-pressed") == "true"
        copies += counts[id]
        text = panel.locator("[data-odds]").inner_text()
        for draws in (5, 6):
            actual = float(re.search(rf"([0-9.]+)% in {draws} cards", text).group(1))
            expected = 100 * (1 - comb(total-copies,draws) / comb(total,draws)) if total-copies >= draws else 100
            assert abs(actual - expected) <= .051, (id, actual, expected)
    assert "any of these 2 cards" in text
    picked = {options[0], options[-1]}
    def marked_right():
        marks = hand.evaluate_all("els => els.map(e => [+e.dataset.card, e.classList.contains('starter')])")
        return all(on == (id in picked) for id, on in marks)
    assert marked_right()
    previous = panel.locator("[data-odds]").inner_text()
    panel.get_by_role("button", name="Draw a card").click()
    assert hand.count() == 6
    assert panel.locator("[data-hand-status]").inner_text() == f"6 in hand · {total - 6} left"
    # Deal a fresh six-card hand directly (the sixth card on the second turn).
    six = panel.get_by_role("button", name="Deal 6 cards")
    if mobile:
        six.tap()
    else:
        six.focus()
        page.keyboard.press("Enter")
    assert hand.count() == 6 and panel.locator("[data-odds]").inner_text() == previous
    assert panel.locator("[data-hand-status]").inner_text() == f"6 in hand · {total - 6} left"
    assert marked_right()
    six_ids = hand.evaluate_all("els => els.map(e => +e.dataset.card)")
    assert all(six_ids.count(id) <= counts[id] for id in six_ids)
    panel.get_by_role("button", name="Draw a card").click()
    assert hand.count() == 7
    assert hand.evaluate_all("els => els.map(e => +e.dataset.card)")[:6] == six_ids
    five = panel.get_by_role("button", name="Deal 5 cards")
    if mobile:
        five.tap()
    else:
        five.focus()
        page.keyboard.press("Space")
    assert hand.count() == 5 and panel.locator("[data-odds]").inner_text() == previous
    assert marked_right()
    assert all(int(id) in counts for id in hand.evaluate_all("els => els.map(e => e.dataset.card)"))
    fits(page, "Opening hand and odds")
    if mobile:
        starters.last.tap()
    else:
        starters.last.focus()
        page.keyboard.press("Space")
    assert starters.last.get_attribute("aria-pressed") == "false"
    assert "any of these" not in panel.locator("[data-odds]").inner_text()
    assert clear.is_visible()
    if mobile:
        clear.tap()
    else:
        clear.focus()
        page.keyboard.press("Enter")
    assert not clear.is_visible()
    assert panel.locator('[data-starter][aria-pressed="true"]').count() == 0
    assert hand.locator(".starter").count() == 0
    assert "Tap the cards" in panel.locator("[data-odds]").inner_text()
    assert starters.first.evaluate("(el) => el === document.activeElement")


def check_ydk(page, url, mobile=False):
    aliases = CARD_DATA["aliases"]
    def valid(deck):
        parts = deck[8:]
        return parts[0] and all(
            int(code) in CARD_BY_ID or aliases.get(str(code)) in CARD_BY_ID
            for raw in parts for code in raw[::2]
        )
    deck = next(d for d in DECK_DATA["decks"] if valid(d)
                and any(str(code) in aliases for raw in d[8:] for code in raw[::2]))
    page.goto(url + f"#deck/{deck[0]}")
    button = page.get_by_role("button", name="Download .ydk", exact=True)
    button.wait_for()
    assert button.is_enabled()
    check_hand_panel(page, mobile)
    expected = ["#created by Deck Lab"]
    for label, raw in zip(("#main", "#extra", "!side"), deck[8:]):
        expected.append(label)
        for code, qty in zip(raw[::2], raw[1::2]):
            expected.extend([str(code)] * qty)
    # Inspect the actual Blob at the entry point to guard against Safari's .txt suffix.
    page.evaluate("""() => {
        const create = URL.createObjectURL.bind(URL);
        window.__ydkDownload = null;
        URL.createObjectURL = blob => {
            window.__ydkDownload = {type: blob.type, size: blob.size};
            return create(blob);
        };
    }""")
    with page.expect_download() as received:
        if mobile:
            button.tap()
        else:
            button.focus()
            page.keyboard.press("Enter")
    download = received.value
    assert re.fullmatch(r"deck-[a-z0-9-]+\.ydk", download.suggested_filename)
    expected_bytes = ("\n".join(expected) + "\n").encode("utf-8")
    assert download.path().read_bytes() == expected_bytes
    assert page.evaluate("window.__ydkDownload") == {
        "type": "application/octet-stream", "size": len(expected_bytes)
    }
    fits(page, "YDK deck detail")

    # Inject an unknown raw ID in the test response, never in checked-in data.
    bad = json.loads(json.dumps(DECK_DATA))
    affected = next(d for d in bad["decks"] if d[0] == deck[0])
    affected[8][0] = 0xffffffff
    pattern = "**/data/decks.json*"
    page.route(pattern, lambda route: route.fulfill(json=bad))
    page.reload()
    button.wait_for()
    assert button.is_disabled()
    assert "Unverified card ID" in page.locator("#ydk-note").inner_text()
    assert page.locator(".test-hand").count() == 0
    fits(page, "YDK unavailable")
    page.unroute(pattern)
    print(f"Verified original-code YDK download and fail-closed UI ({'phone' if mobile else 'desktop'})")


def check_deck_diff(page):
    panel = page.locator(".deck-diff")
    panel.locator("summary").focus()
    page.keyboard.press("Enter")
    choice = panel.get_by_label("Compare with")
    options = choice.locator("option").all_inner_texts()
    assert options and not any(text.startswith("100%") for text in options)
    assert "More in the" in panel.inner_text() and panel.locator(".ygo-item").count()
    before = panel.locator(".ygo-grid").all_inner_texts()
    if len(options) > 1:
        choice.select_option(str(len(options) - 1))
        assert panel.locator(".ygo-grid").all_inner_texts() != before
    fits(page, "deck differences")
    panel.locator("summary").click()


def check_own_deck(page, url, mobile=False):
    page.goto(url + "#home")
    page.get_by_role("link", name="Build or check a deck").click()
    box = page.get_by_label("Your deck")
    page.get_by_role("button", name="Try an example").click()
    verdicts = page.locator(".verdicts button")
    assert verdicts.count() == 3 and "TCG" in verdicts.first.inner_text()
    assert page.locator(".tile").first.inner_text().count("100% the same") == 1
    assert page.locator(".deck-section").count() >= 2
    fits(page, "check deck example")
    check_hand_panel(page, mobile)
    check_deck_diff(page)
    example = box.input_value()
    button = page.get_by_role("button", name="Download .ydk", exact=True)
    page.evaluate("""() => {
        const create = URL.createObjectURL.bind(URL);
        window.__ownDownload = null;
        URL.createObjectURL = blob => {
            window.__ownDownload = {type: blob.type, size: blob.size};
            return create(blob);
        };
    }""")
    def download(expected):
        assert button.is_visible() and button.is_enabled()
        with page.expect_download() as received:
            if mobile:
                button.tap()
            else:
                button.focus()
                page.keyboard.press("Enter")
        file = received.value
        assert file.suggested_filename == "deck-my-list.ydk"
        expected_bytes = expected.encode("utf-8")
        assert file.path().read_bytes() == expected_bytes
        assert page.evaluate("window.__ownDownload") == {
            "type": "application/octet-stream", "size": len(expected_bytes)
        }
        return expected_bytes
    download(example)
    # A complete, numeric import keeps artwork aliases in exact original order.
    alias, canonical = next((int(a), c) for a,c in CARD_DATA["aliases"].items()
                            if c in CARD_BY_ID and a.isdigit() and int(a) not in CARD_BY_ID)
    ash = next(c for c in CATALOG if c[1] == "Ash Blossom & Joyous Spring")
    fusion = next(c for c in CATALOG if c[2] == "Fusion Monster")
    def encoded(ids):
        return base64.b64encode(struct.pack("<" + "I"*len(ids), *ids)).decode("ascii")
    mixed = ("#created by Deck Lab\n#main\n" + f"{alias}\n{ash[0]}\n{canonical}\n{alias}\n"
             + "#extra\n" + f"{fusion[0]}\n!side\n{canonical}\n{alias}\n")
    box.fill("ydke://" + encoded([alias, ash[0], canonical, alias]) + "!" + encoded([fusion[0]])
             + "!" + encoded([canonical, alias]) + "!")
    raw = download(mixed)
    page.locator("#file").set_input_files({"name": "deck-my-list.ydk", "mimeType": "application/octet-stream", "buffer": raw})
    page.wait_for_function("(text) => document.getElementById('deck-text').value === text", arg=mixed)
    download(mixed)
    box.fill(f"2 {ash[1]}\nExtra Deck (1)\n{fusion[1]}\nSide Deck (1)\n{ash[1]}")
    download(f"#created by Deck Lab\n#main\n{ash[0]}\n{ash[0]}\n#extra\n{fusion[0]}\n!side\n{ash[0]}\n")
    box.fill("#extra\n" + str(fusion[0]))
    assert button.count() == 0
    box.fill("\n".join([f"99 {ash[1]}"] * 11))
    assert button.count() == 0
    assert "Invalid card quantity" in page.locator("#out").inner_text()
    # A malformed line cannot silently turn a partial deck into a complete match.
    box.fill(example + "\nnot a card")
    page.locator(".check-unread").wait_for()
    assert "not a card" in page.locator(".check-unread").inner_text()
    assert all("Not sure" in b for b in verdicts.all_inner_texts())
    assert page.locator(".tile").count() == 0
    assert page.locator(".test-hand").count() == 0
    assert button.count() == 0
    box.fill(example)
    assert "100% the same" in page.locator(".tile").first.inner_text()
    # A malformed link with one incomplete passcode cannot be parsed as a card.
    box.fill("ydke://AAAAAAE=!!!")
    assert "Part of the link" in page.locator(".check-unread").inner_text()
    assert page.locator(".deck-section").count() == 0
    assert button.count() == 0

    # Reject a large replacement rather than clearing or trimming the existing draft.
    box.fill(example)
    box.fill(example + "\n" + "x" * 20000)
    assert "Deck text is too long" in page.locator("#file-note").inner_text()
    assert box.input_value() == example and verdicts.count() == 3
    assert page.evaluate("localStorage.getItem('decklab-deck')") == example
    download(example)
    # A fresh tab can still load the unchanged draft from storage.
    other = page.context.new_page()
    other.goto(url + "#check")
    other.get_by_label("Your deck").wait_for()
    assert other.get_by_label("Your deck").input_value() == example
    other.close()
    page.get_by_role("button", name="Clear").click()
    assert box.input_value() == ""
    # A file, with a card over its limit, one unknown line and text that must stay text.
    ash = next(c for c in CATALOG if c[1] == "Ash Blossom & Joyous Spring")
    page.locator("#file").set_input_files({"name": "mine.txt", "mimeType": "text/plain",
        "buffer": f"4 {ash[1]}\n1 <img src=x onerror=alert(1)>".encode()})
    page.locator(".check-unread").wait_for()
    assert "<img src=x" in page.locator(".check-unread").inner_text()
    assert "4 copies, limit 3" in page.locator(".check-problems").inner_text()
    verdicts.nth(2).click()
    assert verdicts.nth(2).get_attribute("aria-pressed") == "true"
    assert page.evaluate("document.activeElement.dataset.fmt") == "Genesys"
    # The deck is still there after looking at a card.
    page.locator(".check-problems a").first.click()
    page.locator(".card-page").wait_for()
    page.get_by_role("link", name="Your deck").click()
    assert ash[1] in box.input_value()
    page.get_by_role("button", name="Clear").click()
    assert box.input_value() == "" and page.locator(".verdicts").count() == 0
    fits(page, "check deck empty")
    print(f"Verified checking a pasted or opened deck ({'phone' if mobile else 'desktop'})")


def check_fix_deck(page, url, mobile=False):
    page.goto(url + "#check")
    ash = next(c for c in CATALOG if c[1] == "Ash Blossom & Joyous Spring")
    fusion = next(c for c in CATALOG if c[2] == "Fusion Monster" and "Token" not in c[1])
    banned = next(c for c in CATALOG if FORMAT_VALUES["TCG"].get(c[0]) == 0 and "Spell" in c[2])
    text, note = page.locator("#deck-text"), page.locator("#file-note")
    start = "\n".join(["#main", *[str(ash[0])] * 4, str(fusion[0]), str(banned[0]), "#extra", "!side", str(ash[0])])
    text.fill(start)
    page.locator('[data-fmt="TCG"]').click()
    # Too few cards has no button; each card with a problem has one.
    rows = page.locator(".check-problems li")
    assert rows.count() == 4 and page.locator("[data-fix]").count() == 3
    fits(page, "deck fixes")
    page.get_by_role("button", name=f"Move {fusion[1]} to the Extra Deck", exact=True).click()
    assert note.inner_text() == f"Moved {fusion[1]} to the Extra Deck."
    assert page.evaluate("document.activeElement.dataset.fix") is not None
    page.get_by_role("button", name=f"Remove 2 {ash[1]}", exact=True).press("Enter")
    page.get_by_role("button", name=f"Remove 1 {banned[1]}", exact=True).press("Enter")
    assert page.evaluate("document.activeElement.id") == "undo"
    assert rows.count() == 1 and "Main Deck has 3 cards" in rows.inner_text()
    built = "\n".join(["#created by Deck Lab", "#main", *[str(ash[0])] * 3, "#extra", str(fusion[0]), "!side", ""])
    assert text.input_value() == built and page.evaluate("localStorage.getItem('decklab-deck')") == built
    for _ in range(3):
        page.locator("#undo").click()
    assert text.input_value() == start
    # A deck that can't be fully read would lose cards, so it can't be fixed here.
    text.fill(start + "\nnot a card")
    assert page.locator("[data-fix]").count() == 0
    page.get_by_role("button", name="Clear").click()
    print(f"Verified one-click deck fixes ({'phone' if mobile else 'desktop'})")


def check_edit_deck(page, url, mobile=False):
    page.goto(url + "#check")
    ash = next(c for c in CATALOG if c[1] == "Ash Blossom & Joyous Spring")
    fusion = next(c for c in CATALOG if c[2] == "Fusion Monster" and "Token" not in c[1])
    text = page.locator("#deck-text")
    name = page.get_by_label("Add a card")
    # Build from nothing.
    page.get_by_role("button", name="Build a deck").click()
    assert page.evaluate("document.activeElement.id") == "add-name" and not text.is_visible()
    name.fill("no such card at all")
    assert page.locator("#add-note").inner_text() == "No matches."
    name.fill(ash[1])
    add = page.get_by_role("button", name=f"Add {ash[1]}", exact=True)
    add.focus()
    for n in (1, 2, 3):
        page.keyboard.press("Enter")
        assert f"{n} of 3 in the deck" in page.locator("#add-note").inner_text()
    assert add.is_disabled() and page.evaluate("document.activeElement.id") == "add-name"
    more, less = (page.locator(f'[data-edit="main-{ash[0]}-{way}"]') for way in ("more", "less"))
    assert more.is_disabled()
    less.click()
    assert page.evaluate("document.activeElement.dataset.edit") == f"main-{ash[0]}-less"
    page.get_by_role("button", name="Side", exact=True).click()
    add.click()
    page.get_by_role("button", name="Main / Extra").click()
    name.fill(fusion[1])
    page.get_by_role("button", name=f"Add {fusion[1]}", exact=True).click()
    built = f"#created by Deck Lab\n#main\n{ash[0]}\n{ash[0]}\n#extra\n{fusion[0]}\n!side\n{ash[0]}\n"
    assert text.input_value() == built
    assert "Main Deck has 2 cards" in page.locator(".check-problems").inner_text()
    fits(page, "deck editing")
    # A new tab still has it.
    other = page.context.new_page()
    other.goto(url + "#check")
    other.locator(".deck-section").first.wait_for()
    assert other.locator("#deck-text").input_value() == built
    other.close()
    for _ in range(2):
        less.click()
    assert less.count() == 0
    page.get_by_role("button", name="Clear").click()
    assert page.locator(".deck-section").count() == 0 and page.locator(".check-problems").count() == 0
    page.get_by_role("button", name="Done editing").click()
    assert text.is_visible()
    # A line that can't be read would be lost, so there is nothing to edit until it's fixed.
    text.fill(ash[1] + "\nnot a card")
    assert not page.locator("#edit").is_visible()
    # Compact input can expand beyond the text limit when edited as YDK.
    compact = "\n".join([f"99 {ash[1]}"] * 30)
    text.fill(compact)
    page.get_by_role("button", name="Edit cards").click()
    name.fill(fusion[1])
    page.get_by_role("button", name=f"Add {fusion[1]}", exact=True).click()
    assert "Deck text is too long" in page.locator("#add-note").inner_text()
    assert text.input_value() == compact
    assert page.evaluate("localStorage.getItem('decklab-deck')") == compact
    page.locator(f'[data-edit="main-{ash[0]}-less"]').click()
    assert "Deck text is too long" in page.locator("#file-note").inner_text()
    assert text.input_value() == compact
    page.get_by_role("button", name="Done editing").click()
    # Copy a tournament deck; the deck already there is only replaced after asking.
    text.fill(ash[1])
    page.locator("#edit").wait_for()
    page.get_by_role("button", name="Clear").click()
    page.get_by_role("button", name="Try an example").click()
    page.locator(".tile").last.click()
    page.once("dialog", lambda d: d.accept())
    page.get_by_role("button", name="Edit a copy").click()
    page.get_by_role("button", name="Done editing").wait_for()
    copied = text.input_value()
    second = page.locator(".deck-section").last.locator("[data-edit$=less]").last
    second.scroll_into_view_if_needed()
    before = second.bounding_box()["y"]
    plus = page.locator(".deck-section").last.locator("[data-edit$=more]").last
    if plus.is_enabled():
        plus.click()
        assert abs(second.bounding_box()["y"] - before) < 2, "the page must not jump"
        second.click()
        assert text.input_value() == copied
    second.click()
    mine = text.input_value()
    assert mine != copied
    page.go_back()
    page.once("dialog", lambda d: d.dismiss())
    page.get_by_role("button", name="Edit a copy").click()
    assert "#deck/" in page.url
    page.goto(url + "#check")
    assert text.input_value() == mine
    page.get_by_role("button", name="Clear").click()
    page.get_by_role("button", name="Done editing").click()
    print(f"Verified building and editing a deck ({'phone' if mobile else 'desktop'})")


def check_side_moves(page, url, mobile=False):
    page.goto(url + "#check")
    if page.get_by_role("button", name="Done editing").is_visible():
        page.get_by_role("button", name="Done editing").click()
    box = page.get_by_label("Your deck")
    alias, canonical = next((int(a), c) for a, c in CARD_DATA["aliases"].items()
                            if c in CARD_BY_ID and a.isdigit() and int(a) not in CARD_BY_ID
                            and CARD_BY_ID[c][2] == "Effect Monster")
    fusion = next(c for c in CATALOG if c[2] == "Fusion Monster")
    def ydk(main, extra, side):
        return "#created by Deck Lab\n#main\n" + "".join(f"{i}\n" for i in main) + "#extra\n" + "".join(f"{i}\n" for i in extra) + "!side\n" + "".join(f"{i}\n" for i in side)
    initial = ydk([canonical, alias], [fusion[0]], [canonical])
    box.fill(initial)
    page.get_by_role("button", name="Edit cards").click()
    def move(section, id, expected):
        button = page.locator(f'[data-move="{section}-{id}"]')
        assert button.is_enabled()
        if mobile:
            button.tap()
        else:
            button.focus()
            page.keyboard.press("Enter")
        assert box.input_value() == expected
        assert page.evaluate("localStorage.getItem('decklab-deck')") == expected
    # Three total copies are already in the deck; moving is still possible.
    assert page.locator(f'[data-edit="main-{canonical}-more"]').is_disabled()
    sided = ydk([canonical], [fusion[0]], [canonical, alias])
    move("main", canonical, sided)
    assert page.evaluate("document.activeElement.dataset.move") == f"main-{canonical}"
    assert page.locator(f'[data-edit="side-{canonical}-more"]').is_disabled()
    # The moved art code survived and can be moved back.
    move("side", canonical, initial)
    extra_sided = ydk([canonical, alias], [], [canonical, fusion[0]])
    move("extra", fusion[0], extra_sided)
    assert "Extra" in page.locator(f'[data-move="side-{fusion[0]}"]').inner_text()
    move("side", fusion[0], initial)
    page.get_by_role("button", name="Undo", exact=True).click()
    assert box.input_value() == extra_sided
    page.get_by_role("button", name="Undo", exact=True).click()
    assert box.input_value() == initial
    fits(page, "side deck moves")
    page.get_by_role("button", name="Done editing").click()
    # Unknown data stays uneditable, and overlong expansion leaves the draft in place.
    compact = "\n".join([f"99 {CARD_BY_ID[canonical][1]}"] * 30)
    box.fill(compact)
    page.get_by_role("button", name="Edit cards").click()
    page.locator(f'[data-move="main-{canonical}"]').click()
    assert "Deck text is too long" in page.locator("#file-note").inner_text()
    assert box.input_value() == compact
    assert page.evaluate("localStorage.getItem('decklab-deck')") == compact
    page.get_by_role("button", name="Clear").click()
    page.get_by_role("button", name="Done editing").click()
    print(f"Verified moving cards to/from Side Deck ({'phone' if mobile else 'desktop'})")


def check_suggestions(page, url, mobile=False):
    page.goto(url + "#check")
    page.get_by_role("button", name="Build a deck").click()
    name, title, tiles = page.get_by_label("Add a card"), page.locator("#add-title"), page.locator("#add-found [data-add]")
    for i, card in enumerate(("Snake-Eye Ash", "Snake-Eyes Poplar", "Ash Blossom & Joyous Spring")):
        assert not title.is_visible(), f"{i} cards are too few"
        name.fill(card)
        assert not title.is_visible()
        page.get_by_role("button", name=f"Add {card}", exact=True).click()
        name.fill("")
    title.wait_for()
    for fmt in ("OCG", "TCG"):
        page.locator(f'.verdicts [data-fmt="{fmt}"]').click()
        ids = [int(x) for x in tiles.evaluate_all("all => all.map(b => b.dataset.add)")]
        # OCG decks may not play this theme, and then nothing is suggested.
        assert (fmt == "OCG" or ids) and len(ids) <= 8
        assert all(FORMAT_VALUES[fmt].get(i) != 0 for i in ids), f"forbidden cards are never suggested in {fmt}"
    fits(page, "suggested cards")
    # Adding one puts it in the deck, and the keyboard moves on to the next.
    tiles.first.focus()
    page.keyboard.press("Enter")
    assert page.locator(f'[data-edit$="-{ids[0]}-less"]').count() == 1
    assert ids[0] not in [int(x) for x in tiles.evaluate_all("all => all.map(b => b.dataset.add)")]
    assert page.evaluate("'add' in document.activeElement.dataset")
    page.get_by_role("button", name="Clear").click()
    page.get_by_role("button", name="Done editing").click()
    print(f"Verified suggested cards ({'phone' if mobile else 'desktop'})")


def check_deck_undo(page, url, mobile=False):
    page.goto(url + "#check")
    box = page.get_by_label("Your deck")
    if page.get_by_role("button", name="Done editing").is_visible():
        page.get_by_role("button", name="Done editing").click()
    alias, canonical = next((int(a), c) for a, c in CARD_DATA["aliases"].items()
                            if c in CARD_BY_ID and a.isdigit() and int(a) not in CARD_BY_ID
                            and "Monster" in CARD_BY_ID[c][2])
    ash = next(c for c in CATALOG if c[1] == "Ash Blossom & Joyous Spring")
    original = f"#created by player\n#main\n{alias}\n#extra\n!side\n{alias}\n"
    box.fill(original)
    undo = page.get_by_role("button", name="Undo", exact=True)
    redo = page.get_by_role("button", name="Redo", exact=True)
    assert not undo.is_visible() and not redo.is_visible()
    page.get_by_role("button", name="Edit cards").click()
    page.get_by_label("Add a card").fill(ash[1])
    page.get_by_role("button", name=f"Add {ash[1]}", exact=True).click()
    added = box.input_value()
    assert added != original
    page.get_by_role("button", name="Clear").click()
    assert box.input_value() == ""
    if mobile:
        undo.tap()
    else:
        undo.focus()
        page.keyboard.press("Enter")
    assert box.input_value() == added
    undo.click()
    assert box.input_value() == original and not undo.is_visible() and redo.is_visible()
    assert redo.evaluate("(el) => el === document.activeElement")
    # Undo twice and redo twice restores the exact edited list and the clear.
    if mobile:
        redo.tap()
    else:
        redo.focus()
        page.keyboard.press("Enter")
    assert box.input_value() == added
    redo.click()
    assert box.input_value() == "" and not redo.is_visible()
    assert undo.evaluate("(el) => el === document.activeElement")
    undo.click()
    undo.click()
    assert box.input_value() == original and redo.is_visible()
    # A different card edit replaces the abandoned future, not the older undo step.
    page.get_by_role("button", name=f"Add {ash[1]}", exact=True).click()
    assert box.input_value() == added and not redo.is_visible()
    undo.click()
    assert box.input_value() == original
    page.get_by_role("button", name="Done editing").click()
    assert box.is_visible()
    # Rejected files do not discard the saved deck, even if bytes fit but text does not.
    for length in (20001, 80001):
        page.locator("#file").set_input_files({
            "name": "large.ydk", "mimeType": "text/plain", "buffer": b"x" * length})
        page.locator("#file-note").wait_for()
        assert "unchanged" in page.locator("#file-note").inner_text()
        assert box.input_value() == original and not undo.is_visible()
        assert page.evaluate("localStorage.getItem('decklab-deck')") == original
    replacement = str(ash[0])
    page.locator("#file").set_input_files({
        "name": "mine.ydk", "mimeType": "text/plain", "buffer": replacement.encode()})
    page.wait_for_function("(value) => document.getElementById('deck-text').value === value", arg=replacement)
    assert not page.locator("#file-note").is_visible()
    box.fill("x" * 20001)
    assert box.input_value() == replacement and undo.is_visible() and not redo.is_visible()
    assert "unchanged" in page.locator("#file-note").inner_text()
    undo.click()
    assert box.input_value() == original
    assert page.evaluate("localStorage.getItem('decklab-deck')") == original
    redo.click()
    assert box.input_value() == replacement
    assert page.evaluate("localStorage.getItem('decklab-deck')") == replacement
    # A recognized card plus an unknown line is retained exactly; redo doesn't invent an export.
    malformed = replacement + "\nnot a card in the catalog"
    page.locator("#file").set_input_files({
        "name": "broken.ydk", "mimeType": "text/plain", "buffer": malformed.encode()})
    page.wait_for_function("(value) => document.getElementById('deck-text').value === value", arg=malformed)
    assert not page.locator("#own-ydk").is_visible()
    undo.click()
    assert box.input_value() == replacement
    redo.click()
    assert box.input_value() == malformed and not page.locator("#own-ydk").is_visible()
    undo.click()
    assert box.input_value() == replacement and redo.is_visible()
    assert page.evaluate("localStorage.getItem('decklab-deck')") == replacement
    # Typing takes precedence over both old undo and redo snapshots.
    box.fill(ash[1])
    assert not undo.is_visible() and not redo.is_visible()
    page.get_by_role("button", name="Clear").click()
    page.get_by_role("button", name="Try an example").click()
    example = box.input_value()
    page.locator(".tile").last.click()
    page.once("dialog", lambda d: d.accept())
    page.get_by_role("button", name="Edit a copy").click()
    undo.wait_for()
    undo.click()
    assert box.input_value() == example and box.is_visible()
    fits(page, "undo deck changes")
    print(f"Verified undo, redo, safe imports and exact original artwork ({'phone' if mobile else 'desktop'})")


def check_card_to_deck(page, url, mobile=False):
    page.goto(url + "#check")
    box = page.get_by_label("Your deck")
    if page.get_by_role("button", name="Done editing").is_visible():
        page.get_by_role("button", name="Done editing").click()
    ash = next(c for c in CATALOG if c[1] == "Ash Blossom & Joyous Spring")
    extra = next(c for c in CATALOG if c[1] == "S:P Little Knight")
    alias, canonical = next((int(a), c) for a, c in CARD_DATA["aliases"].items()
                            if c in CARD_BY_ID and a.isdigit() and int(a) not in CARD_BY_ID
                            and "Monster" in CARD_BY_ID[c][2] and c not in (ash[0], extra[0]))
    original = f"#created by player\n#main\n{alias}\n#extra\n!side\n"
    box.fill(original)
    page.goto(url + f"#card/{ash[0]}")
    main = page.get_by_role("button", name="Add to Main Deck")
    side = page.get_by_role("button", name="Add to Side Deck")
    note = page.locator("#card-deck-note")
    main.wait_for()
    assert note.inner_text() == "0 of 3 in your deck"
    if mobile:
        main.tap()
    else:
        main.focus()
        page.keyboard.press("Enter")
    assert note.inner_text() == "Added · 1 of 3 in your deck"
    side.click()
    side.click()
    assert main.is_disabled() and side.is_disabled()
    assert note.inner_text() == "Added · 3 of 3 in your deck"
    assert page.locator("#open-my-deck").evaluate("(a) => a === document.activeElement")
    fits(page, "add from card page")
    page.goto(url + f"#card/{extra[0]}")
    page.get_by_role("button", name="Add to Extra Deck").click()
    page.get_by_role("link", name="Deck builder →").click()
    undo = page.get_by_role("button", name="Undo", exact=True)
    undo.wait_for()
    raw = box.input_value()
    assert f"#main\n{alias}\n{ash[0]}\n#extra\n{extra[0]}\n!side\n{ash[0]}\n{ash[0]}\n" in raw
    assert page.evaluate("localStorage.getItem('decklab-deck')") == raw
    for _ in range(4):
        undo.click()
    assert box.input_value() == original and not undo.is_visible()
    # Invalid text remains untouched rather than silently losing unrecognized rows.
    box.fill("not a known card")
    page.goto(url + f"#card/{ash[0]}")
    main.wait_for()
    assert main.is_disabled() and side.is_disabled()
    assert "Fix unrecognized" in note.inner_text()
    assert page.evaluate("localStorage.getItem('decklab-deck')") == "not a known card"
    page.get_by_role("link", name="Deck builder →").click()
    box.wait_for()
    assert box.input_value() == "not a known card"
    box.fill("")
    print(f"Verified card-to-deck additions and undo ({'phone' if mobile else 'desktop'})")


def check_share(page, url, mobile=False):
    page.goto(url + "#check")
    box = page.get_by_label("Your deck")
    page.evaluate("Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async t => { window.copiedText = t; } } })")
    share = page.locator("#share")
    assert not share.is_visible(), "an empty deck has no link"
    page.get_by_role("button", name="Try an example").click()
    original = box.input_value()
    page.locator('.verdicts [data-fmt="OCG"]').click()
    share.click()
    page.get_by_role("button", name="Copied").wait_for()
    link = page.evaluate("copiedText")
    assert re.fullmatch(re.escape(url) + r"#check/OCG/[\w.-]+", link), link
    # The friend already has a deck of their own. Looking must not touch it.
    mine = "3 Ash Blossom & Joyous Spring"
    box.fill(mine)
    page.goto(link)
    page.get_by_role("heading", name="Shared deck").wait_for()
    assert page.title().startswith("Shared deck")
    assert page.locator('.verdicts [data-fmt="OCG"]').get_attribute("aria-pressed") == "true"
    shown = page.locator("#view .links button:visible").all_inner_texts()
    assert shown == ["Edit a copy", "Copy link", "Download .ydk", "Print list"], shown
    assert not box.is_visible() and page.locator(".deck-section").count() >= 1
    fits(page, "shared deck")
    with page.expect_download() as received:
        page.get_by_role("button", name="Download .ydk", exact=True).click()
    assert received.value.suggested_filename == "deck-my-list.ydk"
    assert received.value.path().read_bytes() == original.encode("utf-8")
    assert page.evaluate("localStorage.getItem('decklab-deck')") == mine
    meta = page.evaluate("localStorage.getItem('decklab-draft-meta')")
    page.locator('.verdicts [data-fmt="Genesys"]').click()
    assert page.evaluate("localStorage.getItem('decklab-draft-meta')") == meta
    page.locator('.verdicts [data-fmt="OCG"]').click()
    page.once("dialog", lambda d: d.dismiss())
    page.get_by_role("button", name="Edit a copy").click()
    assert page.evaluate("localStorage.getItem('decklab-deck')") == mine
    page.once("dialog", lambda d: d.accept())
    page.get_by_role("button", name="Edit a copy").focus()
    page.keyboard.press("Enter")
    page.get_by_role("button", name="Done editing").click()
    assert box.input_value() == original
    page.get_by_role("button", name="Undo", exact=True).click()
    assert box.input_value() == mine
    # Known cards alone do not make a whole deck. A hand-crafted side-only
    # or oversized shared deck must not offer Edit a copy and overwrite mine.
    ash = next(c for c in CATALOG if c[1] == "Ash Blossom & Joyous Spring")
    encode = lambda data: base64.urlsafe_b64encode(data).decode().rstrip("=")
    code = struct.pack("<I", ash[0])
    for bad in ("broken", ".." + encode(code), encode(code * 1001) + "..", encode(code + b"x") + ".."):
        page.goto(url + "#check/TCG/" + bad)
        page.get_by_role("heading", name="This deck link doesn't work").wait_for()
        assert page.get_by_role("button", name="Edit a copy").count() == 0
        assert page.evaluate("localStorage.getItem('decklab-deck')") == mine
        page.get_by_role("link", name="Go to Build or check a deck").click()
        box.wait_for()
        assert box.input_value() == mine
    box.fill("")
    print(f"Verified shared deck links ({'phone' if mobile else 'desktop'})")


def check_paper_list(page, url, mobile=False):
    page.goto(url + "#check")
    page.evaluate("() => { window.printed = 0; window.print = () => { printed++; dispatchEvent(new Event('beforeprint')); }; }")
    box, button, paper = page.get_by_label("Your deck"), page.get_by_role("button", name="Print list"), page.locator("#paper")
    assert not button.is_visible(), "an empty deck has no list"
    page.get_by_role("button", name="Try an example").click()
    button.focus()
    page.keyboard.press("Enter")
    assert page.evaluate("printed") == 1 and not paper.is_visible(), "the list is only for paper"
    page.emulate_media(media="print")
    assert paper.is_visible() and not page.locator("#view").is_visible()
    totals = [int(n) for n in paper.locator("h2 b").all_inner_texts()]
    assert sum(totals) == sum(int(re.search(r"(\d+) card", h).group(1)) for h in page.locator(".deck-section h3").all_text_contents())
    assert paper.locator(".blanks span").all_inner_texts() == ["Name", "Event", "Date"]
    page.emulate_media(media="screen")
    page.get_by_role("button", name="Save", exact=True).click()
    page.get_by_label("Deck name").fill("Paper test")
    page.keyboard.press("Enter")
    button.click()
    assert paper.locator("h1").text_content() == "Paper test"
    page.evaluate("localStorage.removeItem('decklab-decks')")
    # A tournament deck names its player and event. Other pages print as they look.
    deck = DECK_DATA["decks"][0]
    page.evaluate(f"location.hash = '#deck/{deck[0]}'")
    page.locator("#print").click()
    assert DECK_DATA["events"][deck[1]][0] in paper.text_content() and not paper.locator(".blanks").count()
    fits(page, "deck with print button")
    page.evaluate("location.hash = '#events'")
    page.locator(".tiles .tile").first.wait_for()
    page.evaluate("print()")
    page.emulate_media(media="print")
    assert page.locator("#view").is_visible() and not paper.is_visible()
    page.emulate_media(media="screen")
    page.goto(url + "#check")
    box.fill("")
    print(f"Verified printed deck list ({'phone' if mobile else 'desktop'})")


def check_my_decks(page, url, mobile=False):
    page.goto(url + "#check")
    box, save, name = page.get_by_label("Your deck"), page.locator("#save"), page.get_by_label("Deck name")
    stored = lambda: json.loads(page.evaluate("localStorage.getItem('decklab-decks')") or "[]")
    assert not save.is_visible() and not page.locator("#my-decks").is_visible()
    page.get_by_role("button", name="Try an example").click()
    example = box.input_value()
    page.locator('.verdicts [data-fmt="TCG"]').click()
    save.click()
    assert name.input_value() and page.evaluate("document.activeElement.id") == "save-name"
    name.fill("<b>Main</b> & more")
    page.keyboard.press("Enter")
    assert save.inner_text() == "Saved" and save.is_disabled() and not name.is_visible()
    assert stored() == [{"name": "<b>Main</b> & more", "q": example, "fmt": "TCG"}]
    def download_named(filename, expected):
        button = page.get_by_role("button", name="Download .ydk", exact=True)
        with page.expect_download() as received:
            if mobile:
                button.tap()
            else:
                button.focus()
                page.keyboard.press("Enter")
        assert received.value.suggested_filename == filename
        assert received.value.path().read_bytes() == expected.encode("utf-8")
    # Saving a name is enough; no redraw or reload should be required.
    download_named("deck-b-main-b-more.ydk", example)
    # A saved deck can be swapped without a question. An unsaved one can't.
    page.get_by_role("button", name="Clear").click()
    second = "3 Ash Blossom & Joyous Spring"
    box.fill(second)
    page.locator('.verdicts [data-fmt="OCG"]').click()
    # The initial empty-draft route may already have opened My decks.
    if not page.locator("#my-decks").evaluate("(details) => details.open"):
        page.locator("#my-decks summary").click()
    page.once("dialog", lambda d: d.dismiss())
    page.locator("#my-decks .tile").click()
    assert box.input_value() == second
    save.click()
    assert name.input_value() == "My deck"
    name.fill("Ash")
    page.get_by_role("button", name="Save deck").click()
    page.get_by_role("button", name="Clear").click()
    page.reload()
    page.locator("#my-decks .tile").first.wait_for()
    assert page.locator("#my-decks .tile b").all_inner_texts() == ["Ash", "<b>Main</b> & more"]
    assert re.search(r"OCG · \d problems?", page.locator("#my-decks .tile").first.inner_text())
    fits(page, "my decks")
    page.locator("#my-decks .tile").first.focus()
    page.keyboard.press("Enter")
    assert box.input_value() == second and save.is_disabled()
    assert page.locator('.verdicts [data-fmt="OCG"]').get_attribute("aria-pressed") == "true"
    ash = next(c for c in CATALOG if c[1] == "Ash Blossom & Joyous Spring")
    download_named("deck-ash.ydk", "#created by Deck Lab\n#main\n" + f"{ash[0]}\n" * 3 + "#extra\n!side\n")
    # Saving again under its name replaces it.
    box.fill("2 Ash Blossom & Joyous Spring")
    save.click()
    assert name.input_value() == "Ash"
    page.get_by_role("button", name="Replace", exact=True).click()
    assert [d["q"] for d in stored()] == ["2 Ash Blossom & Joyous Spring", example]
    page.locator("#my-decks summary").click()
    page.once("dialog", lambda d: d.dismiss())
    page.get_by_role("button", name="Delete Ash").click()
    assert len(stored()) == 2
    for label in ("Delete Ash", "Delete <b>Main</b> & more"):
        page.once("dialog", lambda d: d.accept())
        page.get_by_role("button", name=label).click()
    assert stored() == [] and not page.locator("#my-decks").is_visible()
    assert box.input_value() == "2 Ash Blossom & Joyous Spring", "deleting a saved copy leaves the open deck"
    # Storage that refuses says so.
    page.evaluate("() => { Storage.prototype.setItem = () => { throw Error('full'); }; }")
    save.click()
    page.get_by_role("button", name="Save deck").click()
    assert "couldn't save" in page.locator("#file-note").inner_text() and name.is_visible()
    page.reload()
    box.wait_for()
    box.fill("")
    print(f"Verified saved decks ({'phone' if mobile else 'desktop'})")




def check_saved_download(page, url, mobile=False):
    # Exact original artwork IDs, counts and all sections without opening a saved list.
    alias, canonical = next((int(a), c) for a, c in CARD_DATA["aliases"].items()
                            if c in CARD_BY_ID and a.isdigit() and int(a) not in CARD_BY_ID)
    fusion = next(c[0] for c in CATALOG if c[2] == "Fusion Monster")
    ash = next(c[0] for c in CATALOG if c[1] == "Ash Blossom & Joyous Spring")
    original = f"#created by Deck Lab\n#main\n{alias}\n{ash}\n{canonical}\n{alias}\n#extra\n{fusion}\n!side\n{canonical}\n{alias}\n"
    name = "<b>Saved</b> / test"
    saved = [{"name": name, "q": original, "fmt": "OCG"},
             {"name": "Incomplete", "q": original + "unknown card", "fmt": "TCG"}]
    page.goto(url + "#check")
    box = page.get_by_label("Your deck")
    box.wait_for()
    page.evaluate("(saved) => localStorage.setItem('decklab-decks', JSON.stringify(saved))", saved)
    page.reload()
    box.wait_for()
    draft = "2 Ash Blossom & Joyous Spring"
    box.fill(draft)
    page.locator('.verdicts [data-fmt="Genesys"]').click()
    mine = page.locator("#my-decks")
    if not mine.evaluate("(el) => el.open"):
        mine.locator("summary").click()
    button = page.get_by_role("button", name=f"Download {name} .ydk", exact=True)
    assert button.is_visible()
    assert not page.get_by_role("button", name="Download Incomplete .ydk").count()
    before = page.evaluate("Object.fromEntries(Object.entries(localStorage))")
    page.evaluate("""() => {
        const create = URL.createObjectURL.bind(URL);
        window.__savedDownload = null;
        URL.createObjectURL = blob => {
            window.__savedDownload = {type: blob.type, size: blob.size};
            return create(blob);
        };
    }""")
    with page.expect_download() as received:
        if mobile:
            assert button.bounding_box()["width"] >= 44 and button.bounding_box()["height"] >= 44
            button.tap()
        else:
            button.focus()
            page.keyboard.press("Enter")
    file = received.value
    expected = original.encode("utf-8")
    assert file.suggested_filename == "deck-b-saved-b-test.ydk"
    assert file.path().read_bytes() == expected
    assert page.evaluate("window.__savedDownload") == {"type": "application/octet-stream", "size": len(expected)}
    assert box.input_value() == draft and mine.evaluate("(el) => el.open")
    assert page.locator('.verdicts [data-fmt="Genesys"]').get_attribute("aria-pressed") == "true"
    assert page.evaluate("Object.fromEntries(Object.entries(localStorage))") == before
    assert not page.locator("#undo").is_visible()
    fits(page, "direct saved deck download")

    # Another tab can change the saved list before a click; revalidate instead
    # of exporting stale or unverified bytes.
    saved[0]["q"] += "unknown card"
    page.evaluate("""(saved) => {
        localStorage.setItem('decklab-decks', JSON.stringify(saved));
        window.__savedDownload = null;
    }""", saved)
    button.click()
    assert page.evaluate("window.__savedDownload") is None
    assert not button.count()
    assert box.input_value() == draft
    page.evaluate("localStorage.removeItem('decklab-decks')")
    page.reload()
    box.wait_for()
    box.fill("")
    print(f"Verified direct saved deck download, untouched draft, invalid list ({'phone' if mobile else 'desktop'})")


def check_follow(page, url, mobile=False):
    page.goto(url)
    page.locator(".tile").first.wait_for()
    following = page.get_by_role("heading", name="Following", exact=True)
    assert following.count() == 0
    page.locator("a.tile.type").first.click()
    button = page.locator("#follow")
    assert button.inner_text() == "☆ Follow"
    name = page.locator(".sample-top h2").inner_text()
    button.click()
    assert button.inner_text() == "★ Following"
    # Pretend the visitor last looked before any list was added.
    page.evaluate('''() => localStorage.setItem('decklab-follows', JSON.stringify(JSON.parse(localStorage.getItem('decklab-follows')).map(f => ({...f, seen: 0}))))''')
    page.goto(url + "#home")
    page.reload()
    following.wait_for()
    tile = page.locator(".tile").first
    assert name in tile.inner_text() and " new" in tile.locator(".fresh").inner_text()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    tile.focus()
    page.keyboard.press("Enter")
    button.wait_for()
    page.goto(url + "#home")
    following.wait_for()
    assert page.locator(".fresh").count() == 0
    page.locator(".tile").first.click()
    button.focus()
    page.keyboard.press("Enter")
    assert button.inner_text() == "☆ Follow"
    page.goto(url + "#home")
    page.locator(".tile").first.wait_for()
    assert following.count() == 0


def check_card_usage_format(page, url, mobile=False):
    cid = next(c[0] for c in CATALOG if c[1] == "Called by the Grave")
    aliases = CARD_DATA["aliases"]
    by_format = {fmt: [] for fmt in ("TCG", "OCG", "Genesys")}
    for d in DECK_DATA["decks"]:
        sections = {k: {aliases.get(str(code), code) for code in part[::2]}
                    for k, part in zip(("main", "extra", "side"), d[8:])}
        sections["all"] = set().union(*sections.values())
        by_format[DECK_DATA["events"][d[1]][2]].append((d, sections))
    open_screen(page, url, f"#card/{cid}", ".usage-formats")
    assert page.locator('[data-usage-fmt="TCG"]').get_attribute("aria-pressed") == "true"

    def activate(button):
        if mobile:
            button.tap()
        else:
            button.focus()
            page.keyboard.press("Enter")

    def check_usage(fmt, section="all"):
        ds = by_format[fmt]
        using = [(d, parts) for d, parts in ds if cid in parts[section]]
        counts = {k: sum(cid in parts[k] for _, parts in ds) for k in ("all", "main", "extra", "side")}
        keys = [k for k in ("main", "extra", "side") if counts[k]]
        buttons = page.locator("[data-usage-section]")
        if len(keys) > 1:
            assert [b.get_attribute("data-usage-section") for b in buttons.all()] == ["all", *keys]
            for k in ["all", *keys]:
                button = page.locator(f'[data-usage-section="{k}"]')
                assert button.inner_text() == f"{k.title()} {counts[k]:,}"
                assert button.get_attribute("aria-pressed") == str(k == section).lower()
        else:
            assert buttons.count() == 0
            assert page.locator(".usage-section-only").all_inner_texts() == ([keys[0].title() + " Deck"] if keys else [])
        if not using:
            assert page.locator("#usage-stat").inner_text() == f"No recorded {fmt} decks use this card."
            assert not page.locator("#partners .ygo-item, #usage-trend .by-month, #out .tile").count()
            return
        n = len(using)
        share = int(n / len(ds) * 100 + .5)
        suffix = "" if section == "all" else " · " + section.title()
        assert page.locator("#usage-stat").inner_text() == f"{share or '<1'}% of recorded {fmt} decks · {n:,} deck{'s' if n != 1 else ''}{suffix}"
        group_names = {d[3] for d, _ in using if d[3] != "Unknown"}
        links = page.locator("#out .tile")
        assert links.count() == min(12, len(group_names))
        assert all(link.get_attribute("href").startswith(f"#type/{fmt}/") for link in links.all())
        assert all(link.locator("b").inner_text() in group_names for link in links.all())
        all_counts = Counter(i for _, parts in ds for i in parts["all"])
        beside = Counter(i for _, parts in using for i in parts["all"] if i != cid)
        candidates = [(i, count, count / n, count / n - all_counts[i] / len(ds))
                      for i, count in beside.items() if count / n >= .25 and count / n - all_counts[i] / len(ds) >= .1]
        expected = sorted(sorted(candidates, key=lambda x: (-x[3], -x[1], x[0]))[:8],
                          key=lambda x: (-x[2], -x[3], x[0])) if n >= 5 else []
        related = page.locator("#partners .ygo-item")
        assert [int(item.get_attribute("data-card")) for item in related.all()] == [x[0] for x in expected]
        if expected:
            assert f"{n:,} {fmt} decks" in page.locator("#partners .usage-summary").inner_text()
        trend = page.locator("#usage-trend .by-month")
        if trend.count():
            assert f"recorded {fmt} decks" in trend.locator("figcaption").inner_text()
            latest = max(e[1] for e in DECK_DATA["events"])
            year, month = map(int, latest.split("-")[:2])
            months = [f"{(year * 12 + month - 1 - i) // 12:04d}-{(year * 12 + month - 1 - i) % 12 + 1:02d}" for i in range(5, -1, -1)]
            for row, month in zip(trend.locator("li").all(), months):
                monthly = [(d, parts) for d, parts in ds if DECK_DATA["events"][d[1]][1].startswith(month)]
                used = sum(cid in parts[section] for _, parts in monthly)
                expected_title = "Too few decks" if len(monthly) < 10 else f"{used} of {len(monthly):,} decks"
                assert row.get_attribute("title") == expected_title
        fits(page, "card usage format and section")

    def check_format(fmt):
        button = page.locator(f'[data-usage-fmt="{fmt}"]')
        activate(button)
        assert button.get_attribute("aria-pressed") == "true"
        assert page.locator(".usage-formats [aria-pressed=true]").count() == 1
        check_usage(fmt)

    check_format("OCG")
    for section in ("main", "side"):
        activate(page.locator(f'[data-usage-section="{section}"]'))
        check_usage("OCG", section)
        if not mobile:
            assert page.locator(f'[data-usage-section="{section}"]').evaluate("e => e === document.activeElement")
    # A related card opens by keyboard/touch, then Back retains format and section.
    related = page.locator("#partners .ygo-item").first
    assert related.count()
    related_href = related.get_attribute("href")
    related_id = int(related_href.split("/")[-1])
    activate(related)
    page.wait_for_url("**" + related_href)
    page.get_by_role("heading", name=CARD_BY_ID[related_id][1], exact=True).wait_for()
    page.locator(".back").click()
    page.wait_for_url(f"**#card/{cid}")
    page.get_by_role("heading", name=CARD_BY_ID[cid][1], exact=True).wait_for()
    assert page.locator('[data-usage-fmt="OCG"]').get_attribute("aria-pressed") == "true"
    check_usage("OCG", "side")
    activate(page.locator('[data-usage-section="all"]'))
    check_usage("OCG")
    check_format("Genesys")
    check_format("TCG")
    # Extra Deck cards can be sided, too. A card used in only one section
    # does not get redundant filter buttons.
    for name in ("S:P Little Knight", "I:P Masquerena"):
        cid = next(c[0] for c in CATALOG if c[1] == name)
        open_screen(page, url, f"#card/{cid}", ".usage-formats")
        check_format("TCG")
        if page.locator('[data-usage-section="extra"]').count():
            activate(page.locator('[data-usage-section="extra"]'))
            check_usage("TCG", "extra")
            activate(page.locator('[data-usage-section="side"]'))
            check_usage("TCG", "side")
    print(f"Verified card-specific format and section counts, related cards, monthly trends, no-use state and Back ({'phone' if mobile else 'desktop'})")

def check_card_tournament_lists(page, url, mobile=False):
    cid = next(c[0] for c in CATALOG if c[1] == "Called by the Grave")
    aliases = CARD_DATA["aliases"]
    sections = ("main", "extra", "side")
    records = []
    for d in DECK_DATA["decks"]:
        event = DECK_DATA["events"][d[1]]
        copies = {k: sum(n for code, n in zip(part[::2], part[1::2])
                         if aliases.get(str(code), code) == cid)
                  for k, part in zip(sections, d[8:])}
        if any(copies.values()):
            records.append((d, event, copies))

    def placing(p):
        if p.lower() in ("winner", "champion", "1st place"):
            return 1
        if p.lower() in ("runner-up", "finalist"):
            return 2
        m = re.search(r"\d+", p)
        return int(m.group()) if m else 9999

    def activate(locator):
        if mobile:
            locator.tap()
        else:
            locator.focus()
            page.keyboard.press("Enter")

    def expected(fmt, section):
        matches = [row for row in records if row[1][2] == fmt
                   and (section == "all" or row[2][section])]
        return sorted(sorted(matches, key=lambda row: (placing(row[0][4]), row[0][0])),
                      key=lambda row: row[1][1], reverse=True)

    def check_page(fmt, section, index):
        matches = expected(fmt, section)
        want = matches[index * 8:(index + 1) * 8]
        rows = page.locator("#usage-lists .tile.row")
        assert rows.count() == len(want)
        assert [r.get_attribute("href") for r in rows.all()] == [f"#deck/{d[0]}" for d, _, _ in want]
        for locator, (d, event, counts) in zip(rows.all(), want):
            text = locator.inner_text()
            assert event[0] in text
            if d[2] and d[3] != "Unknown":
                assert d[2] in text
            assert text.splitlines()[-1] == " · ".join(f"{k.title()} {counts[k]}×" for k in sections if counts[k])
        assert page.locator("#usage-lists .pager .caption").inner_text() == f"Page {index + 1} of {(len(matches) + 7) // 8}"
        fits(page, "card tournament lists")

    open_screen(page, url, f"#card/{cid}", "#usage-list-panel summary")
    panel = page.locator("#usage-list-panel")
    assert panel.get_attribute("open") is None
    assert page.locator("#usage-lists .tile").count() == 0
    activate(panel.locator("summary"))
    page.locator("#usage-lists .tile.row").first.wait_for()
    check_page("TCG", "all", 0)
    activate(page.locator('[data-usage-fmt="OCG"]'))
    check_page("OCG", "all", 0)
    activate(page.locator('[data-usage-section="side"]'))
    check_page("OCG", "side", 0)
    activate(page.locator('#usage-lists [data-step="1"]'))
    check_page("OCG", "side", 1)
    assert page.locator("#usage-lists .tile.row").first.evaluate(
        "e => e.getBoundingClientRect().top >= document.querySelector('.topbar').getBoundingClientRect().bottom - 1")
    if not mobile:
        assert page.locator("#usage-lists .tile.row").first.evaluate("e => e === document.activeElement")
    href = page.locator("#usage-lists .tile.row").first.get_attribute("href")
    activate(page.locator("#usage-lists .tile.row").first)
    page.wait_for_url("**" + href)
    page.locator(".deck-header").wait_for()
    assert page.locator(".back").inner_text() == "← Card"
    page.locator(".back").click()
    page.wait_for_url(f"**#card/{cid}")
    panel.locator("summary").wait_for()
    assert panel.get_attribute("open") is not None
    assert page.locator('[data-usage-fmt="OCG"]').get_attribute("aria-pressed") == "true"
    assert page.locator('[data-usage-section="side"]').get_attribute("aria-pressed") == "true"
    check_page("OCG", "side", 1)
    activate(page.locator('[data-usage-fmt="Genesys"]'))
    assert panel.is_hidden()
    assert page.locator("#usage-lists .tile").count() == 0
    activate(page.locator('[data-usage-fmt="TCG"]'))
    check_page("TCG", "all", 0)
    activate(panel.locator("summary"))
    page.wait_for_function("!document.querySelector('#usage-list-panel').open && !document.querySelector('#usage-lists .tile')")
    print(f"Verified exact card tournament lists, sections, copy counts, pagination and Back ({'phone' if mobile else 'desktop'})")


def check_card_chain_back(page, url, mobile=False):
    # Follow a related card and return to the exact previous card, then search.
    other = page.context.new_page()
    errors = []
    other.on("pageerror", lambda e: errors.append(str(e)))
    other.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    try:
        ash = next(c for c in CATALOG if c[1] == "Snake-Eye Ash")
        other.goto(url + "#cards")
        other.locator('[data-fmt="TCG"]').click()
        other.locator("#q").fill(ash[1])
        other.locator(f'#out [data-card="{ash[0]}"]').click()
        other.wait_for_url(f"**#card/{ash[0]}")
        related = other.locator('#partners .ygo-item').first
        related.wait_for()
        related.scroll_into_view_if_needed()
        other.wait_for_timeout(150)
        related.evaluate("el => el.addEventListener('click', () => { window.__cardBackScroll = [scrollY, el.getBoundingClientRect().top]; }, {once:true})")
        other_hash = related.get_attribute("href")
        if mobile:
            related.tap()
        else:
            related.focus()
            other.keyboard.press("Enter")
        other.wait_for_url("**" + other_hash)
        other.get_by_role("heading", name=CARD_BY_ID[int(other_hash.split("/")[1])][1], exact=True).wait_for()
        previous_scroll = other.evaluate("window.__cardBackScroll")
        assert previous_scroll[0] > 0
        back = other.locator(".back")
        assert back.get_attribute("href") == f"#card/{ash[0]}"
        assert "Previous card" in back.inner_text()
        back.click()
        other.wait_for_url(f"**#card/{ash[0]}")
        other.get_by_role("heading", name=ash[1], exact=True).wait_for()
        other.locator('#partners .ygo-item').first.wait_for()
        other.wait_for_timeout(150)
        restored_y = other.locator('#partners .ygo-item').first.bounding_box()["y"]
        assert abs(restored_y - previous_scroll[1]) < 5, (restored_y, previous_scroll, other.evaluate("scrollY"))
        assert back.get_attribute("href") == "#cards"
        back.click()
        other.wait_for_url("**#cards")
        assert other.locator("#q").input_value() == ash[1]
        # A direct link has no in-app previous card; keep the Cards fallback.
        direct = page.context.new_page()
        try:
            direct.goto(url + f"#card/{ash[0]}")
            assert direct.locator(".back").get_attribute("href") == "#cards"
            direct.goto(url)
            direct.locator("#find").fill(ash[1])
            direct.locator(f'#out [data-card="{ash[0]}"]').click()
            direct.get_by_role("heading", name=ash[1], exact=True).wait_for()
            assert direct.locator(".back").get_attribute("href") == "#home"
            direct.locator(".back").click()
            direct.get_by_role("heading", name="Find cards & decks").wait_for()
            assert direct.evaluate("location.hash") == ""
            assert direct.locator("#find").input_value() == ash[1]
        finally:
            direct.close()
        assert not errors, errors
    finally:
        other.close()
    print(f"Verified related-card Back trail ({'phone' if mobile else 'desktop'})")


def check_starter_reset(page, url, mobile=False):
    page.goto(url + "#check")
    box = page.get_by_label("Your deck")
    ash = next(c for c in CATALOG if c[1] == "Ash Blossom & Joyous Spring")
    droll = next(c for c in CATALOG if c[1] == "Droll & Lock Bird")
    first = "3 Ash Blossom & Joyous Spring\n3 Droll & Lock Bird"
    second = "2 Ash Blossom & Joyous Spring\n4 Droll & Lock Bird"
    # Load both directly into the test browser's local storage, then use the actual saved-deck UI.
    page.evaluate("(decks) => localStorage.setItem('decklab-decks', JSON.stringify(decks))",
                  [{"name": "First", "q": first, "fmt": "TCG"}, {"name": "Second", "q": second, "fmt": "TCG"}])
    box.fill(first)
    # The preceding regression cases may leave a different draft format.
    # Select the saved deck's format before opening the identical list by name.
    page.locator(".verdicts [data-fmt='TCG']").click()
    mine = page.locator("#my-decks")
    if not mine.evaluate("(d) => d.open"):
        mine.locator("summary").click()
    mine.get_by_role("button", name=re.compile("^First")).click()
    assert page.evaluate("JSON.parse(localStorage.getItem('decklab-draft-meta')).name") == "First"
    def panel():
        p = page.locator(".test-hand")
        if not p.evaluate("(d) => d.open"):
            p.locator("summary").click()
        return p
    p = panel()
    pick = p.locator(f"[data-starter='{ash[0]}']")
    pick.click()
    assert pick.get_attribute("aria-pressed") == "true"
    page.locator(".verdicts [data-fmt='OCG']").click()
    assert panel().locator(f"[data-starter='{ash[0]}']").get_attribute("aria-pressed") == "true"
    page.locator(".verdicts [data-fmt='TCG']").click()
    if not mine.evaluate("(d) => d.open"):
        mine.locator("summary").click()
    mine.get_by_role("button", name=re.compile("^Second")).click()
    assert box.input_value() == second
    assert panel().locator(f"[data-starter='{ash[0]}']").get_attribute("aria-pressed") == "false"
    page.get_by_role("button", name="Undo", exact=True).click()
    assert box.input_value() == first
    assert panel().locator(f"[data-starter='{ash[0]}']").get_attribute("aria-pressed") == "true"
    redo = page.get_by_role("button", name="Redo", exact=True)
    assert redo.is_visible()
    assert page.evaluate("JSON.parse(localStorage.getItem('decklab-draft-meta')).name") == "First"
    redo.click()
    assert box.input_value() == second
    assert panel().locator(f"[data-starter='{ash[0]}']").get_attribute("aria-pressed") == "false"
    assert page.evaluate("JSON.parse(localStorage.getItem('decklab-draft-meta')).name") == "Second"
    page.get_by_role("button", name="Undo", exact=True).click()
    assert box.input_value() == first and redo.is_visible()
    assert panel().locator(f"[data-starter='{ash[0]}']").get_attribute("aria-pressed") == "true"
    # Diverging after undo must not restore stale format or starter picks.
    page.locator(".verdicts [data-fmt='OCG']").click()
    assert not redo.is_visible()
    page.locator(".verdicts [data-fmt='TCG']").click()
    page.get_by_role("button", name="Clear", exact=True).click()
    page.get_by_role("button", name="Undo", exact=True).click()
    assert redo.is_visible()
    panel().locator(f"[data-starter='{ash[0]}']").click()
    assert not redo.is_visible()
    panel().locator(f"[data-starter='{ash[0]}']").click()
    page.get_by_role("button", name="Clear", exact=True).click()
    assert not page.locator(".test-hand").count()
    page.get_by_role("button", name="Undo", exact=True).click()
    assert panel().locator(f"[data-starter='{ash[0]}']").get_attribute("aria-pressed") == "true"
    page.evaluate("localStorage.removeItem('decklab-decks')")
    page.get_by_role("button", name="Clear", exact=True).click()
    assert not mine.is_visible()
    page.evaluate("location.hash = 'home'")
    page.get_by_role("link", name="Build or check a deck").wait_for()
    print(f"Verified independent starter picks, undo and redo ({'phone' if mobile else 'desktop'})")


def check_draft_format(page, url, mobile=False):
    # A draft's chosen format and its saved name must survive a fresh tab.
    page.goto(url + "#check")
    box = page.get_by_label("Your deck")
    text = "3 Ash Blossom & Joyous Spring"
    box.fill(text)
    page.locator('.verdicts [data-fmt="TCG"]').click()
    page.get_by_role("button", name="Save", exact=True).click()
    page.get_by_label("Deck name").fill("Format test")
    page.get_by_role("button", name="Save deck").click()
    page.locator('.verdicts [data-fmt="Genesys"]').click()
    other = page.context.new_page()
    errors = []
    other.on("pageerror", lambda e: errors.append(str(e)))
    other.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    try:
        other.goto(url + "#check")
        other_box = other.get_by_label("Your deck")
        other_box.wait_for()
        assert other_box.input_value() == text
        assert other.locator('.verdicts [data-fmt="Genesys"]').get_attribute("aria-pressed") == "true"
        other.get_by_role("button", name="Save", exact=True).click()
        assert other.get_by_label("Deck name").input_value() == "Format test"
        other.get_by_role("button", name="Save", exact=True).click()
        # The same text in a different format is not a saved draft.
        if not other.locator("#my-decks").evaluate("(details) => details.open"):
            other.locator("#my-decks summary").click()
        other.once("dialog", lambda d: d.dismiss())
        other.locator("#my-decks .tile").first.click()
        assert other.locator('.verdicts [data-fmt="Genesys"]').get_attribute("aria-pressed") == "true"
        other.once("dialog", lambda d: d.accept())
        other.locator("#my-decks .tile").first.click()
        assert other.locator('.verdicts [data-fmt="TCG"]').get_attribute("aria-pressed") == "true"
        other.get_by_role("button", name="Undo", exact=True).click()
        assert other.locator('.verdicts [data-fmt="Genesys"]').get_attribute("aria-pressed") == "true"
        fits(other, "draft format")
        assert not errors, errors
    finally:
        other.close()
    # Edit a copy of a typical deck from a deck type (the new entry point).
    # Dismissing the guard leaves the chosen draft format exactly as it was.
    typical = next(d for d in DECK_DATA["decks"] if DECK_DATA["events"][d[1]][2] == "TCG"
                   and 40 <= sum(d[8][1::2]) <= 60 and d[3] != "Unknown")
    page.goto(url + "#type/TCG/" + quote(typical[3], safe=""))
    copy = page.get_by_role("button", name="Edit a copy")
    copy.wait_for()
    meta = page.evaluate("localStorage.getItem('decklab-draft-meta')")
    page.once("dialog", lambda d: d.dismiss())
    copy.click()
    assert page.evaluate("localStorage.getItem('decklab-draft-meta')") == meta
    page.once("dialog", lambda d: d.accept())
    copy.click()
    page.get_by_role("button", name="Done editing").click()
    assert page.locator('.verdicts [data-fmt="TCG"]').get_attribute("aria-pressed") == "true"
    assert box.input_value() != text
    page.get_by_role("button", name="Undo", exact=True).click()
    assert box.input_value() == text
    assert page.locator('.verdicts [data-fmt="Genesys"]').get_attribute("aria-pressed") == "true"
    # A legacy tab changing only the text must not inherit mismatched metadata.
    page.evaluate("localStorage.setItem('decklab-deck', '1 Ash Blossom & Joyous Spring')")
    legacy = page.context.new_page()
    try:
        legacy.goto(url + "#check")
        assert legacy.get_by_label("Your deck").input_value() == "1 Ash Blossom & Joyous Spring"
        assert legacy.locator('.verdicts [data-fmt="TCG"]').get_attribute("aria-pressed") == "true"
    finally:
        legacy.close()
    print(f"Verified draft format and saved name ({'phone' if mobile else 'desktop'})")


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(ROOT)))
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/decklab/"
    errors = []
    try:
        with sync_playwright() as p:
            launch = {"headless": True}
            engine = os.environ.get("DECKLAB_BROWSER", "chromium")
            assert engine in ("chromium", "webkit"), "Choose chromium or webkit"
            if engine == "chromium" and os.environ.get("DECKLAB_CHROMIUM"):
                launch["executable_path"] = os.environ["DECKLAB_CHROMIUM"]
            browser = getattr(p, engine).launch(**launch)
            for mobile in (False, True):
                context = browser.new_context(
                    viewport={"width": 390 if mobile else 1440, "height": 844 if mobile else 900},
                    is_mobile=mobile, has_touch=mobile,
                    reduced_motion="reduce" if mobile else "no-preference",
                    color_scheme="light" if mobile else "dark",
                )
                context.route("**/*", offline_assets)
                page = context.new_page()
                page.clock.set_fixed_time(datetime.fromisoformat(SNAPSHOT["updated_at"]) + timedelta(hours=6))
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                check_text_search(page, url, mobile)
                check_card_id_search(page, url, mobile)
                check_market(page, url, mobile)
                check_market_search(page, url, mobile)
                check_catalog_overlay(page, url)
                check_card_badges(page, url)
                check_banlists(page, url, mobile)
                check_monster_filters(page, url, mobile)
                check_genesys_points(page, url, mobile)
                check_card_limit(page, url, mobile)
                smoke_screens(page, url, mobile)
                check_event_result_search(page, url, mobile)
                check_event_card_search(page, url, mobile)
                check_deck_trends(page, url, mobile)
                check_type_return(page, url, mobile)
                check_type_result_search(page, url, mobile)
                check_peer_compare(page, url, mobile)
                check_saved_comparison(page, url, mobile)
                check_ydk(page, url, mobile)
                check_missing_card_list(page, url, mobile)
                check_own_deck(page, url, mobile)
                check_fix_deck(page, url, mobile)
                check_edit_deck(page, url, mobile)
                check_side_moves(page, url, mobile)
                check_suggestions(page, url, mobile)
                check_deck_undo(page, url, mobile)
                check_card_to_deck(page, url, mobile)
                check_share(page, url, mobile)
                check_paper_list(page, url, mobile)
                check_my_decks(page, url, mobile)
                check_saved_download(page, url, mobile)
                check_follow(page, url, mobile)
                check_starter_reset(page, url, mobile)
                check_draft_format(page, url, mobile)
                check_card_usage_format(page, url, mobile)
                check_card_tournament_lists(page, url, mobile)
                check_card_chain_back(page, url, mobile)
                context.close()
                # This test intentionally exercises a saved draft across reloads and
                # must not leave its sessionStorage draft in unrelated older tests.
                draft_context = browser.new_context(
                    viewport={"width": 390 if mobile else 1440, "height": 844 if mobile else 900},
                    is_mobile=mobile, has_touch=mobile,
                    reduced_motion="reduce" if mobile else "no-preference",
                    color_scheme="light" if mobile else "dark",
                )
                draft_context.route("**/*", offline_assets)
                draft_page = draft_context.new_page()
                draft_page.clock.set_fixed_time(datetime.fromisoformat(SNAPSHOT["updated_at"]) + timedelta(hours=6))
                draft_page.on("pageerror", lambda e: errors.append(str(e)))
                draft_page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                check_draft_saved_comparison(draft_page, url, mobile)
                check_deck_type_period(draft_page, url, mobile)
                draft_context.close()
            stale = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
            stale.route("**/*", offline_assets)
            page = stale.new_page()
            page.clock.set_fixed_time(datetime.fromisoformat(SNAPSHOT["updated_at"]) + timedelta(hours=72))
            page.goto(url + "#market")
            page.locator(".sales .sale").first.wait_for()
            assert "Stale snapshot" in page.locator(".market-snapshot").inner_text()
            assert "Cached price (stale)" in page.locator(".sale-price").first.inner_text()
            assert "Report avg." in page.locator(".historical-price").first.inner_text()
            stale.close()
            browser.close()
        assert not errors, errors
        print("All route, market, mobile and keyboard checks passed; no console errors.")
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
