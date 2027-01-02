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
from urllib.parse import quote, unquote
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
FORMAT_RELEASES = {fmt: set(dict(info.get("released", []))) for fmt, info in FORMAT_LISTS.items()}


def format_value(fmt, cid, fallback=None):
    return FORMAT_VALUES[fmt].get(cid, 3 if cid in FORMAT_RELEASES[fmt] else fallback)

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


def check_market_navigation_error(page, url, mobile=False):
    """A delayed ranking failure must not replace the research page now open."""
    other = page.context.new_page()
    pending, errors = [], []
    other.on("pageerror", lambda e: errors.append(str(e)))
    other.route("**/data/home.json?*", lambda route: pending.append(route))
    try:
        other.goto(url + "#market")
        other.get_by_text("Loading rankings…", exact=True).wait_for()
        for _ in range(50):
            if pending:
                break
            other.wait_for_timeout(20)
        assert len(pending) == 1
        cards = other.locator('nav a[href="#cards"]')
        if mobile:
            cards.tap()
        else:
            cards.focus()
            cards.press("Enter")
        other.locator("#view input[type=search]").wait_for()
        # Malformed JSON is an intentional simulated offline cache failure.
        pending[0].fulfill(status=200, content_type="application/json", body="{")
        other.wait_for_timeout(150)
        assert other.locator("#view input[type=search]").is_visible()
        assert other.get_by_text("Rankings could not be loaded. Reload the page to try again.").count() == 0
        assert other.locator('nav a[href="#cards"]').get_attribute("aria-current") == "page"

        # A failure on the active Market view must still be explained.
        other.locator('nav a[href="#market"]').click()
        for _ in range(50):
            if len(pending) == 2:
                break
            other.wait_for_timeout(20)
        assert len(pending) == 2
        pending[1].fulfill(status=200, content_type="application/json", body="{")
        other.get_by_text("Rankings could not be loaded. Reload the page to try again.").wait_for()

        # Retrying by returning to Market should fetch the ranking snapshot.
        other.unroute("**/data/home.json?*")
        cards.click()
        other.locator("#view input[type=search]").wait_for()
        other.locator('nav a[href="#market"]').click()
        other.locator(".sales .sale").first.wait_for()
        assert not errors, errors
        fits(other, "market recovery after failed load")
        print(f"Verified market navigation and failure recovery ({'phone' if mobile else 'desktop'})")
    finally:
        other.close()


def check_market_price_recovery(page, url, mobile=False):
    """Unavailable snapshots recover on a new visit, not by falling back to old prices."""
    other = page.context.new_page()
    requests = []
    errors = []
    other.on("pageerror", lambda e: errors.append(str(e)))
    other.clock.set_fixed_time(datetime.fromisoformat(SNAPSHOT["updated_at"]) + timedelta(hours=6))

    def snapshot(route):
        requests.append(route.request.url)
        if len(requests) == 1:
            route.fulfill(status=200, content_type="application/json", body="{")
        elif len(requests) == 2:
            route.fulfill(status=200, content_type="application/json", body='{"version":0,"rows":[]}')
        else:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(SNAPSHOT))

    other.route("**/data/market_prices.json?*", snapshot)
    def visit_market():
        other.locator('nav a[href="#cards"]').click()
        other.locator("#view input[type=search]").wait_for()
        link = other.locator('nav a[href="#market"]')
        if mobile:
            link.tap()
        else:
            link.focus()
            link.press("Enter")
        other.locator(".sales .sale").first.wait_for()
    try:
        other.goto(url + "#market")
        other.locator(".sales .sale").first.wait_for()
        assert "snapshot unavailable" in other.locator(".market-snapshot").inner_text()
        assert "Unavailable" in other.locator(".sale-price").first.inner_text()
        assert other.locator(".historical-price").first.is_visible()
        assert len(requests) == 1
        visit_market()
        assert "snapshot unavailable" in other.locator(".market-snapshot").inner_text()
        assert len(requests) == 2
        visit_market()
        assert "Daily snapshot (not live)" in other.locator(".market-snapshot").inner_text()
        assert len(requests) == 3
        sale = other.locator(".sale").filter(has=other.locator(".market-value")).first
        sale.wait_for()
        product, set_name = sale.get_attribute("data-sale-product"), sale.get_attribute("data-sale-set")
        assert [read_price(node) for node in sale.locator(".market-value").all()] == [
            maybe_usd(r["market_price"]) for r in exact_rows(product, set_name)
        ]
        sale.click()
        other.locator(".selected-printings").wait_for()
        assert len(requests) == 3
        assert not errors, errors
        fits(other, "market price snapshot recovery")
        print(f"Verified price snapshot recovery ({'phone' if mobile else 'desktop'})")
    finally:
        other.close()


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



def market_choice(page, full, set_name):
    row = page.locator(
        f'a.sale[data-sale-product={json.dumps(full, ensure_ascii=False)}]'
        f'[data-sale-set={json.dumps(set_name, ensure_ascii=False)}]'
    )
    row.click()


def check_selected_printing(page, expected, others, label="Selected printing"):
    current = page.locator("#market-card-current")
    current.wait_for(state="visible")
    chosen = current.locator(".selected-printings li")
    assert chosen.count() == len(expected)
    assert [int(x) for x in chosen.evaluate_all("rows => rows.map(r => r.dataset.productId)")] == [r["product_id"] for r in expected]
    assert current.locator(".market-choice-label").first.inner_text() == label
    all_rows = current.locator(".current-sales li")
    assert [int(x) for x in all_rows.evaluate_all("rows => rows.map(r => r.dataset.productId)")] == [r["product_id"] for r in expected + others]
    for row, quote in zip(all_rows.all(), expected + others):
        assert quote["set_name"] in row.inner_text()
        assert quote["rarity"] in row.inner_text()
        if quote["edition"]:
            assert quote["edition"] in row.inner_text()
        assert row.locator("strong").inner_text() == maybe_usd(quote["market_price"])
        assert row.locator("a").get_attribute("href") == quote["url"]
    assert not current.locator(".market-choice-unavailable").count()
    assert "Catalog estimate (USD)" in page.locator(".detail-price").inner_text()
    # Give asynchronous card text time to settle before moving away.
    page.wait_for_function("!document.querySelector('#t').textContent.startsWith('Loading')")
    fits(page, "selected market printing")


def check_market_printing_context(page, url, mobile=False):
    pairs = {}
    for band in REPORT["bands"]:
        for _, full, set_name, _ in band["cards"]:
            rows = exact_rows(full, set_name)
            ids = {r["card_id"] for r in rows}
            if len(ids) == 1 and None not in ids:
                pairs.setdefault(next(iter(ids)), []).append((full, set_name, rows))
    candidates = [(cid, choices) for cid, choices in pairs.items() if len(choices) >= 2]
    if not candidates:
        print("No shared card in ranked report; synthetic printing fixtures still cover identity.")
        return
    # The user reported the Funny Dark Rabbit printings; prefer them when present.
    cid, choices = next((x for x in candidates if CARD_BY_ID[x[0]][1] == "Funny Dark Rabbit"), candidates[0])
    first, second = choices[:2]
    all_quotes = [r for r in SNAPSHOT["rows"] if r["card_id"] == cid]
    search = CARD_BY_ID[cid][1]

    def check(choice):
        full, set_name, matches = choice
        check_selected_printing(page, matches, [r for r in all_quotes if r not in matches])

    page.goto(url + "#market")
    page.locator("#market-search").fill(search)
    market_choice(page, first[0], first[1])
    check(first)
    # The in-page back link preserves the market search, then native Back and
    # Forward restore each visit independently even when both open one card.
    page.locator(".back").click()
    page.locator("#market-search").wait_for()
    assert page.locator("#market-search").input_value() == search
    market_choice(page, first[0], first[1])
    check(first)
    page.locator('nav a[href="#market"]').click()
    page.locator("#market-search").wait_for()
    market_choice(page, second[0], second[1])
    check(second)
    page.go_back()
    page.locator("#market-search").wait_for()
    assert page.locator("#market-search").input_value() == search
    page.go_back()
    check(first)
    page.go_forward()
    page.locator("#market-search").wait_for()
    page.go_forward()
    check(second)
    page.goto(url + "#cards")
    page.locator("#q").wait_for()
    page.goto(url + f"#card/{cid}")
    current = page.locator("#market-card-current")
    current.wait_for(state="visible")
    assert not current.locator(".selected-printings,.market-choice-label,.market-choice-unavailable").count()
    assert [int(x) for x in current.locator("li").evaluate_all("rows => rows.map(r => r.dataset.productId)")] == [r["product_id"] for r in all_quotes]
    print(f"Verified exact market printing and visit history ({'phone' if mobile else 'desktop'})")


def check_market_filter_visits(page, url, mobile=False):
    """Changing a later Market search must not change an earlier visit."""
    other = page.context.new_page()
    errors = []
    other.on("pageerror", lambda error: errors.append(str(error)))
    activate = lambda el: el.tap() if mobile else el.press("Enter")
    query = other.locator("#market-search")

    def market_ready():
        other.wait_for_url("**#market")
        query.wait_for()
        other.locator("a.sale[data-card]").first.wait_for()

    def results():
        return other.locator("a.sale[data-card]").evaluate_all(
            "rows => rows.map(r => [r.dataset.saleProduct, r.dataset.saleSet])"
        )

    def select_band(index):
        activate(other.locator(f'[data-band="{index}"]'))

    def open_product():
        activate(other.locator("a.sale[data-card]").first)
        other.locator(".card-page h1").wait_for()

    try:
        other.goto(url + "#market")
        market_ready()
        select_band(1)
        first_band = results()
        assert first_band
        open_product()
        activate(other.locator('nav a[href="#market"]'))
        market_ready()
        select_band(0)
        assert results() != first_band
        term = REPORT["bands"][0]["cards"][0][2]
        query.fill(term)
        other.locator(".market-band-heading").first.wait_for()
        second_results = results()
        assert second_results and second_results != first_band
        open_product()
        other.go_back()
        market_ready()
        assert query.input_value() == term and results() == second_results
        other.go_back()
        other.locator(".card-page h1").wait_for()
        other.go_back()
        market_ready()
        assert query.input_value() == "" and results() == first_band
        assert other.locator('[data-band="1"]').get_attribute("aria-pressed") == "true"
        other.go_forward()
        other.locator(".card-page h1").wait_for()
        other.go_forward()
        market_ready()
        assert query.input_value() == term and results() == second_results
        query.fill("")
        assert other.locator('[data-band="0"]').get_attribute("aria-pressed") == "true"
        fits(other, "market filter visits")
        assert not errors, errors
    finally:
        other.close()
    print(f"Verified independent Market price bands and searches ({'phone' if mobile else 'desktop'})")


def check_market_research_link(page, url, mobile=False):
    """A copied Market band/search restores exact ranked rows on an independent visit."""
    other = page.context.new_page()
    other.add_init_script("Object.defineProperty(navigator, 'clipboard', {value:{writeText:async text=>{window.__copied=text}}})")
    errors = []
    other.on("pageerror", lambda error: errors.append(str(error)))
    activate = lambda el: el.tap() if mobile else el.press("Enter")
    query = other.locator("#market-search")
    link = other.locator("#market-link")
    def ready():
        other.wait_for_url("**#market")
        query.wait_for()
        other.locator("a.sale[data-card]").first.wait_for()
    def results():
        return other.locator("a.sale[data-card]").evaluate_all("rows=>rows.map(r=>[r.dataset.saleProduct,r.dataset.saleSet])")
    def copied():
        activate(link)
        other.wait_for_function("window.__copied && document.querySelector('#market-link')?.textContent==='Copied'")
        return other.evaluate("window.__copied")
    try:
        other.goto(url + "#market")
        ready()
        assert link.is_hidden()
        activate(other.locator('[data-band="1"]'))
        band_rows = results()
        band_link = copied()
        assert band_link.endswith("#market/filters?band=1")
        term = REPORT["bands"][0]["cards"][0][2]
        query.fill(term)
        other.locator(".market-band-heading").first.wait_for()
        found = results()
        assert found and found != band_rows
        search_link = copied()
        assert "band=1" in search_link and "q=" in search_link
        other.goto(band_link)
        ready()
        assert query.input_value()=="" and results()==band_rows
        other.goto(search_link)
        ready()
        assert query.input_value()==term and results()==found
        activate(other.locator("a.sale[data-card]").first)
        other.locator(".card-page h1").wait_for()
        other.go_back()
        ready()
        assert query.input_value()==term and results()==found
        query.fill("")
        assert results()==band_rows
        other.goto(url+"#market/filters?band=99")
        ready()
        assert other.locator('[data-band="0"]').get_attribute("aria-pressed")=="true"
        assert link.is_hidden()
        fits(other, "Market shared rankings")
        assert not errors, errors
    finally:
        other.close()
    print(f"Verified shareable Market band, search and independent visits ({'phone' if mobile else 'desktop'})")


def check_market_scroll_visits(page, url, mobile=False):
    """Returning from a product restores each Market visit after rankings load."""
    other = page.context.new_page()
    errors = []
    other.on("pageerror", lambda error: errors.append(str(error)))
    other.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    activate = lambda el: el.tap() if mobile else el.press("Enter")

    def loaded_market():
        other.wait_for_url("**#market")
        other.locator("#market-search").wait_for()
        other.locator("a.sale[data-card]").last.wait_for()

    def at(y):
        other.wait_for_function("y => Math.abs(scrollY - y) <= 8", arg=y, timeout=5000)

    def open_product(product):
        product.scroll_into_view_if_needed()
        product.evaluate("el => el.addEventListener('click', () => { window.__marketBackY = scrollY; }, {once:true})")
        route = product.get_attribute("href")
        printing = product.get_attribute("data-sale-product")
        activate(product)
        other.wait_for_url("**" + route)
        other.locator(".card-page h1").wait_for()
        other.locator("#market-card-current").wait_for()
        assert other.locator(".market-choice-label").count() or other.locator(".market-choice-unavailable").count(), printing
        y = other.evaluate("window.__marketBackY")
        assert y > 100, y
        return route, y

    try:
        other.goto(url + "#market")
        loaded_market()
        first, first_y = open_product(other.locator("a.sale[data-card]").last)

        # A fresh explicit visit starts at the top. Its offset must be independent
        # of the first Market visit, not copied from its last rendered viewport.
        activate(other.locator('nav a[href="#market"]'))
        loaded_market()
        at(0)
        second, second_y = open_product(other.locator("a.sale[data-card]").nth(other.locator("a.sale[data-card]").count() // 2))
        assert abs(first_y - second_y) > 8, (first_y, second_y)

        other.go_back()
        loaded_market(); at(second_y)
        other.go_back()
        other.wait_for_url("**" + first)
        other.locator(".card-page h1").wait_for()
        other.go_back()
        loaded_market(); at(first_y)
        other.go_forward()
        other.wait_for_url("**" + first)
        other.locator(".card-page h1").wait_for()
        other.go_forward()
        loaded_market(); at(second_y)
        other.go_forward()
        other.wait_for_url("**" + second)
        other.locator(".card-page h1").wait_for()
        other.go_back()
        loaded_market(); at(second_y)

        fits(other, "market visit scroll")
        assert not errors, errors
    finally:
        other.close()
    print(f"Verified independent deep Market scroll visits ({'phone' if mobile else 'desktop'})")


def check_market_printing_fixtures(browser, url, mobile=False):
    # Use a real ranked source identity, then replace only the offline response.
    # The generated public data itself stays byte-for-byte unchanged.
    source = next((full, set_name, rows[0]) for band in REPORT["bands"] for _, full, set_name, _ in band["cards"]
                  if (rows := exact_rows(full, set_name)) and rows[0]["card_id"] is not None)
    full, set_name, quote = source
    cid = quote["card_id"]
    other = {**quote, "product_name": full + " (Other printing)", "product_id": 900000001,
             "number": "TEST-OTHER", "url": "https://www.tcgplayer.com/product/900000001", "market_price": 12.34}
    # Same exact product, separate verified editions (including a missing quote).
    edition = {**quote, "edition": "Unlimited", "market_price": None}
    first = {**quote, "edition": "1st Edition", "market_price": 1.23}
    same_name_other_product = {**first, "product_id": 900000002, "url": "https://www.tcgplayer.com/product/900000002",
                               "rarity": "Different verified rarity", "market_price": 2.34}
    cross_card = {**first, "card_id": next(x for x in CARD_BY_ID if x != cid)}
    context = browser.new_context(viewport={"width":390 if mobile else 1440,"height":844 if mobile else 900},
                                  is_mobile=mobile,has_touch=mobile,reduced_motion="reduce")
    context.route("**/*", offline_assets)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    fixture = {"rows": [], "version": 1}
    page.route("**/data/market_prices.json?*", lambda route: route.fulfill(
        status=200, content_type="application/json", body=json.dumps({**SNAPSHOT, **fixture})))
    page.clock.set_fixed_time(datetime.fromisoformat(SNAPSHOT["updated_at"]) + timedelta(hours=6))

    def open_fixture(rows, invalid=False):
        fixture.update(rows=rows, version=2 if invalid else 1)
        page.goto(url + "#market")
        page.reload()
        page.locator("#market-search").fill(CARD_BY_ID[cid][1])
        market_choice(page, full, set_name)
        page.locator("#market-card-current").wait_for(state="visible")
        page.wait_for_function("!document.querySelector('#t').textContent.startsWith('Loading')")

    open_fixture([other, first, edition])
    check_selected_printing(page, [first, edition], [other])
    open_fixture([other, first, same_name_other_product])
    check_selected_printing(page, [first, same_name_other_product], [other], "Matching printings (multiple products)")
    for rows, other_quotes in (([other], [other]), ([other, cross_card], [other]),
                               ([other, first, cross_card], [other, first]), ([], [])):
        open_fixture(rows)
        current = page.locator("#market-card-current")
        assert not current.locator(".selected-printings").count()
        assert "Selected printing unavailable" in current.locator(".market-choice-unavailable").inner_text()
        assert full in current.locator(".market-choice-unavailable").inner_text()
        assert set_name in current.locator(".market-choice-unavailable").inner_text()
        assert current.locator(".market-choice-label").all_inner_texts() == (["Other printings"] if other_quotes else [])
        assert current.locator(".current-sales strong").all_inner_texts() == [maybe_usd(r["market_price"]) for r in other_quotes]
        fits(page, "unavailable selected printing")
    open_fixture([first], invalid=True)
    current = page.locator("#market-card-current")
    assert "Market price snapshot unavailable" in current.locator(".market-snapshot").inner_text()
    assert "Selected printing unavailable" in current.locator(".market-choice-unavailable").inner_text()
    assert not current.locator(".current-sales li").count()
    assert not errors, errors
    context.close()
    print(f"Verified printing editions, ambiguity and unavailable quotes ({'phone' if mobile else 'desktop'})")


def open_screen(page, url, hash_, ready):
    page.goto(url + hash_)
    page.locator(ready).first.wait_for()
    fits(page, hash_)


def badge_expected(card, fmt, all_statuses=False):
    if fmt == "Genesys":
        if any(word in card[2] for word in ("Link", "Pendulum", "Token")):
            return "Not allowed in Genesys", "⊘"
        points = format_value("Genesys", card[0], card[11])
        if points is not None and (points > 0 or all_statuses):
            return f"{points} Genesys points per copy", str(points)
        return None
    n = format_value(fmt, card[0], card[9 if fmt == "TCG" else 10])
    if n is None or (n == 3 and not all_statuses):
        return None
    return f"{('Banned', 'Limited', 'Semi-Limited', 'Unlimited')[n]} in {fmt}", str(n or "⊘")


def check_verified_releases(page, url, mobile=False):
    for fmt in ("TCG", "OCG"):
        for cid in FORMAT_RELEASES[fmt]:
            page.goto(url + "#cards")
            q = page.locator("#q")
            q.wait_for()
            page.locator(f'[data-fmt="{fmt}"]').click()
            if page.locator("#card-clear").is_visible():
                page.locator("#card-clear").click()
            q.fill(str(cid))
            limit = page.locator("#card-limit")
            limit.select_option("2")
            assert page.locator(f'#out [data-card="{cid}"]').count() == 0
            limit.select_option("3")
            tile = page.locator(f'#out [data-card="{cid}"]')
            tile.wait_for()
            assert tile.locator(".ban-badge").count() == 0
            if mobile:
                tile.tap()
            else:
                tile.focus()
                tile.press("Enter")
            page.locator(".card-statuses").wait_for()
            assert page.locator(f'.card-statuses [aria-label="Unlimited in {fmt}"]').count() == 1
            assert cid not in FORMAT_VALUES[fmt]
    print(f"Verified explicit releases in card search and detail, never inferred from absence ({'phone' if mobile else 'desktop'})")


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


def check_restriction_differences(page, url, mobile=False):
    """Compare explicit saved lists without inferring unlimited status from absence."""
    other = page.context.new_page()
    errors = []
    other.on("pageerror", lambda error: errors.append(str(error)))
    other.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    activate = lambda el: el.tap() if mobile else el.press("Enter")
    labels = ["Forbidden", "Limited", "Semi-Limited"]
    sort = other.locator("#sort")
    query = other.locator("#q")

    def verify(fmt, opposite):
        expected = {cid: FORMAT_VALUES[fmt].get(cid)
                    for cid in FORMAT_VALUES[fmt].keys() | FORMAT_VALUES[opposite].keys()
                    if cid in CARD_BY_ID and FORMAT_VALUES[fmt].get(cid) != FORMAT_VALUES[opposite].get(cid)}
        rows = other.locator("#out .ygo-item").evaluate_all("""els => els.map(a => {
          const note = a.querySelector('.list-compare-status'), rect = note.getBoundingClientRect();
          return {id: Number(a.dataset.card), current: a.closest('[data-limit]').dataset.limit,
                  kind: Number(a.closest('[data-kind]').dataset.kind), other: note.dataset.otherLimit,
                  label: note.textContent, href: a.hash, asset: a.querySelector('img').getAttribute('src'),
                  visible: rect.height > 0 && note.scrollWidth <= note.clientWidth + 1 &&
                    rect.bottom <= a.getBoundingClientRect().bottom + 1,
                  badge: a.querySelector('.ban-badge').getAttribute('aria-label')};
        })""")
        assert len(rows) == len(expected) and {r["id"] for r in rows} == set(expected)
        for row in rows:
            cid, n = row["id"], expected[row["id"]]
            value = FORMAT_VALUES[opposite].get(cid)
            assert row["current"] == ("unlisted" if n is None else str(n)) and row["kind"] == expected_list_type(CARD_BY_ID[cid][2])
            assert row["other"] == ("unlisted" if value is None else str(value))
            assert row["label"] == f"{opposite} · {'Not listed' if value is None else labels[value]}"
            shown, shown_fmt = (value, opposite) if n is None else (n, fmt)
            assert row["badge"] == f"{'Banned' if shown == 0 else labels[shown]} in {shown_fmt}"
            assert row["visible"] and row["href"] == f"#card/{cid}" and row["asset"].endswith(f"/cards_small/{cid}.jpg")
        counts = Counter(expected.values())
        actual = other.locator(".banlist-group").evaluate_all("els => els.map(s => [s.dataset.limit, Number(s.querySelector('h2 small').textContent)])")
        assert actual == [["unlisted" if n is None else str(n), counts[n]] for n in (1, 2, 0, None) if counts[n]]
        summary = other.locator(".list-samples").inner_text()
        effective = datetime.fromisoformat(FORMAT_LISTS[opposite]["effective"]).strftime("%b %d, %Y").replace(" 0", " ")
        assert f"{opposite} · {effective} · {len(expected):,} differences" in summary
        assert "Not listed ≠ confirmed legal" in summary
        assert all("Unlimited" not in r["label"] for r in rows)
        fits(other, f"{fmt} restriction differences")
        return expected

    try:
        other.goto(url + "#banlist")
        sort.wait_for()
        assert sort.input_value() == "" and other.locator(".list-compare-status").count() == 0
        sort.select_option("compare")
        expected = verify("TCG", "OCG")
        # Exact category jump and accessible card link still work in this view.
        jump = other.locator(".list-limit-jumps button").last
        heading = other.locator("#" + jump.get_attribute("data-list-jump"))
        activate(jump)
        assert heading.evaluate("h => h === document.activeElement")
        explicit = next(cid for cid in expected if expected[cid] is not None and cid in FORMAT_VALUES["OCG"] and FORMAT_VALUES["OCG"][cid] != expected[cid])
        query.fill(str(explicit))
        card = other.locator(f'#out a[data-card="{explicit}"]')
        card.wait_for()
        assert other.locator("#out .ygo-item").count() == 1
        assert card.locator(".list-compare-status").inner_text() == f"OCG · {labels[FORMAT_VALUES['OCG'][explicit]]}"
        activate(card)
        other.locator(".card-page h1").wait_for()
        activate(other.locator(".back"))
        other.wait_for_url("**#banlist")
        assert sort.input_value() == "compare" and query.input_value() == str(explicit)
        assert card.is_visible()
        absent = next(cid for cid in expected if cid not in FORMAT_VALUES["OCG"])
        query.fill(str(absent))
        assert other.locator(".list-compare-status").inner_text() == "OCG · Not listed"
        assert "not confirmed legal" in other.locator(".list-about").text_content()
        # A card listed only in the opposite format still appears, with no
        # badge inferred for the current format from the catalog.
        opposite_only = next(cid for cid in expected if expected[cid] is None)
        query.fill(str(opposite_only))
        side_only = other.locator(f'#out a[data-card="{opposite_only}"]')
        side_only.wait_for()
        assert other.locator("#out .ygo-item").count() == 1
        assert other.locator('.banlist-group[data-limit="unlisted"] h2').inner_text().startswith("Not listed in TCG")
        assert side_only.locator(".list-compare-status").inner_text() == f"OCG · {labels[FORMAT_VALUES['OCG'][opposite_only]]}"
        assert side_only.locator(".ban-badge").get_attribute("aria-label").endswith(" in OCG")
        activate(side_only)
        other.locator(".card-page h1").wait_for()
        activate(other.locator(".back"))
        other.wait_for_url("**#banlist")
        assert sort.input_value() == "compare" and query.input_value() == str(opposite_only)
        assert side_only.is_visible()
        same = next(cid for cid, n in FORMAT_VALUES["TCG"].items() if FORMAT_VALUES["OCG"].get(cid) == n and cid in CARD_BY_ID)
        query.fill(str(same))
        assert other.locator("#out .ygo-item").count() == 0
        assert other.get_by_text("No matching differences.", exact=True).is_visible()
        query.fill("")
        activate(other.locator('[data-fmt="OCG"]'))
        assert sort.input_value() == "compare"
        verify("OCG", "TCG")
        activate(other.locator('[data-fmt="Genesys"]'))
        assert sort.input_value() == "" and sort.locator('[value="compare"]').count() == 0
        assert other.locator(".list-compare-status").count() == 0
        assert other.locator("#out .ygo-item").count() == len(FORMAT_VALUES["Genesys"])
        activate(other.locator('[data-fmt="TCG"]'))
        assert sort.input_value() == "" and other.locator("#out .ygo-item").count() == len(FORMAT_VALUES["TCG"])
        assert not errors, errors
    finally:
        other.close()

    # An unavailable opposite snapshot cannot be treated as an empty list.
    missing = page.context.new_page()
    missing.on("pageerror", lambda error: errors.append(str(error)))
    body = json.loads((ROOT / "decklab/data/format_lists.json").read_text())
    del body["formats"]["OCG"]
    missing.route("**/data/format_lists.json?*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(body)))
    try:
        missing.goto(url + "#banlist")
        missing.locator(".banlist-group").first.wait_for()
        assert missing.locator('#sort [value="compare"]').count() == 0
        assert missing.locator("#out .ygo-item").count() == len(FORMAT_VALUES["TCG"])
        assert not errors, errors
    finally:
        missing.close()
    print(f"Verified exact TCG/OCG restriction differences, absent entries, search, Back and unavailable list ({'phone' if mobile else 'desktop'})")


def check_banlist_research_link(page, url, mobile=False):
    """Copy a public list view, restore its exact filters, and keep separate visits."""
    other = page.context.new_page()
    errors = []
    other.on("pageerror", lambda error: errors.append(str(error)))
    other.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    activate = lambda el: el.tap() if mobile else el.press("Enter")
    try:
        other.goto(url + "#banlist")
        sort, query, share = other.locator("#sort"), other.locator("#q"), other.locator("#banlist-link")
        sort.wait_for()
        assert share.is_hidden()
        # Share a card listed only in TCG while researching OCG differences.
        id1 = next(cid for cid in FORMAT_VALUES["TCG"] if cid not in FORMAT_VALUES["OCG"] and cid in CARD_BY_ID)
        activate(other.locator('[data-fmt="OCG"]'))
        sort.select_option("compare")
        query.fill(str(id1))
        card = other.locator(f'#out a[data-card="{id1}"]')
        card.wait_for()
        assert other.locator("#out .ygo-item").count() == 1
        assert other.locator('.banlist-group[data-limit="unlisted"]').is_visible()
        assert share.bounding_box()["height"] >= 44
        fits(other, "filtered ban-list link")
        other.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {writeText: async text => { window.__copied = text; }}})")
        activate(share)
        other.locator("#banlist-link", has_text="Copied").wait_for()
        copied = other.evaluate("window.__copied")
        assert copied == url + f"#banlist/filters?fmt=OCG&sort=compare&q={id1}"
        expected = other.locator("#out").inner_text()
        other.goto(url + "#home")
        other.goto(copied)
        other.wait_for_url("**#banlist")
        assert query.input_value() == str(id1) and sort.input_value() == "compare"
        assert other.locator("#out").inner_text() == expected
        activate(card)
        other.locator(".card-page h1").wait_for()
        activate(other.locator(".back"))
        other.wait_for_url("**#banlist")
        assert card.is_visible() and query.input_value() == str(id1)
        # Open a new visit to a different format, then use browser history.
        id2 = next(cid for cid in FORMAT_VALUES["Genesys"] if cid in CARD_BY_ID)
        other.goto(url + "#home")
        other.goto(url + f"#banlist/filters?fmt=Genesys&q={id2}")
        other.wait_for_url("**#banlist")
        assert other.locator('[data-fmt="Genesys"]').get_attribute("aria-pressed") == "true"
        assert query.input_value() == str(id2) and sort.input_value() == ""
        assert other.locator(f'#out a[data-card="{id2}"]').is_visible()
        other.go_back()
        other.wait_for_url("**#home")
        other.go_back()
        other.wait_for_url("**#banlist")
        assert query.input_value() == str(id1) and sort.input_value() == "compare" and card.is_visible()
        other.go_forward()
        other.wait_for_url("**#home")
        other.go_forward()
        other.wait_for_url("**#banlist")
        assert query.input_value() == str(id2) and sort.input_value() == ""
        other.goto(url + "#home")
        other.goto(url + "#banlist/filters?fmt=Genesys&sort=compare&q=%3Cimg%3E")
        other.wait_for_url("**#banlist")
        assert sort.input_value() == "" and query.input_value() == "<img>"
        assert other.locator("#out .ygo-item").count() == 0
        assert not errors, errors
        print(f"Verified shareable ban-list format, comparison, search and independent visits ({'phone' if mobile else 'desktop'})")
    finally:
        other.close()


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
    # Most played ranks only listed cards by their share of recent decks, and survives opening one.
    page.locator("#sort").select_option("played")
    tiles = page.locator(".banlist-played .ygo-item")
    for fmt in ("OCG", "Genesys", "TCG"):
        page.locator(f'[data-fmt="{fmt}"]').click()
        tiles.first.wait_for()
        ids = tiles.evaluate_all("ts => ts.map(t => Number(t.dataset.card))")
        assert len(ids) == len(set(ids)) and set(ids) <= set(FORMAT_VALUES[fmt])
        # Derive the exact inclusive 30-day window of this format, including copies only as tie breakers.
        records = [d for d in DECK_DATA["decks"] if DECK_DATA["events"][d[1]][2] == fmt
                   and DECK_DATA["events"][d[1]][1]]
        end = max(DECK_DATA["events"][d[1]][1] for d in records)
        start = (datetime.fromisoformat(end) - timedelta(days=29)).date().isoformat()
        cohort = [d for d in records if start <= DECK_DATA["events"][d[1]][1] <= end]
        seen, copies = Counter(), Counter()
        for d in cohort:
            one = Counter()
            for part in d[8:11]:
                for cid, n in zip(part[::2], part[1::2]):
                    one[CARD_DATA["aliases"].get(str(cid), cid)] += n
            seen.update(one.keys()); copies.update(one)
        ranked = sorted((i for i in seen if i in FORMAT_VALUES[fmt] and i in CARD_BY_ID),
                        key=lambda i: (-seen[i], -copies[i], i))
        assert ids == ranked, (fmt, ids[:5], ranked[:5])
        total = len(cohort)
        labels = ["<1%" if seen[i] / total < .01 else f"{int(seen[i] / total * 100 + .5)}%" for i in ranked]
        assert tiles.locator(".ygo-rank").all_inner_texts() == labels, fmt
        shares = [0 if s == "<1%" else int(s[:-1]) for s in labels]
        assert shares == sorted(shares, reverse=True) and 0 < shares[0] <= 100
        a, b = datetime.fromisoformat(start), datetime.fromisoformat(end)
        start_label = f"{a.strftime('%b')} {a.day}" + (f", {a.year}" if a.year != b.year else "")
        end_label = f"{b.strftime('%b')} {b.day}, {b.year}"
        sample = f"{start_label}–{end_label} · share of {total:,} decks"
        caption = page.locator(".list-played-samples")
        assert sample in caption.inner_text(), (fmt, caption.inner_text())
        page.locator("#q").fill(str(ranked[0]))
        assert tiles.evaluate_all("ts => ts.map(t => Number(t.dataset.card))") == [ranked[0]]
        assert tiles.locator(".ygo-rank").inner_text() == labels[0]
        assert sample in caption.inner_text(), "search must not change denominator"
        page.locator("#q").fill("no such card")
        assert not tiles.count() and sample in caption.inner_text(), "empty results keep sample"
        page.locator("#q").fill("")
        assert tiles.evaluate_all("ts => ts.map(t => Number(t.dataset.card))") == ranked
        assert page.locator(".list-jump, .list-point-picker").count() == 0
        fits(page, f"{fmt} most played listed cards")
    # What changed counts the same decks on its own, 60 days each side of the list.
    page.locator("#sort").select_option("drops")
    checked = 0
    for fmt in ("OCG", "Genesys", "TCG"):
        page.locator(f'[data-fmt="{fmt}"]').click()
        begins = datetime.fromisoformat(FORMAT_LISTS[fmt]["effective"])
        sides, types = ([], []), (Counter(), Counter())
        for deck in DECK_DATA["decks"]:
            _name, day, deck_fmt = DECK_DATA["events"][deck[1]]
            age = (datetime.fromisoformat(day) - begins).days
            if deck_fmt == fmt and -60 <= age < 60:
                sides[age >= 0].append({CARD_DATA["aliases"].get(str(cid), cid) for part in deck[8:11] for cid in part[::2]})
                types[age >= 0][deck[3]] += 1
        sample_caption = page.locator(".list-samples")
        before_count, after_count = map(len, sides)
        expected_samples = f"{before_count:,} deck{'s' if before_count != 1 else ''} before · {after_count:,} deck{'s' if after_count != 1 else ''} after"
        assert expected_samples in sample_caption.inner_text(), (fmt, sample_caption.inner_text())
        assert "Recorded deck share" in sample_caption.inner_text()
        fits(page, f"{fmt} sample counts")
        if min(map(len, sides)) < 10:
            assert "Not enough" in page.locator("#out [role=status]").inner_text()
            assert "Not proof of cause" not in sample_caption.inner_text()
            continue
        assert "Not proof of cause" in sample_caption.inner_text()
        checked += 1
        tiles.first.wait_for()
        for title, way in (("Played less", -1), ("Played more", 1)):
            moves = {}
            for name in (types[0] | types[1]).keys() - {"Unknown"}:
                before, after = (seen[name] / len(side) for seen, side in zip(types, sides))
                if way * (after - before) >= .02 and types[0][name] + types[1][name] >= 3:
                    moves[name] = way * (after - before)
            names = page.locator(".list-moves .compare-group").filter(has_text=title).locator("a").all_inner_texts()
            assert len(names) == min(5, len(moves)) and set(names) <= set(moves), (fmt, title, names)
            assert [round(moves[n], 9) for n in names] == [round(x, 9) for x in sorted(moves.values(), reverse=True)[:5]], (fmt, title)
        falls = {}
        for cid in FORMAT_VALUES[fmt]:
            before, after = (sum(cid in deck for deck in side) / len(side) for side in sides)
            if cid in CARD_BY_ID and before - after >= .05:
                falls[cid] = (before, after)
        ids = tiles.evaluate_all("ts => ts.map(t => Number(t.dataset.card))")
        assert len(ids) == len(falls) and set(ids) == set(falls), fmt
        sizes = [falls[cid][0] - falls[cid][1] for cid in ids]
        assert all(a >= b - 1e-9 for a, b in zip(sizes, sizes[1:])), fmt
        before, after = falls[ids[0]]
        mark = tiles.first.locator(".usage-label")
        assert mark.inner_text().startswith(f"{int(before * 100 + .5)}% → "), mark.inner_text()
        assert mark.get_attribute("aria-label").startswith(f"From {int(before * 100 + .5)}% to ")
        assert page.locator(".banlist-drops .usage-label").evaluate_all("""ls => ls.every(l => {
            const a = l.getBoundingClientRect(), b = l.closest('.ygo-name').getBoundingClientRect();
            return a.height > 0 && a.bottom <= b.bottom + 1 && l.scrollWidth <= l.clientWidth + 1; })"""), "numbers cut off"
        fits(page, f"{fmt} what changed")
    assert checked
    page.locator("#q").fill(CARD_BY_ID[ids[0]][1])
    page.locator(".list-moves").wait_for(state="detached")
    assert expected_samples in page.locator(".list-samples").inner_text(), "Card search changed the comparison denominator"
    assert tiles.count() >= 1
    page.locator("#q").fill("")
    page.locator(".list-moves a").first.click()
    page.locator(".type-top").wait_for()
    page.go_back()
    page.locator(".list-moves").wait_for()
    page.locator("#sort").select_option("played")
    tiles.first.wait_for()
    first = tiles.first
    assert first.get_attribute("title") == first.locator(".ygo-name").inner_text()
    first.click()
    page.locator(".card-page").wait_for()
    page.go_back()
    tiles.first.wait_for()
    assert page.locator("#sort").input_value() == "played"
    page.locator("#q").fill("no such card")
    assert "No recent TCG decks" in page.locator("#out [role=status]").inner_text()
    page.locator("#q").fill("")
    page.locator("#sort").select_option("")
    page.locator(".banlist-group").first.wait_for()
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
                    assert qty > 0 and format_value("TCG", cid, raw if raw is not None else 3) > 0
        assert quantities, "the sample deck has cards"
        for cid, qty in quantities.items():
            raw = CARD_BY_ID.get(cid, [None]*12)[9]
            assert qty <= format_value("TCG", cid, raw if raw is not None else 3)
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



def check_quick_search(page, url, mobile=False):
    """The menu's search finds things from a page without its own search, and leaves that page alone when closed."""
    open_screen(page, url, "#card/97268402", ".card-page")
    button, dialog, box, rows = page.locator("#quick-open"), page.locator("#quick"), page.locator("#quick-find"), page.locator("#quick-out a.quick-row")
    if mobile:
        button.click()
    else:
        page.locator("#view").focus()
        page.keyboard.press("/")
    assert dialog.is_visible() and page.evaluate("document.activeElement.id") == "quick-find"
    box.fill("ash blossom joyous")
    assert rows.count() == 1 and rows.first.get_attribute("href") == "#card/14558127"
    box.fill("ash blosom")
    assert page.locator("#quick-out h2").all_text_contents() == ["Did you mean"]
    box.fill("<b>zzzzqq")
    assert rows.count() == 0 and page.locator("#quick-out").inner_text() == "No matches."
    fits(page, "quick search")
    page.keyboard.press("Escape")
    assert not dialog.is_visible() and page.url.endswith("#card/97268402")
    assert page.evaluate("document.activeElement.id") == ("quick-open" if mobile else "view")
    button.click()
    box.fill("angelechy")
    first, second = (rows.nth(i).get_attribute("href") for i in range(2))
    assert first == "#type/TCG/Angelechy"
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    assert page.evaluate("document.activeElement.getAttribute('href')") == second
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowUp")
    assert page.evaluate("document.activeElement.id") == "quick-find"
    page.keyboard.press("Enter")
    page.wait_for_function("location.hash === '#type/TCG/Angelechy'")
    assert not dialog.is_visible() and page.evaluate("scrollY") == 0
    # A player only appears inside tournaments, so the tournament opens on that search.
    player = max((d[2] for d in DECK_DATA["decks"] if d[2] and " " in d[2]), key=len)
    button.click()
    box.fill(player)
    if rows.count() and rows.first.get_attribute("href").startswith("#event/"):
        rows.first.click()
        page.locator(".event-heading").wait_for()
        field = page.locator("#event-find")
        assert not field.count() or field.input_value() == player
        button.click()
    box.fill("dragon")
    page.locator(".quick-all").click()
    page.locator("#find").wait_for()
    assert page.locator("#find").input_value() == "dragon"
    # Home already has this search, so the button goes to it.
    button.click()
    assert not dialog.is_visible() and page.evaluate("document.activeElement.id") == "find"
    page.locator("#find").fill("")
    print(f"Verified search from any page ({'mobile' if mobile else 'desktop'})")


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
    # Placement cutoffs are cumulative recorded finish groups, never guessed exact places.
    def result_rank(raw):
        p = (raw or "").lower()
        if p in ("winner", "champion"): return 1
        if p in ("runner-up", "finalist"): return 2
        m = re.fullmatch(r"(?:top |standing )([1-9]\d*)|([1-9]\d*)(?:st|nd|rd|th) place", p)
        return int(m.group(1) or m.group(2)) if m else float("inf")

    placement = page.get_by_role("combobox", name="Placement")
    assert placement.input_value() == "0"
    cuts = [4, 8, 16, 32, 64, 128]
    selected_cuts = []
    last_count = 0
    for n in cuts:
        count = sum(result_rank(d[4]) <= n for d in decks)
        if last_count < count < total:
            selected_cuts.append(n)
        last_count = count
    assert placement.locator("option").evaluate_all("els => els.map(e => Number(e.value))") == [0] + selected_cuts
    for n in selected_cuts:
        if mobile: placement.select_option(str(n))
        else:
            placement.focus()
            page.keyboard.press("ArrowDown")
        assert placement.input_value() == str(n)
        allowed = {f"#deck/{d[0]}" for d in decks if result_rank(d[4]) <= n}
        assert rows.evaluate_all("els => els.map(e => e.getAttribute('href'))") == [href for href in original if href in allowed]
        assert page.locator("#event-matches").inner_text() == f"{len(allowed)} of {total} decks"
        assert page.locator(".event-heading .spread a").evaluate_all("els => els.map(e => e.getAttribute('href'))") == archetypes
        fits(page, "placement filtered tournament results")
    cutoff = selected_cuts[0]
    placement.select_option(str(cutoff))
    # Combine with an exact player query; Back restores both controls.
    player = next(d[2] for d in decks if result_rank(d[4]) <= cutoff and d[2])
    box.fill(player)
    allowed = {f"#deck/{d[0]}" for d in decks if result_rank(d[4]) <= cutoff and matches_text(d, player)}
    assert set(rows.evaluate_all("els => els.map(e => e.getAttribute('href'))")) == allowed
    rows.first.click()
    page.locator(".deck-header").wait_for()
    page.locator(".back").click()
    placement.wait_for()
    assert placement.input_value() == str(cutoff) and box.input_value() == player
    assert set(rows.evaluate_all("els => els.map(e => e.getAttribute('href'))")) == allowed
    box.fill("zzzzzz-not-a-deck-000000")
    assert rows.count() == 0
    assert page.locator("#event-matches").inner_text() == "No matching decks."
    box.fill("")
    assert placement.input_value() == str(cutoff)
    # A deliberately opened global event search resets the local cutoff so it
    # cannot hide an advertised matching list.
    open_screen(page, url, "#events", "#q")
    fmt = DECK_DATA["events"][event][2]
    page.locator(f'.seg [data-fmt="{fmt}"]').click()
    page.get_by_label("Search events").fill(DECK_DATA["events"][event][0])
    tile = page.locator(f'a.tile[href="#event/{event}"]')
    assert tile.count() == 1 and tile.get_attribute("data-event-query") is not None
    tile.click()
    placement.wait_for()
    assert placement.input_value() == "0"
    box.fill("")
    assert rows.evaluate_all("els => els.map(e => e.getAttribute('href'))") == original
    assert page.locator("#event-matches").inner_text() == ""
    # A simpler event with one finish group doesn't get a redundant selector.
    one = next(i for i, n in counts.items() if n == 1)
    open_screen(page, url, f"#event/{one}", ".event-heading")
    assert page.locator("#event-placement").count() == 0
    assert rows.count() == 1
    print(f"Verified event-specific player and deck search, cumulative recorded placement cutoffs, Back and clearing ({'phone' if mobile else 'desktop'})")


def check_event_result_link(page, url, mobile=False):
    counts = Counter(d[1] for d in DECK_DATA["decks"])
    event = counts.most_common(1)[0][0]
    open_screen(page, url, f"#event/{event}", "#event-find")
    box = page.locator("#event-find")
    cut = page.locator("#event-placement")
    cards = page.locator("#event-cards")
    link = page.locator("#event-link")
    # Clear previous in-memory visits, if this test follows other event checks.
    box.fill("")
    cut.select_option("0")
    if cards.evaluate("el => el.open"):
        cards.locator("summary").click()
    link.wait_for(state="hidden")
    page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {writeText: async text => { window.__eventCopied = text; }}})")
    # A query and valid finish produce the exact same result rows and card shares
    # after opening a copied URL in a fresh page, not just the original state.
    cut_value = cut.locator("option").nth(1).get_attribute("value")
    cut.select_option(cut_value)
    rows = page.locator("#event-results a.tile.row")
    assert rows.count()
    query = rows.first.locator("b").inner_text().split(" · ")[-1]
    box.fill(query)
    assert rows.count()
    cards.locator("summary").click()
    cards.locator('[data-section="extra"]').click()
    assert cards.locator('[data-section="extra"]').get_attribute("aria-pressed") == "true"
    expected = rows.evaluate_all("els => els.map(e => e.getAttribute('href'))")
    expected_cards = cards.locator(".ygo-item").evaluate_all("els => els.map(e => [e.getAttribute('href'), e.innerText])")
    count_status = page.locator("#event-matches").inner_text()
    assert link.is_visible() and link.bounding_box()["height"] >= 44
    fits(page, "share filtered event")
    if mobile:
        link.tap()
    else:
        link.focus()
        page.keyboard.press("Enter")
    page.locator("#event-link", has_text="Copied").wait_for()
    copied = page.evaluate("window.__eventCopied")
    assert copied.startswith(url + f"#event/{event}/filters?")
    fresh = page.context.new_page()
    errors = []
    fresh.on("pageerror", lambda error: errors.append(str(error)))
    fresh.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    try:
        fresh.goto(copied)
        fresh.locator("#event-find").wait_for()
        assert fresh.locator("#event-find").input_value() == query
        assert fresh.locator("#event-placement").input_value() == cut_value
        assert fresh.locator("#event-cards").evaluate("el => el.open")
        assert fresh.locator('#event-cards [data-section="extra"]').get_attribute("aria-pressed") == "true"
        assert fresh.locator("#event-results a.tile.row").evaluate_all("els => els.map(e => e.getAttribute('href'))") == expected
        assert fresh.locator("#event-cards .ygo-item").evaluate_all("els => els.map(e => [e.getAttribute('href'), e.innerText])") == expected_cards
        assert fresh.locator("#event-matches").inner_text() == count_status
        assert fresh.url.endswith(f"#event/{event}")
        fresh.locator("#event-results a.tile.row").first.click()
        fresh.locator(".deck-header").wait_for()
        fresh.locator(".back").click()
        fresh.locator("#event-find").wait_for()
        assert fresh.locator("#event-find").input_value() == query
        assert fresh.locator("#event-placement").input_value() == cut_value
        # Untrusted filter values don't silently carry old state or render markup.
        fresh.goto(url + f"#event/{event}/filters?q=%3Cimg%3E%26%2B%23%2F%25&finish=999&section=bad")
        fresh.locator("#event-find").wait_for()
        assert fresh.locator("#event-find").input_value() == "<img>&+#/%"
        assert fresh.locator("#event-placement").input_value() == "0"
        assert not fresh.locator("#event-cards").evaluate("el => el.open")
        assert fresh.locator("#event-results a.tile.row").count() == 0
        assert fresh.locator("#event-matches").inner_text() == "No matching decks."
        fresh.locator("#event-find").fill("")
        assert fresh.locator("#event-link").is_hidden()
        fits(fresh, "shared event restored")
        assert not errors, errors
    finally:
        fresh.close()
    box.fill("")
    cut.select_option("0")
    cards.locator("summary").click()
    link.wait_for(state="hidden")
    print(f"Verified exact shared event filters, fresh visit, Back and invalid link values ({'phone' if mobile else 'desktop'})")



def check_event_visit_history(page, url, mobile=False):
    """Later visits to the same event cannot change earlier Back/Forward research."""
    counts = Counter(d[1] for d in DECK_DATA["decks"])
    event = counts.most_common(1)[0][0]
    route = f"#event/{event}"
    other = page.context.new_page()
    errors = []
    other.on("pageerror", lambda error: errors.append(str(error)))
    other.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    try:
        other.goto(url + route)
        box = other.locator("#event-find")
        box.wait_for()
        cut = other.locator("#event-placement")
        cards = other.locator("#event-cards")
        rows = other.locator("#event-results a.tile.row")
        capture = lambda: (box.input_value(), cut.input_value(), cards.evaluate("e => e.open"),
            cards.locator('[aria-pressed="true"]').get_attribute("data-section"),
            rows.evaluate_all("els => els.map(e => e.getAttribute('href'))"),
            cards.locator(".ygo-item").evaluate_all("els => els.map(e => [e.getAttribute('href'), e.innerText])"))
        cutoff = cut.locator("option").nth(1).get_attribute("value")
        cut.select_option(cutoff)
        query = rows.first.locator("b").inner_text().split(" · ")[-1]
        box.fill(query)
        cards.locator("summary").click()
        extra = cards.locator('[data-section="extra"]')
        extra.tap() if mobile else extra.press("Enter")
        first = capture()
        assert first[0:4] == (query, cutoff, True, "extra") and first[4]
        fits(other, "first event visit")
        # Open a distinct shared visit of that exact tournament.
        other.goto(url + "#home")
        other.locator("#find").wait_for()
        other.goto(url + route + "/filters?q=zzzzzz-no-such-player-000&section=side")
        box.wait_for()
        second = capture()
        assert second[0:4] == ("zzzzzz-no-such-player-000", "0", True, "side")
        assert not second[4] and not second[5]
        assert other.url.endswith(route)
        other.go_back(); other.locator("#find").wait_for()
        other.go_back(); box.wait_for()
        assert capture() == first
        other.go_forward(); other.locator("#find").wait_for()
        other.go_forward(); box.wait_for()
        assert capture() == second
        # Editing the newer visit still leaves its predecessor intact.
        box.fill("")
        assert rows.count() == counts[event]
        changed = capture()
        other.go_back(); other.locator("#find").wait_for()
        other.go_back(); box.wait_for()
        assert capture() == first
        other.go_forward(); other.locator("#find").wait_for()
        other.go_forward(); box.wait_for()
        assert capture() == changed
        fits(other, "second event visit")
        assert not errors, errors
    finally:
        other.close()
    print(f"Verified independent tournament Back/Forward visits and exact filter cohorts ({'phone' if mobile else 'desktop'})")


def check_event_scroll_visits(page, url, mobile=False):
    """Back and Forward keep the viewport of each visit to the same tournament."""
    event = Counter(d[1] for d in DECK_DATA["decks"]).most_common(1)[0][0]
    name = DECK_DATA["events"][event][0]
    route = f"#event/{event}"
    other = page.context.new_page()
    errors = []
    other.on("pageerror", lambda error: errors.append(str(error)))
    other.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    def scroll_to(y):
        other.evaluate("y => scrollTo(0, y)", y)
        # Let the scroll event run before changing routes.
        other.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        assert abs(other.evaluate("scrollY") - y) <= 4
    def at(y):
        other.wait_for_function("y => Math.abs(scrollY - y) <= 8", arg=y, timeout=5000)
    try:
        other.goto(url + route)
        other.locator("#event-results .tile").last.wait_for(state="attached")
        scroll_to(800)
        nav = other.locator('nav a[href="#events"]')
        nav.tap() if mobile else nav.press("Enter")
        other.locator("#q").fill(name)
        link = other.locator(f'a[href="{route}"]').first
        link.tap() if mobile else link.press("Enter")
        other.locator("#event-results .tile").last.wait_for(state="attached")
        at(0)  # A deliberately opened new visit starts at the top.
        # Move and leave in the same task: WebKit can dispatch popstate
        # before the pending scroll event. The departing visit still needs 1500.
        departure = other.evaluate("() => { scrollTo(0, 1500); const y = scrollY; history.back(); return y; }")
        assert abs(departure - 1500) <= 4
        other.locator("#q").wait_for()
        other.go_back(); other.locator("#event-results .tile").last.wait_for(state="attached")
        at(800)
        other.go_forward(); other.locator("#q").wait_for()
        other.go_forward(); other.locator("#event-results .tile").last.wait_for(state="attached")
        at(1500)
        # A shared visit can normalize to the exact same hash as its predecessor.
        other.goto(url + route + "/filters?section=extra")
        other.locator('#event-cards [data-section="extra"][aria-pressed="true"]').wait_for()
        assert other.url.endswith(route)
        scroll_to(300)
        other.go_back()
        other.wait_for_function("!document.getElementById('event-cards').open")
        at(1500)
        other.go_forward()
        other.locator('#event-cards [data-section="extra"][aria-pressed="true"]').wait_for()
        at(300)
        fits(other, "tournament visit scroll")
        assert not errors, errors
    finally:
        other.close()
    print(f"Verified independent same-tournament scroll history ({'phone' if mobile else 'desktop'})")


def check_card_scroll_visits(page, url, mobile=False):
    """A fresh card starts at the top, and deeper and zero offsets stay separate."""
    ash = next(c for c in CATALOG if c[1] == "Ash Blossom & Joyous Spring")
    route = f"#card/{ash[0]}"
    other = page.context.new_page()
    errors = []
    other.on("pageerror", lambda error: errors.append(str(error)))
    other.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    activate = lambda el: el.tap() if mobile else el.press("Enter")
    def loaded():
        other.wait_for_url("**" + route)
        other.locator(".card-page h1").wait_for()
        other.wait_for_function("document.getElementById('t').textContent !== 'Loading card text…'")
        other.locator("#market-card-current").wait_for()
    def at(y):
        other.wait_for_function("y => Math.abs(scrollY - y) <= 8", arg=y, timeout=5000)
    try:
        other.goto(url + "#cards")
        other.locator("#q").fill(ash[1])
        item = other.locator(f'#out [data-card="{ash[0]}"]')
        activate(item)
        loaded()
        at(0)
        activate(other.locator('nav a[href="#cards"]'))
        other.locator("#q").wait_for()
        activate(item)
        loaded()
        at(0)
        other.evaluate("scrollTo(0, 900)")
        other.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        at(900)
        other.go_back(); other.locator("#q").wait_for()
        other.go_back(); loaded(); at(0)
        other.go_forward(); other.locator("#q").wait_for()
        other.go_forward(); loaded(); at(900)
        fits(other, "card visit scroll")
        assert not errors, errors
    finally:
        other.close()
    print(f"Verified zero and deep scroll history for repeated card visits ({'phone' if mobile else 'desktop'})")


def check_deck_step_scroll_visits(page, url, mobile=False):
    """Replacing a deck with an arrow does not erase an older visit to that deck."""
    event = Counter(d[1] for d in DECK_DATA["decks"]).most_common(1)[0][0]
    name = DECK_DATA["events"][event][0]
    route = f"#event/{event}"
    other = page.context.new_page()
    errors = []
    other.on("pageerror", lambda error: errors.append(str(error)))
    other.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    activate = lambda el: el.tap() if mobile else el.press("Enter")
    def at(y):
        other.wait_for_function("y => Math.abs(scrollY - y) <= 8", arg=y, timeout=5000)
    def scroll_to(y):
        other.evaluate("y => scrollTo(0, y)", y)
        other.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        at(y)
    def deck_ready(href):
        other.wait_for_url("**" + href)
        other.locator(".deck-header").wait_for()
    try:
        other.goto(url + route)
        rows = other.locator("#event-results .tile.row")
        rows.first.wait_for()
        first, second = (rows.nth(i).get_attribute("href") for i in (0, 1))
        activate(rows.first); deck_ready(first); scroll_to(700)
        activate(other.locator('nav a[href="#events"]'))
        other.locator("#q").fill(name)
        activate(other.locator(f'a[href="{route}"]').first)
        rows.nth(1).wait_for()
        activate(rows.nth(1)); deck_ready(second)
        activate(other.locator('.deck-steps [data-step="-1"]'))
        deck_ready(first); at(0); scroll_to(1200)
        other.go_back(); rows.first.wait_for()
        other.go_back(); other.locator("#q").wait_for()
        other.go_back(); deck_ready(first); at(700)
        other.go_forward(); other.locator("#q").wait_for()
        other.go_forward(); rows.first.wait_for()
        other.go_forward(); deck_ready(first); at(1200)
        fits(other, "deck arrow history")
        assert not errors, errors
    finally:
        other.close()
    print(f"Verified arrow replacement keeps older deck visits ({'phone' if mobile else 'desktop'})")


def check_event_types(page, url, mobile=False):
    """A big tournament's bars and folded list name every recorded deck type once, with the right counts."""
    names = lambda i: Counter(d[3] for d in DECK_DATA["decks"] if d[1] == i and d[3] != "Unknown")
    big = next(d[1] for d in DECK_DATA["decks"] if DECK_DATA["events"][d[1]][0] == "YCS Bologna")
    read = "els => els.map(e => [e.querySelector('span')?.textContent ?? e.firstChild.textContent.trim(), +(e.querySelector('b')?.textContent ?? 1)])"
    open_screen(page, url, f"#event/{big}", ".event-types")
    heading = page.locator(".event-heading")
    bars = heading.locator(".event-types a").evaluate_all(read)
    assert [n for _, n in bars] == sorted(names(big).values(), reverse=True)[:5], bars
    assert not heading.locator(".spread").is_visible()
    heading.locator("summary").click()
    rest = heading.locator(".spread a").evaluate_all(read)
    assert dict(map(tuple, bars + rest)) == dict(names(big)) and len(bars + rest) == len(names(big))
    fits(page, "tournament deck types")
    heading.locator(".event-types a").first.click()
    page.locator(".sample-section").first.wait_for()
    assert bars[0][0] in page.locator("#view h2").first.inner_text()
    # A small one keeps its short list as it was.
    small = next(i for i in range(len(DECK_DATA["events"])) if 2 <= len(names(i)) <= 6)
    open_screen(page, url, f"#event/{small}", ".event-heading .spread a")
    assert page.locator(".event-types, .event-heading details").count() == 0
    print(f"Verified a tournament's deck types ({'phone' if mobile else 'desktop'})")


def check_event_cards(page, url, mobile=False):
    """A tournament's most played cards match the searched decks, section and finish; Back restores the panel."""
    decks = [d for d in DECK_DATA["decks"] if DECK_DATA["events"][d[1]][0] == "YCS Bologna"]
    event = decks[0][1]

    def expected(rows, parts, limit=16):
        played, copies = {}, {}
        for row in rows:
            here = {}
            for part in parts:
                for card, n in zip(row[part][::2], row[part][1::2]):
                    card = CARD_DATA["aliases"].get(str(card), card)  # other artworks are the same card
                    here[card] = here.get(card, 0) + n
            for card, n in here.items():
                played[card] = played.get(card, 0) + 1
                copies[card] = copies.get(card, 0) + n
        top = sorted(played, key=lambda c: (-played[c], -copies[c], c))[:limit]
        return [(str(c), f"{played[c]} of {len(rows)} deck{'' if len(rows) == 1 else 's'}") for c in top]

    def shown():
        return [tuple(x) for x in panel.locator(".ygo-item").evaluate_all("els => els.map(e => [e.dataset.card, e.querySelector('.usage-label').textContent])")]

    open_screen(page, url, f"#event/{event}", "#event-cards")
    panel = page.locator("#event-cards")
    assert panel.locator(".ygo-item").count() == 0, "closed until asked for"
    more = panel.locator("#event-more")
    assert more.is_hidden()
    panel.locator("summary").click()
    panel.locator(".ygo-item").first.wait_for()
    assert shown() == expected(decks, (8, 9, 10))
    assert more.inner_text() == "Show 32 more"
    if mobile:
        more.tap()
    else:
        more.focus()
        page.keyboard.press("Enter")
    assert shown() == expected(decks, (8, 9, 10), 48)
    if not mobile:
        assert panel.locator(".ygo-item").nth(16).evaluate("e => document.activeElement === e")
    # A newly revealed card returns to this exact expanded visit.
    panel.locator(".ygo-item").nth(16).click()
    page.locator(".card-page").wait_for()
    page.locator(".btn.back").click()
    panel.locator(".ygo-item").first.wait_for()
    assert shown() == expected(decks, (8, 9, 10), 48)
    assert more.inner_text() == "Show 32 more"
    # New visit starts at the compact default, older history entry still has 48.
    open_screen(page, url, "#events", ".tile")
    open_screen(page, url, f"#event/{event}", "#event-cards")
    assert shown() == expected(decks, (8, 9, 10))
    page.go_back()
    page.wait_for_url("**#events")
    page.go_back()
    panel.locator(".ygo-item").first.wait_for()
    assert shown() == expected(decks, (8, 9, 10), 48)
    panel.get_by_role("button", name="Side", exact=True).click()
    assert shown() == expected(decks, (10,))
    side_full = expected(decks, (10,), None)
    for limit in range(48, len(side_full) + 32, 32):
        before = len(shown())
        assert more.inner_text() == f"Show {min(32, len(side_full) - before)} more"
        more.click()
        assert shown() == side_full[:limit]
    assert shown() == side_full and more.is_hidden()
    fits(page, "event cards")
    page.locator("#event-placement").select_option("8")
    top8 = [d for d in decks if re.fullmatch(r"(?i)winner|champion|runner-up|finalist|(top|standing) [1-8]|[1-8](st|nd|rd|th) place", d[4] or "")]
    assert shown() == expected(top8, (10,)), "follows the finish and resets the visible count"
    assert more.is_visible() == (len(expected(top8, (10,), None)) > 16)
    # Independent oracle: search by known card ID in any recorded section; its
    # matching lists, not only the selected section, determine the denominator.
    def ids(row):
        return {CARD_DATA["aliases"].get(str(code), code) for part in row[8:11] for code in part[::2]}
    card = next(c for c in sorted(set.union(*(ids(d) for d in top8))) if 0 < sum(c in ids(d) for d in top8) < len(top8)
                and c in CARD_BY_ID and any(c in ids(d) for d in decks if d not in top8))
    matched = [d for d in top8 if card in ids(d)]
    all_matched = [d for d in decks if card in ids(d)]
    box = page.locator("#event-find")
    box.fill(str(card))
    assert shown() == expected(matched, (10,)), "search intersects placement and section"
    assert page.locator("#event-results .tile").count() == len(matched)
    panel.get_by_role("button", name="Main", exact=True).click()
    assert shown() == expected(matched, (8,))
    page.locator("#event-placement").select_option("0")
    assert shown() == expected(all_matched, (8,)), "clearing finish preserves search"
    page.locator("#event-placement").select_option("8")
    panel.get_by_role("button", name="Side", exact=True).click()
    assert shown() == expected(matched, (10,))
    panel.locator(".ygo-item").first.click()
    page.locator(".card-page").wait_for()
    page.locator(".btn.back").click()
    panel.locator(".ygo-item").first.wait_for()
    assert box.input_value() == str(card)
    assert shown() == expected(matched, (10,)) and panel.get_by_role("button", name="Side", exact=True).get_attribute("aria-pressed") == "true"
    box.fill("zz-no-such-deck-zz")
    assert not shown() and panel.locator(".caption").inner_text() == "No matching decks."
    assert more.is_hidden()
    assert page.locator("#event-results .tile").count() == 0
    panel.locator("summary").click()
    box.fill("")
    panel.locator("summary").click()
    panel.locator(".ygo-item").first.wait_for()
    assert shown() == expected(top8, (8, 9, 10)), "reopening uses the current search and default section"

    # A known player with an empty Side Deck should not appear as an empty
    # search result: the list matches, but that section contains no cards.
    empty_event, player = next((i, d[2]) for i in range(len(DECK_DATA["events"]))
                               if DECK_DATA["events"][i][0] == "Farfa's Genesys Open (BETB)"
                               for d in DECK_DATA["decks"] if d[1] == i and d[2] == "Vanchaca" and not d[10])
    open_screen(page, url, f"#event/{empty_event}", "#event-cards")
    page.locator("#event-find").fill(player)
    panel.locator("summary").click()
    panel.locator(".ygo-item").first.wait_for()
    assert page.locator("#event-results .tile").count() == 1
    panel.get_by_role("button", name="Side", exact=True).click()
    assert not shown() and panel.locator(".caption").inner_text() == "No cards in this section."
    assert more.is_hidden()
    fits(page, "empty event card section")
    small = next(i for i in range(len(DECK_DATA["events"])) if sum(d[1] == i for d in DECK_DATA["decks"]) == 7)
    open_screen(page, url, f"#event/{small}", "#event-results .tile")
    assert page.locator("#event-cards").count() == 0
    print(f"Verified all tournament card ranks, progressive disclosure, exact counts and visit/filter resets ({'phone' if mobile else 'desktop'})")


def check_multi_term_deck_search(page, url, mobile=False):
    """Search terms must match the same recorded list, even across sections."""
    from urllib.parse import urlencode
    aliases = CARD_DATA["aliases"]
    ids = lambda d: {aliases.get(str(code), code) for part in d[8:11] for code in part[::2]}
    ash, droll = 14558127, 94145021
    query = "Ash Blossom + Droll & Lock Bird"
    decks, events = DECK_DATA["decks"], DECK_DATA["events"]
    event = next(i for i, e in enumerate(events) if e == ["YCS Bologna", "2026-12-05", "TCG"])
    all_rows = [d for d in decks if d[1] == event]
    matching = {d[0] for d in all_rows if {ash, droll} <= ids(d)}
    assert 0 < len(matching) < len(all_rows)
    fresh = page.context.new_page()
    errors = []
    fresh.on("pageerror", lambda error: errors.append(str(error)))
    fresh.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    def activate(el):
        el.tap() if mobile else el.press("Enter")
    def check_hint(box):
        assert box.get_attribute("aria-describedby") == "multi-search-hint"
        assert fresh.locator("#multi-search-hint").inner_text() == "Join terms: Ash + Droll"
        fits(fresh, "multi-term search")
    try:
        open_screen(fresh, url, "#events", "#q")
        activate(fresh.locator('[data-fmt="TCG"]'))
        box = fresh.get_by_label("Search events", exact=True)
        check_hint(box)
        q = "YCS Bologna + " + query
        box.fill(q)
        tile = fresh.locator(f'#out a.tile[href="#event/{event}"]')
        assert f"{len(matching)} of {len(all_rows)} decks" in tile.inner_text()
        activate(tile)
        fresh.wait_for_url(f"**#event/{event}")
        box = fresh.locator("#event-find")
        check_hint(box)
        assert box.input_value() == q
        rows = fresh.locator("#event-results a.tile.row")
        list_ids = lambda: set(rows.evaluate_all("els => els.map(e => Number(e.hash.slice(6)))"))
        assert list_ids() == matching
        for term in [query, f"{ash} + {droll}", f"{droll} + {ash}", q]:
            box.fill(term)
            assert list_ids() == matching
            assert fresh.locator("#event-matches").inner_text() == f"{len(matching)} of {len(all_rows)} decks"
        box.fill("Ash Blossom + + Droll")
        assert not list_ids()
        box.fill("Ash Blossom + no-such-term-123456")
        assert not list_ids()
        box.fill("")
        assert len(list_ids()) == len(all_rows)
        box.fill(query)
        activate(rows.first)
        fresh.locator(".deck-header").wait_for()
        activate(fresh.locator(".back"))
        box.wait_for()
        assert box.input_value() == query and list_ids() == matching
        # Existing shared links must preserve the literal plus, not confuse it with
        # URL-encoded spaces. Open the same query independently from a direct link.
        fresh.goto(url + f"#event/{event}/filters?" + urlencode({"q": query}))
        box.wait_for()
        assert box.input_value() == query and list_ids() == matching

        # A deck-type search combines an archetype/event/player term with cards in
        # that same list; keep the original ordering and exact recorded denominator.
        type_name = next(d[3] for d in all_rows if d[0] in matching and d[3] not in ("Unknown", ""))
        route = "#type/TCG/" + quote(type_name, safe="")
        ds = sorted([d for d in decks if events[d[1]][2] == "TCG" and d[3] == type_name],
                    key=lambda d: (events[d[1]][1], d[0]), reverse=True)
        expected = [d[0] for d in ds if {ash, droll} <= ids(d)]
        assert expected
        open_screen(fresh, url, route, "#type-find")
        box = fresh.locator("#type-find")
        check_hint(box)
        fresh.locator("#type-result-period").select_option("all")
        box.fill(query)
        assert fresh.locator("#out .tile").evaluate_all("els => els.map(e => Number(e.hash.slice(6)))") == expected[:12]
        assert fresh.locator("#type-matches").inner_text() == f"{len(expected)} of {len(ds)} decks"
        box.fill(f"{ash} + {droll} + no-such-player-123")
        assert not fresh.locator("#out .tile").count()
        box.fill(query)
        fresh.goto(url + route + "/filters?" + urlencode({"q": query}))
        box.wait_for()
        assert box.input_value() == query
        assert fresh.locator("#out .tile").evaluate_all("els => els.map(e => Number(e.hash.slice(6)))") == expected[:12]
        assert not errors, errors
        print(f"Verified same-list multi-term event and deck-type search ({'mobile' if mobile else 'desktop'})")
    finally:
        fresh.close()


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
    def expected(fmt, kind=None, phrases=("banish 1 dragon",)):
        return {c[0] for c in CATALOG if all(phrase in norm(CARD_TEXT.get(str(c[0]), "")) for phrase in phrases)
                and format_value(fmt, c[0], c[{"TCG":9,"OCG":10,"Genesys":11}[fmt]]) is not None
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
    phrases = ("banish 1 dragon", "graveyard")
    combined = "BANISH 1 DRAGON + graveyard"
    both = expected("OCG", phrases=phrases)
    assert both and both < expected("OCG")
    query.fill(combined)
    assert ids() == both
    query.fill("graveyard + banish 1 dragon")
    assert ids() == both
    page.locator("#kind").select_option("Spells")
    assert ids() == expected("OCG", "Spell", phrases)
    page.locator("#kind").select_option("All cards")
    query.fill("banish 1 dragon + + graveyard")
    assert not ids()
    query.fill("+")
    assert not ids()
    query.fill(combined)
    page.locator("#out .ygo-item").first.click()
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    page.wait_for_url("**#cards")
    assert mode.input_value() == "Card text" and query.input_value() == combined and ids() == both
    page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {writeText: async text => {window.__textSearch = text;}}})")
    page.locator("#card-link").click()
    page.wait_for_function("window.__textSearch")
    copied = page.evaluate("window.__textSearch")
    assert "%2B" in copied
    # Hash navigation preserves the existing lazily loaded catalog and matches the copied query.
    page.goto(copied)
    page.wait_for_function("document.querySelector('#q')?.value === 'BANISH 1 DRAGON + graveyard'")
    assert mode.input_value() == "Card text" and ids() == both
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
                 and format_value("TCG", c[0], c[9]) is not None)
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

    page.goto(url + "#home")
    page.locator("#find").fill("")
    page.goto(url + "#cards")
    # Same-document hash navigation can complete before the target route renders.
    page.locator(".ygo-rank").last.wait_for()
    assert page.locator(".ygo-rank").count() == 32
    print(f"Verified passcode search, aliases, filters, Home handoff, Back and restriction lists ({'phone' if mobile else 'desktop'})")


def check_home_card_search_format(page, url, mobile=False):
    """A catalog hit with no TCG format field must not lead to an empty TCG search."""
    def value(c, fmt):
        return format_value(fmt, c[0], c[{"TCG": 9, "OCG": 10, "Genesys": 11}[fmt]])

    def activate(control):
        if mobile:
            control.tap()
        else:
            control.focus()
            control.press("Enter")

    def ids():
        return page.locator("#out .ygo-item").evaluate_all("els => els.map(e => Number(e.dataset.card))")

    home_link = page.locator('#out a[data-find][href="#cards"]')
    for fmt in ("OCG", "Genesys"):
        c = next(c for c in CATALOG if value(c, "TCG") is None and value(c, fmt) is not None
                 and (fmt == "OCG" or value(c, "OCG") is None))
        open_screen(page, url, "#home", "#find")
        page.locator("#find").fill(str(c[0]))
        assert ids() == [c[0]]
        assert home_link.inner_text() == f"All {fmt} matches →"
        activate(home_link)
        page.locator("#q").wait_for()
        assert page.locator("#q").input_value() == str(c[0])
        assert page.locator(f'[data-fmt="{fmt}"]').get_attribute("aria-pressed") == "true"
        assert ids() == [c[0]], (fmt, ids())
        activate(page.locator("#out .ygo-item"))
        page.locator(".card-page").wait_for()
        activate(page.locator(".back"))
        page.locator("#q").wait_for()
        assert ids() == [c[0]]
        assert page.locator(f'[data-fmt="{fmt}"]').get_attribute("aria-pressed") == "true"
        page.go_back()
        page.locator("#find").wait_for()
        assert page.locator("#find").input_value() == str(c[0])
        assert ids() == [c[0]]
        fits(page, f"Home {fmt} search")

    # Cards without any verified format field are still directly browsable.
    unknown = next(c for c in CATALOG if all(value(c, f) is None for f in ("TCG", "OCG", "Genesys")))
    page.locator("#find").fill(str(unknown[0]))
    assert ids() == [unknown[0]]
    assert home_link.count() == 0
    activate(page.locator("#out .ygo-item"))
    page.locator(".card-page").wait_for()
    activate(page.locator(".back"))
    page.locator("#find").wait_for()
    assert ids() == [unknown[0]]
    # Mixed-format results accurately label the TCG subset rather than
    # claiming that every catalog hit will be in the destination.
    page.locator("#find").fill("Dragon")
    assert home_link.inner_text() == "TCG matches →"
    activate(home_link)
    page.locator("#q").wait_for()
    assert page.locator('[data-fmt="TCG"]').get_attribute("aria-pressed") == "true"
    assert ids() and page.locator("#q").input_value() == "Dragon"
    fits(page, "mixed Home search")
    print(f"Verified Home card search format handoff ({'phone' if mobile else 'desktop'})")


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
    atk, defense = (page.locator("#monster-" + key) for key in ("atk", "def"))
    assert all(c.is_visible() and c.bounding_box()["height"] >= 44 for c in (attr, race, scale, atk, defense))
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
                    and format_value(fmt, c[0], c[{"TCG":9,"OCG":10,"Genesys":11}[fmt]]) is not None)
        return {c[0] for c in CATALOG if matches(c)}

    def ids():
        return set(page.locator("#out .ygo-item").evaluate_all("els => els.map(e => Number(e.dataset.card))"))
    matching = expected("TCG", "Level 4")
    assert 0 < len(matching) <= 80 and ids() == matching
    assert "3 active" in panel.locator("summary").inner_text()
    # Use a real zero-ATK group: missing combat values must not act like zero.
    atk.select_option("0"); defense.select_option("2100")
    exact = {cid for cid in matching if CARD_BY_ID[cid][6:8] == [0, 2100]}
    assert exact and ids() == exact and "5 active" in panel.locator("summary").inner_text()
    page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {writeText: async text => {window.__statSearch = text;}}})")
    page.locator("#card-link").click()
    page.locator("#card-link", has_text="Copied").wait_for()
    copied = page.evaluate("window.__statSearch")
    assert "atk=0" in copied and "def=2100" in copied
    page.locator("#card-clear").click()
    page.goto(url + "#home"); page.goto(copied)
    panel.wait_for()
    assert panel.get_attribute("open") is not None and ids() == exact
    assert atk.input_value() == "0" and defense.input_value() == "2100"
    panel.locator("summary").click()
    assert panel.get_attribute("open") is None and ids() == exact
    page.locator("#out .ygo-item").first.click()
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    page.wait_for_url("**#cards")
    panel.wait_for()
    assert ids() == exact and panel.get_attribute("open") is None
    panel.locator("summary").click()
    assert (attr.input_value(), race.input_value(), scale.input_value()) == ("DARK","Dragon","Level 4")
    assert atk.input_value() == "0" and defense.input_value() == "2100"
    # Inclusive min/max thresholds use known numeric stats only. Preserve
    # all existing monster filters, including a boundary value and zero.
    atk.select_option("max:1500"); defense.select_option("min:1000")
    ranged = {cid for cid in matching if isinstance(CARD_BY_ID[cid][6], int) and 0 <= CARD_BY_ID[cid][6] <= 1500
              and isinstance(CARD_BY_ID[cid][7], int) and CARD_BY_ID[cid][7] >= 1000}
    assert ranged and 0 < len(ranged) <= 80 and ids() == ranged
    assert any(CARD_BY_ID[cid][6] == 0 for cid in ranged) and any(CARD_BY_ID[cid][6] == 1500 for cid in ranged)
    assert "5 active" in panel.locator("summary").inner_text()
    page.locator("#card-link").click()
    page.locator("#card-link", has_text="Copied").wait_for()
    copied = page.evaluate("window.__statSearch")
    from urllib.parse import parse_qs, urlsplit
    parsed = parse_qs(urlsplit(copied).fragment.split("/", 1)[1])
    assert parsed["atk"] == ["max:1500"] and parsed["def"] == ["min:1000"]
    page.locator("#out .ygo-item").first.click()
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    page.wait_for_url("**#cards")
    assert ids() == ranged and atk.input_value() == "max:1500" and defense.input_value() == "min:1000"
    page.locator("#card-clear").click()
    page.goto(url + "#home"); page.goto(copied)
    panel.wait_for()
    assert panel.get_attribute("open") is not None and ids() == ranged
    assert atk.input_value() == "max:1500" and defense.input_value() == "min:1000"
    atk.select_option(""); defense.select_option("")
    assert ids() == matching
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
    assert attr.input_value() == race.input_value() == scale.input_value() == atk.input_value() == defense.input_value() == ""
    assert page.evaluate("document.activeElement.id === 'monster-attribute'")
    attr.select_option("DARK"); atk.select_option("0"); defense.select_option("0")
    page.locator("#kind").select_option("Spells")
    assert not panel.is_visible() and ids() and all("Spell" in CARD_BY_ID[i][2] for i in ids())
    page.locator("#kind").select_option("All cards")
    assert panel.is_visible() and panel.get_attribute("open") is None
    assert attr.input_value() == atk.input_value() == defense.input_value() == ""
    panel.locator("summary").click()
    page.locator("#kind").select_option("Link")
    atk.select_option("0")
    assert ids() and all("Link" in CARD_BY_ID[i][2] and CARD_BY_ID[i][6] == 0 for i in ids())
    defense.select_option("max:1500")
    assert not ids()  # Link monsters have no DEF, not zero or a low DEF.
    defense.select_option("0")
    assert not ids()
    page.locator("#monster-clear").click()
    page.locator("#kind").select_option("All cards")
    panel.locator("summary").click()
    assert panel.get_attribute("open") is None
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
                and (p := format_value("Genesys", c[0], c[11])) is not None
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
           format_value("TCG", c[0], c[9]) is not None}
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
                and format_value(fmt, c[0], c[i]) == value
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
                     and format_value("TCG", c[0], c[9]) is not None}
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



def check_event_period(page, url, mobile=False):
    """Archive-relative date range composes with format, card search, paging and Back."""
    events, decks = DECK_DATA["events"], DECK_DATA["decks"]
    latest = max(datetime.fromisoformat(events[d[1]][1]) for d in decks)
    aliases = CARD_DATA["aliases"]
    def ids(d):
        return {aliases.get(str(code), code) for part in d[8:11] for code in part[::2]}
    def activate(button):
        if mobile:
            button.tap()
        else:
            button.focus()
            page.keyboard.press("Enter")
    def date_label(d):
        return f"{d:%b} {d.day}, {d.year}"
    open_screen(page, url, "#events", "#event-period")
    period = page.get_by_label("Period")
    box = page.get_by_label("Search events")
    tiles = page.locator("#out .tile")
    assert period.input_value() == "all"
    assert period.locator("option").all_inner_texts() == ["All recorded", "30 days", "90 days", "Since the ban list"]

    def check(fmt, days, card=None, number=0, ycs=False):
        dated = [d for d in decks if fmt == "All" or events[d[1]][2] == fmt]
        end = max(datetime.fromisoformat(events[d[1]][1]) for d in dated)
        start = (datetime.fromisoformat(FORMAT_LISTS[fmt]["effective"]) if days == "list" else
                 min(datetime.fromisoformat(events[d[1]][1]) for d in dated) if days is None else end - timedelta(days=days - 1))
        counts = Counter(d[1] for d in dated
                         if start <= datetime.fromisoformat(events[d[1]][1]) <= end
                         and (card is None or card in ids(d))
                         and (not ycs or re.search(r"\bYCSJ?\b", events[d[1]][0])))
        # Independent raw snapshot counts, locale-aware tie ordering.
        expected = page.evaluate("""rows => rows.sort((a,b) =>
            b[1].localeCompare(a[1]) || b[2]-a[2] || a[3].localeCompare(b[3])).map(r=>r[0])""",
            [[i, events[i][1], n, events[i][0]] for i,n in counts.items()])
        assert tiles.evaluate_all("els => els.map(e => Number(e.hash.slice(7)))") == expected[number*24:(number+1)*24]
        noun = "tournament" if len(counts) == 1 else "tournaments"
        assert page.locator("#event-window").inner_text() == f"{len(counts):,} {noun} · {date_label(start)} – {date_label(end)}"
        fits(page, "event date range")
        return counts

    check("TCG", None)
    period.select_option("30")
    recent = check("TCG", 30)
    assert len(recent) > 24
    activate(page.locator("#out [data-step='1']"))
    check("TCG", 30, number=1)
    # Enter an event from page two, then return to the same period and page.
    tile = tiles.first
    href = tile.get_attribute("href")
    activate(tile)
    page.wait_for_url("**" + href)
    page.locator(".event-heading").wait_for()
    page.go_back()
    period.wait_for()
    assert period.input_value() == "30"
    check("TCG", 30, number=1)
    period.select_option("90")
    assert len(check("TCG", 90)) >= len(recent)
    # Each format anchors to its own recorded tournament dates. All uses a shared range.
    for fmt in ("OCG", "Genesys", "All"):
        activate(page.locator(f'[data-fmt="{fmt}"]'))
        check(fmt, 90)
        period.select_option("30")
        check(fmt, 30)
        period.select_option("all")
        check(fmt, None)
        period.select_option("90")
    # Current-list periods are available only for a single format with
    # saved tournaments on or after its verified effective date.
    list_option = period.locator('option[value="list"]')
    for fmt in ("TCG", "OCG", "Genesys"):
        activate(page.locator(f'[data-fmt="{fmt}"]'))
        effective = FORMAT_LISTS[fmt].get("effective")
        available = bool(effective and any(events[d[1]][2] == fmt and events[d[1]][1] >= effective for d in decks))
        assert list_option.evaluate("e => e.disabled") == (not available), fmt
        assert (list_option.get_attribute("hidden") is not None) == (not available)
        if not available:
            assert period.input_value() != "list"
            continue
        period.select_option("list")
        current = check(fmt, "list")
        assert current
        if len(current) > 24:
            activate(page.locator("#out [data-step='1']"))
            check(fmt, "list", number=1)
        activate(tiles.first)
        page.locator(".event-heading").wait_for()
        page.go_back(); period.wait_for()
        assert period.input_value() == "list"
        check(fmt, "list", number=int(len(current) > 24))
        # Search uses the same calendar window; clearing it keeps the period.
        eligible = next(d for d in decks if d[1] in current)
        card = next(i for i in sorted(ids(eligible)) if i in CARD_BY_ID)
        box.fill(str(card))
        check(fmt, "list", card)
        box.fill("")
        check(fmt, "list")
    activate(page.locator('[data-fmt="All"]'))
    assert list_option.evaluate("e => e.disabled && e.hidden")
    assert period.input_value() == "all"
    period.select_option("90")
    # Event kind and search do not shift the date range.
    page.locator("#event-kind").select_option("ycs")
    check("All", 90, ycs=True)
    page.locator("#event-kind").select_option("")
    # A real card with older tournament coverage must not leak into the range.
    old = next(d for d in decks if (latest - datetime.fromisoformat(events[d[1]][1])).days > 90)
    card = next(i for i in sorted(ids(old)) if i in CARD_BY_ID)
    box.fill(str(card))
    count_recent = check("All", 90, card)
    period.select_option("all")
    count_all = check("All", None, card)
    assert old[1] in count_all and old[1] not in count_recent
    assert len(count_all) > len(count_recent)
    period.select_option("30")
    box.fill("zzzz-no-such-card-or-event-zzzz")
    assert not tiles.count()
    check("All", 30, card=-1)
    page.reload()
    period.wait_for()
    assert period.input_value() == "30" and box.input_value() == "zzzz-no-such-card-or-event-zzzz"
    check("All", 30, card=-1)
    # Home's all-results link must not inherit the earlier restricted date window.
    open_screen(page, url, "#home", "#find")
    home = page.locator("#find")
    home.fill(str(card))
    link = page.locator('#out a[data-find][href="#events"]')
    link.wait_for()
    activate(link)
    period.wait_for()
    assert period.input_value() == "all" and box.input_value() == str(card)
    assert page.locator('[data-fmt="All"]').get_attribute("aria-pressed") == "true"
    check("All", None, card)
    box.fill("")
    page.goto(url + "#home")
    home.wait_for()
    home.fill("")
    print(f"Verified tournament date-range, exact counts, card search, paging, Back, reload and Home ({'phone' if mobile else 'desktop'})")


def check_deck_trends(page, url, mobile=False):
    """Deck Types sorted by Rising or Falling: every qualifying deck, its exact shares and its order."""
    events, decks = DECK_DATA["events"], DECK_DATA["decks"]
    dates = {f: max(datetime.fromisoformat(events[d[1]][1]) for d in decks if events[d[1]][2] == f)
             for f in ("TCG", "OCG", "Genesys")}

    def range_text(start, end):
        day = lambda x: x.strftime("%b %d").replace(" 0", " ")
        return (day(start) if start.year == end.year else f"{day(start)}, {start.year}") + f"–{day(end)}, {end.year}"

    def moves(fmt, latest):
        totals, seen = [0, 0], {}
        for d in decks:
            age = (latest - datetime.fromisoformat(events[d[1]][1])).days
            if events[d[1]][2] != fmt or not 0 <= age < 60:
                continue
            totals[age < 30] += 1
            if d[3] and d[3] != "Unknown":
                seen.setdefault(d[3], [0, 0])[age < 30] += 1
        if min(totals) < 10:
            return {}, totals
        shares = {(fmt, name): (n[0] / totals[0], n[1] / totals[1]) for name, n in seen.items() if sum(n) >= 3}
        return {key: s for key, s in shares.items() if abs(s[1] - s[0]) >= .01}, totals

    page.goto(url + "#types")
    sort, period = page.locator("#sort"), page.locator("#type-period")
    sort.wait_for()
    assert page.locator(".deck-trends").count() == 0
    qualified = 0
    for fmt in ("OCG", "TCG", "Genesys", "All"):
        page.locator(f'[data-fmt="{fmt}"]').click()
        latest = max(dates.values()) if fmt == "All" else dates[fmt]
        found = [moves(f, latest) for f in (("TCG", "OCG", "Genesys") if fmt == "All" else (fmt,))]
        prior, recent = range_text(latest - timedelta(days=59), latest - timedelta(days=30)), range_text(latest - timedelta(days=29), latest)
        if fmt == "All":
            caption = f"Share within each format · {prior} → {recent}"
        else:
            earlier, later = found[0][1]
            label = lambda n: f"{n:,} deck{'' if n == 1 else 's'}"
            caption = f"Share of decks · {prior} ({label(earlier)}) → {recent} ({label(later)})"
        for way, sign in (("rising", 1), ("falling", -1)):
            sort.select_option(way)
            assert period.is_hidden()
            assert page.locator("#type-window").inner_text() == caption, fmt
            chart = page.locator(".top-months, .format-tops")
            if chart.count():
                assert chart.first.is_hidden()
            expected = {key: s for m, _ in found for key, s in m.items() if (s[1] - s[0]) * sign > 0}
            tiles = page.locator("#out .tile.type")
            if not expected:
                assert tiles.count() == 0 and page.locator("#out .caption").count() == 1
                continue
            qualified += 1
            assert tiles.count() == min(24, len(expected)), (fmt, way, tiles.count(), len(expected))
            shown = []
            for tile in tiles.all():
                _, f, name = unquote(tile.get_attribute("href")).split("/", 2)
                before, after = expected[f, name]
                shown.append(abs(after - before))
                label = tile.locator(".usage-label").inner_text()
                parts = [float(text.strip().rstrip("%")) for text in label.split("→")]
                for value, share in zip(parts, (before, after), strict=True):
                    assert abs(value - share * 100) <= (.051 if share < .1 else .501), (name, label, share)
                assert parts[0] != parts[1], (name, label)
                assert tile.locator(".usage-label b").get_attribute("class") == ("up" if sign > 0 else "down")
            assert all(a >= b - 1e-9 for a, b in zip(shown, shown[1:]))
            assert abs(shown[0] - max(abs(b - a) for a, b in expected.values())) < 1e-9
            fits(page, f"{fmt} {way} deck types")
    assert qualified >= 2
    page.locator('[data-fmt="TCG"]').click()
    sort.select_option("rising")
    first = page.locator("#out .tile.type").first
    href = first.get_attribute("href")
    page.locator("#q").fill("zz-no-such-archetype-zz")
    assert page.locator(".tile.type").count() == 0
    page.locator("#q").fill("")
    first.tap() if mobile else first.click()
    page.locator("#type-result-window").wait_for()
    assert unquote(page.url).endswith(unquote(href))
    # A deck type page has no rising order, so its own list starts with the newest.
    assert page.locator("#sort").input_value() in ("", "newest")
    page.locator("a.back").click()
    page.wait_for_url("**#types")
    page.locator("#type-window").wait_for()
    assert sort.input_value() == "rising" and period.is_hidden()
    sort.select_option("")
    assert period.is_visible()
    chart = page.locator(".top-months, .format-tops")
    if chart.count():
        assert chart.first.is_visible()
    print(f"Verified rising and falling deck types ({'phone' if mobile else 'desktop'})")


def check_deck_type_period(page, url, mobile=False):
    """Deck type rankings use the selected historical window, not stale price claims."""
    from urllib.parse import unquote
    events, decks = DECK_DATA["events"], DECK_DATA["decks"]
    def bounds(fmt, days):
        dates = [datetime.fromisoformat(events[d[1]][1]) for d in decks if fmt == "All" or events[d[1]][2] == fmt]
        latest, oldest = max(dates), min(dates)
        start = oldest if days is None else datetime.fromisoformat(FORMAT_LISTS[fmt]["effective"]) if days == "list" else latest - timedelta(days=days-1)
        return start, latest

    def placing(p):
        if p.lower() in ("winner", "champion", "1st place"):
            return 1
        if p.lower() in ("runner-up", "finalist"):
            return 2
        hit = re.search(r"\d+", p)
        return int(hit.group()) if hit else 9999

    def groups(fmt, days):
        counts, wins = Counter(), Counter()
        start, latest = bounds(fmt, days)
        for d in decks:
            event = events[d[1]]
            if d[3] == "Unknown" or (fmt != "All" and event[2] != fmt):
                continue
            if not start <= datetime.fromisoformat(event[1]) <= latest:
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
    assert period.locator("option").all_inner_texts() == ["30 days", "90 days", "Since the ban list", "All recorded"]

    def check_window(fmt, days, by_wins=False):
        counts, wins = groups(fmt, days)
        start, latest = bounds(fmt, days)
        cohort = [d for d in decks if (fmt == "All" or events[d[1]][2] == fmt) and start <= datetime.fromisoformat(events[d[1]][1]) <= latest]
        assert window.inner_text() == f"{date_label(start)} – {date_label(latest)} · {len(cohort):,} deck{'s' if len(cohort) != 1 else ''}" + (" · Estimated prices" if days == 30 else "")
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

    # The current list's window follows the format, and leaves when a format has no decks under it.
    period.select_option("list")
    check_window("TCG", "list", by_wins=True)
    activate(page.locator('[data-fmt="OCG"]'))
    ocg_available = any(events[d[1]][2] == "OCG" and events[d[1]][1] >= FORMAT_LISTS["OCG"]["effective"] for d in decks)
    if ocg_available:
        assert period.input_value() == "list"
        check_window("OCG", "list", by_wins=True)
    else:
        # A newly effective list may not have any recorded tournaments yet.
        assert period.input_value() == "30" and period.locator('[value="list"]').evaluate("e => e.disabled && e.hidden")
        check_window("OCG", 30, by_wins=True)
    activate(page.locator('[data-fmt="All"]'))
    assert period.input_value() == "30" and period.locator('[value="list"]').evaluate("e => e.disabled && e.hidden")
    check_window("All", 30, by_wins=True)
    period.select_option("90")
    check_window("All", 90, by_wins=True)
    activate(page.locator('[data-fmt="OCG"]'))
    check_window("OCG", 90, by_wins=True)
    period.select_option("30")
    check_window("OCG", 30, by_wins=True)
    activate(page.locator('[data-fmt="Genesys"]'))
    check_window("Genesys", 30, by_wins=True)
    period.select_option("90")
    check_window("Genesys", 90, by_wins=True)
    assert period.locator('[value="list"]').evaluate("e => e.disabled") == (not groups("Genesys", "list")[0])
    activate(page.locator('[data-fmt="TCG"]'))
    period.select_option("all")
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


def check_type_result_period(page, url, mobile=False):
    events, decks = DECK_DATA["events"], DECK_DATA["decks"]
    latest = {fmt: max(events[d[1]][1] for d in decks if events[d[1]][2] == fmt)
              for fmt in ("TCG", "OCG", "Genesys")}
    cutoffs = {fmt: {n: (datetime.fromisoformat(end) - timedelta(days=int(n)-1)).date().isoformat()
                     for n in ("30", "90")} for fmt, end in latest.items()}
    cohorts = {}
    for d in decks:
        if d[3] not in ("", "Unknown"):
            cohorts.setdefault((events[d[1]][2], d[3]), []).append(d)
    for fmt in latest:
        cutoffs[fmt]["list"] = FORMAT_LISTS[fmt]["effective"]
    def recent(ds, period):
        return [d for d in ds if period == "all" or events[d[1]][1] >= cutoffs[events[d[1]][2]][period]]
    (fmt, name), records = next((key, ds) for key, ds in cohorts.items()
                                if key[0] == "TCG" and len(recent(ds, "90")) > len(recent(ds, "30")) > 12)
    all_decks = sorted(records, key=lambda d: (events[d[1]][1], d[0]), reverse=True)
    route = f"#type/{fmt}/{quote(name, safe='')}"
    open_screen(page, url, route, "#out .tile")
    select = page.locator("#type-result-period")
    search = page.get_by_role("searchbox", name="Find a tournament deck")
    sort = page.get_by_label("Sort by")
    window = page.locator("#type-result-window")
    assert select.input_value() == "all"
    sort.select_option("")
    summary = page.locator(".sample-deck").inner_text()
    def links():
        return page.locator("#out .tile").evaluate_all("els => els.map(e => e.getAttribute('href'))")
    def verify(period):
        select.select_option(period)
        expected = recent(all_decks, period)
        assert links() == [f"#deck/{d[0]}" for d in expected[:12]]
        start = min(events[d[1]][1] for d in all_decks) if period == "all" else cutoffs[fmt][period]
        fmt_date = lambda day: datetime.fromisoformat(day).strftime("%b %d, %Y").replace(" 0", " ")
        assert window.inner_text() == f"{len(expected):,} decks · {fmt_date(start)} – {fmt_date(latest[fmt])}"
        assert page.locator(".sample-deck").inner_text() == summary
        fits(page, "deck type results period")
        return expected
    for period in ("30", "90", "list", "all"):
        verify(period)
    expected = verify("30")
    search.fill(name)
    assert page.locator("#type-matches").inner_text() == f"{len(expected)} of {len(expected)} decks"
    assert links() == [f"#deck/{d[0]}" for d in expected[:12]]
    sort.select_option("wins")
    page.locator('#out [data-step="1"]').click()
    last = page.locator("#out .tile").last
    before = links()
    if mobile:
        last.tap()
    else:
        last.focus()
        page.keyboard.press("Enter")
    page.locator(".deck-header").wait_for()
    page.locator(".back").click()
    page.wait_for_url("**" + route)
    select.wait_for()
    assert select.input_value() == "30"
    assert sort.input_value() == "wins"
    assert search.input_value() == name
    assert "Page 2 of" in page.locator("#out .pager").inner_text()
    assert links() == before
    search.fill("")
    if sort.locator("option[value=price]").count():
        sort.select_option("price")
        assert "Estimated prices" in window.inner_text()
        for period in ("90", "all"):
            old = links()
            select.select_option(period)
            assert links() == old
            assert "Side Deck included" in page.locator("#out > .caption").first.inner_text()
            assert all(events[next(d for d in records if f"#deck/{d[0]}" == href)[1]][1] >= cutoffs[fmt]["30"]
                       for href in links())
    # An older type with no decks in the recent range remains an honest empty list.
    (old_fmt, old_name), old_decks = next((key, ds) for key, ds in cohorts.items()
                                        if len(ds) > 1 and not recent(ds, "30"))
    open_screen(page, url, f"#type/{old_fmt}/{quote(old_name, safe='')}", "#out .tile")
    select.select_option("30")
    assert not links()
    assert "0 decks" in window.inner_text()
    assert "No decks in this period." in page.locator("#out").inner_text()
    select.select_option("all")
    assert links()
    for other_fmt in ("OCG", "Genesys"):
        other_name, other_rows = max(((key[1], ds) for key, ds in cohorts.items() if key[0] == other_fmt), key=lambda item: len(item[1]))
        open_screen(page, url, f"#type/{other_fmt}/{quote(other_name, safe='')}", "#out .tile")
        if sort.count():
            sort.select_option("")
        for days in ("30", "90"):
            select.select_option(days)
            expected = recent(other_rows, days)
            day_label = lambda day: datetime.fromisoformat(day).strftime("%b %d, %Y").replace(" 0", " ")
            assert window.inner_text() == f"{len(expected):,} deck{'s' if len(expected) != 1 else ''} · {day_label(cutoffs[other_fmt][days])} – {day_label(latest[other_fmt])}"
            ordered = sorted(expected, key=lambda d: (events[d[1]][1], d[0]), reverse=True)
            assert links() == [f"#deck/{d[0]}" for d in ordered[:12]]
            fits(page, f"{other_fmt} deck type date range")
    print(f"Verified deck type list dates, snapshot counts, empty period, search, sort and Back ({'phone' if mobile else 'desktop'})")


def check_copy_split(page, url, mobile):
    """Copies on a deck type page: every card's bar adds up, and Back keeps the view."""
    page.goto(url + "#type/TCG/Angelechy")
    names = page.locator(".sample-deck .ygo-item").count()
    copies = page.locator(".sample-view").get_by_role("button", name="Copies")
    copies.focus()
    page.keyboard.press("Enter")
    page.locator(".copy-rows li").first.wait_for()
    assert copies.get_attribute("aria-pressed") == "true" and page.locator(".sample-deck .ygo-item").count() == 0
    assert page.locator(".copy-rows li").count() == names, "the same cards in both views"
    for bar in page.locator(".copy-bar").all():
        total = sum(float(x) for x in bar.locator("span").evaluate_all("els => els.map(e => e.style.getPropertyValue('--w'))"))
        assert abs(total - 1) < .005, bar.get_attribute("aria-label")
        assert re.fullmatch(r"((3×|2×|1×|None) (<1|\d+)%(, )?)+", bar.get_attribute("aria-label"))
    clipped = page.locator(".copy-bar span:not(.tight)").evaluate_all("els => els.filter(e => getComputedStyle(e).fontSize !== '0px' && e.scrollWidth > e.clientWidth + 1).map(e => e.textContent)")
    assert not clipped, clipped
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator(".copy-rows a").first.click()
    page.wait_for_url("**/#card/**")
    page.go_back()
    page.locator(".copy-rows").first.wait_for()
    page.locator(".sample-view").get_by_role("button", name="Cards").click()
    assert page.locator(".sample-deck .ygo-item").count() == names


def check_deck_searches(page, url, mobile=False):
    """Searches on a deck type page: only the deck's own cards, and Back keeps the view and the place."""
    page.goto(url + "#type/TCG/Angelechy")
    # The sample is rendered after the catalog and deck data load. Wait for
    # the actual Cards view before capturing its exact card IDs.
    sample = page.locator(".sample-deck .ygo-item")
    sample.first.wait_for()
    deck = set(sample.evaluate_all("els => els.map(e => e.dataset.card)"))
    page.locator(".sample-view").get_by_role("button", name="Searches").click()
    rows = page.locator(".search-rows > li")
    rows.first.wait_for()
    found = rows.evaluate_all("els => els.map(e => [...e.querySelectorAll('.ygo-item')].map(a => a.dataset.card))")
    assert len(found) >= 3 and all(len(r) >= 2 and len(set(r)) == len(r) and set(r) <= deck for r in found), found
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    last = rows.last.locator(".ygo-grid .ygo-item").last
    last.scroll_into_view_if_needed()
    last.click()
    page.wait_for_url("**/#card/**")
    page.go_back()
    rows.first.wait_for()
    page.wait_for_function("scrollY > 0")
    page.locator(".sample-view").get_by_role("button", name="Cards").click()
    assert set(page.locator(".sample-deck .ygo-item").evaluate_all("els => els.map(e => e.dataset.card)")) == deck
    print(f"Verified a deck's searches and Back ({'phone' if mobile else 'desktop'})")



def check_rapid_type_return(page, url, mobile=False):
    """A rapid Back before hashchange must not reset Searches or lose the card's source."""
    other = page.context.new_page()
    errors = []
    other.on("pageerror", lambda error: errors.append(str(error)))
    other.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    activate = lambda el: el.tap() if mobile else el.press("Enter")
    route = "#type/TCG/Angelechy"
    def at(y):
        other.wait_for_function("y => Math.abs(scrollY - y) <= 8", arg=y, timeout=5000)
    def type_ready():
        other.wait_for_url("**" + route)
        other.locator(".search-rows > li").first.wait_for()
    # Observe before the site's own listeners, regardless of target-phase
    # listener ordering in the browser.
    other.add_init_script("""(() => {
      const hold = event => {
        if (!window.__rapidArmed) return;
        window.__rapidArmed = false;
        event.stopImmediatePropagation();
        const delayed = {oldURL: event.oldURL, newURL: event.newURL};
        const replay = () => {
          removeEventListener('hashchange', replay, true);
          dispatchEvent(new HashChangeEvent('hashchange', delayed));
          window.__rapidReturned = true;
        };
        addEventListener('hashchange', replay, true);
        history.back();
      };
      addEventListener('hashchange', hold, true);
    })()""")
    try:
        other.goto(url + route)
        other.locator(".sample-deck .ygo-item").first.wait_for()
        activate(other.locator(".sample-view").get_by_role("button", name="Searches"))
        rows = other.locator(".search-rows > li")
        rows.first.wait_for()
        target = rows.last.locator(".ygo-grid .ygo-item").last
        target.scroll_into_view_if_needed()
        card_route = target.get_attribute("href")
        visit = other.evaluate("history.state.decklabScrollVisit")
        # Reproduce an observed mobile race deterministically: postpone the
        # first real hashchange until Back has reached the original history
        # entry. Native click and history traversal still drive the page.
        other.evaluate("window.__rapidArmed = true")
        target.evaluate("el => el.addEventListener('click', () => {window.__rapidY = scrollY;}, {once:true})")
        activate(target)
        other.wait_for_function("window.__rapidReturned === true")
        type_ready()
        y = other.evaluate("window.__rapidY")
        assert y > 100, y
        at(y)
        assert other.evaluate("history.state.decklabScrollVisit") == visit
        assert other.locator(".sample-view").get_by_role("button", name="Searches").get_attribute("aria-pressed") == "true"

        other.go_forward()
        other.wait_for_url("**" + card_route)
        other.locator(".card-page h1").wait_for()
        assert other.evaluate("history.state.decklabCardVisit.fmt") == "TCG"
        assert other.locator(".back").get_attribute("href") == route
        other.locator("#t").wait_for()
        at(0)

        # An ordinary successful visit still restores the same entry.
        other.go_back()
        type_ready()
        at(y)
        assert other.evaluate("history.state.decklabScrollVisit") == visit
        fits(other, "rapid deck type return")
        assert not errors, errors
    finally:
        other.close()
    print(f"Verified rapid Back before hashchange and card visit provenance ({'phone' if mobile else 'desktop'})")


def check_type_visit_history(page, url, mobile=False):
    """Separate visits to one deck type retain their own research views and filters."""
    other = page.context.new_page()
    errors = []
    other.on("pageerror", lambda error: errors.append(str(error)))
    other.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    activate = lambda el: el.tap() if mobile else el.press("Enter")
    route = "#type/TCG/Angelechy"
    copies = other.locator(".sample-view").get_by_role("button", name="Copies")
    searches = other.locator(".sample-view").get_by_role("button", name="Searches")
    period, order = other.locator("#type-result-period"), other.get_by_label("Sort by")
    query = other.locator("#type-find")
    finish = other.locator('#type-finishes [data-finish="Top 8"]')
    def ready():
        other.wait_for_url("**" + route)
        period.wait_for()
    def snapshot():
        return other.evaluate("""() => ({
          view: document.querySelector('[data-view][aria-pressed=true]').dataset.view,
          period: document.querySelector('#type-result-period').value,
          sort: document.querySelector('#sort').value,
          query: document.querySelector('#type-find').value,
          finish: document.querySelector('[data-finish][aria-pressed=true]')?.dataset.finish || '',
          legal: document.querySelector('#type-legal')?.checked || false,
          page: document.querySelector('#out .pager')?.innerText || '',
          count: document.querySelector('#type-matches').innerText,
          ids: [...document.querySelectorAll('#out a.tile')].map(a => a.hash)
        })""")
    try:
        other.goto(url + route)
        ready()
        activate(copies)
        other.locator(".copy-rows li").first.wait_for()
        period.select_option("90")
        order.select_option("wins")
        query.fill("Angelechy")
        activate(finish)
        activate(other.locator('#out [data-step="1"]'))
        first = snapshot()
        assert first["view"] == "copies" and first["finish"] == "Top 8" and "Page 2 of" in first["page"], first
        visit1 = other.evaluate("history.state.decklabScrollVisit")

        # A fresh ordinary link starts with the last view as before, but its
        # later edits must not overwrite the earlier history entry.
        activate(other.locator(".type-top .back"))
        other.wait_for_url("**#types")
        other.locator("#type-period").select_option("all")
        other.locator("#q").fill("Angelechy")
        activate(other.locator('#out a[href="' + route + '"]'))
        ready()
        assert snapshot() == first
        visit2 = other.evaluate("history.state.decklabScrollVisit")
        assert visit2 != visit1

        activate(searches)
        other.locator(".search-rows > li").first.wait_for()
        period.select_option("all")
        order.select_option("")
        query.fill("")
        activate(finish)  # remove the first visit's finish filter
        legal = other.locator("#type-legal")
        if legal.count():
            legal.check()
        second = snapshot()
        assert second["view"] == "searches" and not second["finish"] and second != first

        other.go_back()
        other.wait_for_url("**#types")
        other.go_back()
        ready()
        assert snapshot() == first
        assert other.evaluate("history.state.decklabScrollVisit") == visit1
        other.locator(".copy-rows li").first.wait_for()
        other.go_forward()
        other.wait_for_url("**#types")
        other.go_forward()
        ready()
        assert snapshot() == second
        assert other.evaluate("history.state.decklabScrollVisit") == visit2
        other.locator(".search-rows > li").first.wait_for()
        fits(other, "deck type visit history")
        assert not errors, errors
    finally:
        other.close()
    print(f"Verified independent deck type views, filters and exact result pages on Back/Forward ({'phone' if mobile else 'desktop'})")


def check_type_research_link(page, url, mobile=False):
    """A copied research URL restores the sample view and exact tournament result page."""
    from urllib.parse import parse_qs, urlsplit
    source = page.context.new_page()
    errors = []
    source.on("pageerror", lambda error: errors.append(str(error)))
    source.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    activate = lambda el: el.tap() if mobile else el.press("Enter")
    route = "#type/TCG/Angelechy"
    def ready(p):
        p.wait_for_url("**" + route)
        p.locator("#type-result-period").wait_for()
    def snapshot(p):
        return p.evaluate("""() => ({
          view: document.querySelector('[data-view][aria-pressed=true]').dataset.view,
          period: document.querySelector('#type-result-period').value,
          sort: document.querySelector('#sort').value,
          q: document.querySelector('#type-find').value,
          finish: document.querySelector('[data-finish][aria-pressed=true]')?.dataset.finish || '',
          legal: document.querySelector('#type-legal')?.checked || false,
          page: document.querySelector('#out .pager')?.innerText || '',
          window: document.querySelector('#type-result-window').innerText,
          count: document.querySelector('#type-matches').innerText,
          ids: [...document.querySelectorAll('#out a.tile')].map(a => a.hash)
        })""")
    fresh = None
    try:
        source.goto(url + route)
        ready(source)
        link = source.locator("#type-link")
        link.wait_for(state="hidden")
        activate(source.locator('[data-view="copies"]'))
        source.locator(".copy-rows li").first.wait_for()
        source.locator("#type-result-period").select_option("90")
        source.locator("#sort").select_option("wins")
        source.locator("#type-find").fill("Angelechy")
        activate(source.locator('[data-finish="Top 8"]'))
        activate(source.locator('#out [data-step="1"]'))
        expected = snapshot(source)
        assert "Page 2 of" in expected["page"] and expected["ids"], expected
        assert link.is_visible() and link.bounding_box()["height"] >= 44
        fits(source, "share deck type")
        source.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {writeText: async text => {window.__typeCopied = text;}}})")
        activate(link)
        source.locator("#type-link", has_text="Copied").wait_for()
        copied = source.evaluate("window.__typeCopied")
        assert copied.startswith(url + route + "/filters?")
        assert parse_qs(urlsplit(copied).fragment.split("?", 1)[1]) == {
            "view": ["copies"], "period": ["90"], "sort": ["wins"],
            "q": ["Angelechy"], "finish": ["Top 8"], "page": ["2"]
        }
        assert source.url.endswith(route)

        fresh = page.context.new_page()
        fresh.on("pageerror", lambda error: errors.append(str(error)))
        fresh.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        fresh.goto(copied)
        ready(fresh)
        assert snapshot(fresh) == expected
        fresh.locator(".copy-rows li").first.wait_for()
        visit = fresh.evaluate("history.state.decklabScrollVisit")
        activate(fresh.locator("#out a.tile").first)
        fresh.locator(".deck-header").wait_for()
        activate(fresh.locator(".back"))
        ready(fresh)
        assert snapshot(fresh) == expected and fresh.evaluate("history.state.decklabScrollVisit") == visit

        # A valid legal-only link applies on its own entry, even after a
        # differently filtered visit of this same deck type.
        if fresh.locator("#type-legal").count():
            fresh.goto(url + route + "/filters?legal=1")
            ready(fresh)
            assert fresh.locator("#type-legal").is_checked()
            assert snapshot(fresh)["view"] == "cards"
            fresh.go_back()
            ready(fresh)
            assert snapshot(fresh) == expected

        # Unknown fields are discarded, query text is literal, and an
        # out-of-range page is clamped. A fresh link must not inherit old filters.
        fresh.goto(url + route + "/filters?view=bad&period=999&sort=bad&finish=bad&legal=true&page=10000&q=%3Cimg%3E%26%2B%23%2F%25")
        ready(fresh)
        invalid = snapshot(fresh)
        assert invalid["q"] == "<img>&+#/%" and invalid["view"] == "cards" and invalid["period"] == "all"
        assert not invalid["sort"] and not invalid["finish"] and not invalid["legal"] and not invalid["ids"]
        assert invalid["count"] == "No matching decks." and not invalid["page"]
        fresh.locator("#type-find").fill("")
        fresh.locator("#type-link").wait_for(state="hidden")
        fresh.go_back()
        ready(fresh)
        assert snapshot(fresh) == expected
        fresh.go_forward()
        ready(fresh)
        assert fresh.locator("#type-link").is_hidden() and snapshot(fresh)["q"] == ""
        fits(fresh, "shared deck type restored")
        assert not errors, errors
    finally:
        if fresh:
            fresh.close()
        source.close()
    print(f"Verified shareable deck type view, exact results, independent history and invalid fields ({'phone' if mobile else 'desktop'})")


def check_finishes(page, url, mobile=False):
    """Finish counts on a deck type page add up, filter its lists, follow the period and survive Back."""
    route = "#type/TCG/Angelechy"
    open_screen(page, url, route, "#out .tile")
    page.locator("#type-result-period").select_option("all")
    page.get_by_label("Sort by").select_option("")  # an earlier check may have left it on price, which hides older lists
    box, window = page.get_by_role("group", name="Finish", exact=True), page.locator("#type-result-window")
    def counts():
        return {label: int(n) for label, n in (b.rsplit(" ", 1) for b in box.get_by_role("button").all_inner_texts())}
    records = [d for d in DECK_DATA["decks"] if d[3] == "Angelechy" and DECK_DATA["events"][d[1]][2] == "TCG"]
    every = counts()
    assert sum(every.values()) == len(records)
    assert list(every)[0] == "Winner" and every["Winner"] == sum(d[4] == "Winner" for d in records)
    winner = box.get_by_role("button", name="Winner")
    winner.focus()
    page.keyboard.press("Enter")
    assert winner.get_attribute("aria-pressed") == "true" and winner.evaluate("e => e === document.activeElement")
    assert window.inner_text().startswith(f"{every['Winner']} decks") and counts() == every
    won = {f"#deck/{d[0]}" for d in records if d[4] == "Winner"}
    shown = page.locator("#out .tile").evaluate_all("els => els.map(e => e.getAttribute('href'))")
    assert len(shown) == min(12, len(won)) and set(shown) <= won
    page.locator("#type-result-period").select_option("30")
    assert 0 < counts()["Winner"] < every["Winner"] and winner.get_attribute("aria-pressed") == "true"
    page.locator("#out .tile").first.click()
    page.locator(".deck-header").wait_for()
    page.locator(".back").click()
    page.wait_for_url("**" + route)
    winner.wait_for()
    assert winner.get_attribute("aria-pressed") == "true"
    fits(page, "finishes")
    winner.click()
    assert winner.get_attribute("aria-pressed") == "false"
    page.locator("#type-result-period").select_option("all")
    assert window.inner_text().startswith(f"{len(records)} decks")
    print(f"Verified finish counts and filter ({'phone' if mobile else 'desktop'})")


def check_legal_today(page, url, mobile=False):
    """Work out TCG saved-list violations here, without the site's engine, and compare."""
    aliases, events = CARD_DATA["aliases"], DECK_DATA["events"]

    def over(deck):
        total = {}
        for part in deck[8:]:
            for i, n in zip(part[::2], part[1::2]):
                i = aliases.get(str(i), i)
                total[i] = total.get(i, 0) + n
        found = {}
        for i, n in total.items():
            cap = format_value("TCG", i, CARD_BY_ID[i][9] if i in CARD_BY_ID else None)
            if n > (3 if cap is None else cap):
                found[i] = cap
        return found

    kind = "Radiant Typhoon"
    decks = [d for d in DECK_DATA["decks"] if d[3] == kind and events[d[1]][2] == "TCG"]
    bad = [d for d in decks if over(d)]
    assert bad and len(bad) < len(decks)
    for deck in (bad[0], next(d for d in decks if d not in bad)):
        page.goto(url + f"#deck/{deck[0]}")
        box = page.locator(".deck-legal")
        box.wait_for()
        found = over(deck)
        assert {int(x) for x in box.locator("a").evaluate_all("els => els.map(e => e.dataset.card)")} == set(found)
        label = box.locator("b").inner_text()
        assert label == "Fails saved checks" if found else label in ("Passes saved checks", "Incomplete check")
        effective = datetime.fromisoformat(FORMAT_LISTS["TCG"]["effective"])
        date_label = f"{effective:%b} {effective.day}, {effective.year}"
        assert box.locator("small").inner_text().startswith("Saved TCG list · " + date_label)
        assert box.locator("li").filter(has_text="Forbidden").count() == sum(cap == 0 for cap in found.values())
        fits(page, "legal line")
    page.goto(url + "#type/TCG/" + quote(kind, safe=""))
    window = page.locator("#type-result-window")
    window.wait_for()
    assert window.inner_text().startswith(f"{len(decks)} decks")
    box = page.get_by_label("Hide known violations", exact=True)
    assert "Saved TCG list · " + date_label in page.locator("#type-legal-snapshot").inner_text()
    assert box.get_attribute("aria-describedby") == "type-legal-snapshot"
    box.focus()
    page.keyboard.press("Space")
    assert window.inner_text().startswith(f"{len(decks) - len(bad)} decks")
    shown = set(page.locator("#out .tile").evaluate_all("els => els.map(e => e.hash)"))
    assert shown and not shown & {f"#deck/{d[0]}" for d in bad}
    page.locator("#out .tile").first.click()
    page.locator(".deck-legal").wait_for()
    page.locator(".back").click()
    box.wait_for()
    assert box.is_checked(), "Back keeps the choice"
    box.uncheck()
    assert window.inner_text().startswith(f"{len(decks)} decks")
    print(f"Verified saved-list violations and hiding known failures ({'phone' if mobile else 'desktop'})")


def check_saved_legality_date(page, url, mobile=False):
    """An unverified effective date never implies legality today or displays Invalid Date."""
    other = page.context.new_page()
    errors = []
    other.on("pageerror", lambda e: errors.append(str(e)))
    aliases = CARD_DATA["aliases"]
    decks = {d[0]: d for d in DECK_DATA["decks"]}

    def unchecked(deck):
        ids = {aliases.get(str(i), i) for part in deck[8:11] for i in part[::2]}
        return len([i for i in ids
                    if not re.search(r"Token|Skill|Link|Pendulum", CARD_BY_ID[i][2])
                    and format_value("Genesys", i, CARD_BY_ID[i][11]) is None])

    try:
        labels = {"yes": "Passes saved checks", "no": "Fails saved checks", "maybe": "Incomplete check"}
        fixtures = (2113, 2150, 2153)  # a pass, an incomplete check and known violations in the saved example data
        original = {}
        for deck_id in fixtures:
            other.goto(url + f"#deck/{deck_id}")
            box = other.locator(".deck-legal")
            box.wait_for()
            state = box.get_attribute("class").split()[-1]
            assert box.locator("b").inner_text() == labels[state]
            n = unchecked(decks[deck_id])
            suffix = f" · {n} card{'s' if n != 1 else ''} unchecked" if n else ""
            note = box.locator("small").inner_text()
            assert note.startswith("Saved Genesys list · ") and (not n or note.endswith(suffix))
            original[deck_id] = (state, box.locator("li").all_inner_texts(), suffix)
        # Test-only response: keep every saved row and provider date; remove just
        # the independently verified effective date. No generated data is edited.
        body = {"version": 1, "formats": {**FORMAT_LISTS,
                "Genesys": {**FORMAT_LISTS["Genesys"], "effective": None}}}
        other.route("**/data/format_lists.json?*", lambda r: r.fulfill(json=body))
        for deck_id in fixtures:
            other.goto(url + f"#deck/{deck_id}")
            other.reload()
            box = other.locator(".deck-legal")
            box.wait_for()
            state, violations, suffix = original[deck_id]
            assert box.get_attribute("class").split()[-1] == state
            assert box.locator("b").inner_text() == labels[state]
            assert box.locator("small").inner_text() == "Saved Genesys list · Date unverified" + suffix
            assert box.locator("li").all_inner_texts() == violations
            assert "Invalid Date" not in box.inner_text() and "legal today" not in box.inner_text().lower()
            fits(other, "saved check provenance")
        assert not errors, errors
        print(f"Verified saved check state, unchecked counts and unverified effective date ({'phone' if mobile else 'desktop'})")
    finally:
        other.close()


def check_closest_legal(page, url, mobile=False):
    """Read-only comparison with the closest legal recorded list and its exact section differences."""
    aliases, events = CARD_DATA["aliases"], DECK_DATA["events"]

    def part(row):
        out = {}
        for i, n in zip(row[::2], row[1::2]):
            i = aliases.get(str(i), i)
            out[i] = out.get(i, 0) + n
        return out

    def legal(deck):
        total = {}
        for section in deck[8:]:
            for i, n in part(section).items():
                total[i] = total.get(i, 0) + n
        caps = {i: format_value("TCG", i, CARD_BY_ID[i][9]) for i in total}
        return all(n <= (3 if caps[i] is None else caps[i]) for i, n in total.items())

    kind = "Sky Striker"
    decks = {d[0]: d for d in DECK_DATA["decks"] if d[3] == kind and events[d[1]][2] == "TCG"}
    deck = next(d for d in decks.values() if not legal(d) and 40 <= sum(part(d[8]).values()) <= 60)
    page.goto(url + f"#deck/{deck[0]}")
    panel = page.locator(".legal-list")
    summary = panel.locator("summary")
    assert summary.inner_text() == "Closest list passing saved checks"
    summary.click()
    assert panel.locator(".compare-group h3").all_inner_texts() == ["Only in this list", "Only in recorded alternative"]
    assert not re.search(r"\b(take out|put in|replace|add card|remove card|fix deck)\b", panel.inner_text(), re.I)
    assert panel.locator("button, input, select, textarea, [contenteditable=true]").count() == 0
    link = panel.get_by_role("link", name="Open recorded list", exact=True)
    target = decks[int(link.get_attribute("href").rsplit("/", 1)[1])]
    assert legal(target)
    assert target[0] != deck[0] and target[3] == deck[3] and events[target[1]][2] == events[deck[1]][2]
    assert 40 <= sum(part(target[8]).values()) <= 60 and all(sum(part(row).values()) <= 15 for row in target[9:11])
    assert all(format_value("TCG", i, CARD_BY_ID[i][9]) is not None for row in target[8:11] for i in part(row)), "Unknown limits in recorded alternative"
    provenance = panel.locator("p.caption").first.inner_text()
    assert (target[2] or "Unknown player") in provenance and events[target[1]][0] in provenance
    result = {name: part(deck[8 + at]) for at, name in enumerate(("Main", "Extra", "Side"))}
    for group, sign in zip(panel.locator(".compare-group").all(), (-1, 1)):
        for card, section, copies in group.locator("li").evaluate_all(
            "els => els.map(e => [+e.querySelector('a').dataset.card, e.querySelector('small').textContent.split(' ')[0], parseInt(e.querySelector('span').textContent)])"
        ):
            result[section][card] = result[section].get(card, 0) + sign * copies
    assert [{i: n for i, n in result[name].items() if n} for name in ("Main", "Extra", "Side")] == [part(x) for x in target[8:]]
    fits(page, "closest legal list")
    # Back from a card keeps the panel open.
    panel.locator(".compare-group a").first.click()
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    link.wait_for()
    # A legal list needs no other.
    link.click()
    page.locator(".deck-legal.yes").wait_for()
    if target[5]:
        assert page.locator(".deck-header").get_by_role("link", name="YGOPRODeck ↗").get_attribute("href") == target[5]
    assert panel.count() == 0
    print(f"Verified the read-only closest legal recorded list ({'phone' if mobile else 'desktop'})")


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
    # Opening a card from this evidence must return to the same expanded panel,
    # with its exact rows and the position from that history visit.
    deck_hash = f"#deck/{chosen[0]}"
    evidence = panel.locator("#peer-compare").inner_text()
    link = panel.locator(".compare-group li a").first
    card_hash = link.get_attribute("href")
    link.scroll_into_view_if_needed()
    if not mobile:
        link.focus()
    offset = page.evaluate("scrollY")
    if mobile:
        link.tap()
    else:
        page.keyboard.press("Enter")
    page.wait_for_url("**" + card_hash)
    page.locator(".card-page h1").wait_for()
    page.locator(".back").click()
    page.wait_for_url("**" + deck_hash)
    panel.locator(".peer-cohort").wait_for(timeout=5000)
    assert panel.get_attribute("open") is not None
    assert panel.locator("#peer-compare").inner_text() == evidence
    page.wait_for_function("y => Math.abs(scrollY - y) <= 3", arg=offset)
    page.go_forward()
    page.wait_for_url("**" + card_hash)
    page.go_back()
    page.wait_for_url("**" + deck_hash)
    panel.locator(".peer-cohort").wait_for()
    assert panel.locator("#peer-compare").inner_text() == evidence
    # Reload preserves this visit's open state and rebuilds the recorded evidence.
    page.reload()
    panel.locator(".peer-cohort").wait_for()
    assert panel.locator("#peer-compare").inner_text() == evidence
    # An independent visit to the same recorded list starts folded; Back and
    # Forward retain their own expanded/folded state.
    page.goto(url + "#home")
    page.locator("#find").wait_for()
    page.goto(url + deck_hash)
    panel.locator("summary").wait_for()
    assert panel.get_attribute("open") is None
    page.go_back()
    page.wait_for_url("**#home")
    page.go_back()
    page.wait_for_url("**" + deck_hash)
    panel.locator(".peer-cohort").wait_for()
    assert panel.locator("#peer-compare").inner_text() == evidence
    page.go_forward()
    page.wait_for_url("**#home")
    page.go_forward()
    page.wait_for_url("**" + deck_hash)
    panel.locator("summary").wait_for()
    assert panel.get_attribute("open") is None
    summary.click()
    panel.locator(".peer-cohort").wait_for()
    summary.click()
    assert not panel.locator("#peer-compare").is_visible()
    # Replacing the deck with its event neighbor must not carry the expansion.
    summary.click()
    panel.locator(".peer-cohort").wait_for()
    page.locator(".deck-steps button:not(:disabled)").first.click()
    page.wait_for_function("hash => location.hash !== hash", arg=deck_hash)
    panel.locator("summary").wait_for()
    assert panel.get_attribute("open") is None
    invalid = next(d for d in decks if not valid(d) or d[3] == "Unknown")
    page.goto(url + f"#deck/{invalid[0]}")
    panel.locator("summary").click()
    panel.locator("#peer-compare").get_by_text("verified deck", exact=False).wait_for()
    assert "verified deck" in panel.locator("#peer-compare").inner_text()
    fits(page, "Unavailable peer comparison")
    print(f"Verified historical peer comparison, card Back, per-visit state and deck navigation ({'phone' if mobile else 'desktop'})")


def check_card_sets(page, url, mobile):
    """Cards played as a set: compact, linked, and absent when a deck type has none."""
    page.goto(url + "#type/TCG/Radiant%20Typhoon")
    sets = page.locator(".card-moves", has=page.get_by_role("heading", name="Played as a set"))
    sets.wait_for()
    assert sets.locator(".compare-group h4").count() >= 1
    for group in sets.locator(".compare-group").all():
        assert re.fullmatch(r"\d+% of lists", group.locator("h4").inner_text())
        assert group.locator("li").count() >= 3
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    first = sets.locator("li a").first
    name = first.inner_text()
    first.click()
    page.get_by_role("heading", name=name).first.wait_for()
    page.go_back()
    sets.wait_for()
    page.goto(url + "#type/TCG/Sky%20Striker")
    page.get_by_role("heading", name="Tournament decks").wait_for()
    assert sets.count() == 0


def check_deck_costs(page, url, mobile=False):
    """The cards that cost a deck the most, every copy counted, and how much of the price they are."""
    # The public price estimate uses the effective catalog, including a validated additive overlay.
    aliases, price = CARD_DATA["aliases"], {row[0]: row[8] or 0 for row in CATALOG}

    def costs(deck):
        copies = {}
        for raw in deck[8:]:
            for code, n in zip(raw[::2], raw[1::2]):
                code = aliases.get(str(code), code)
                copies[code] = copies.get(code, 0) + n
        return sorted(((round(price.get(code, 0) * n, 2), code, n) for code, n in copies.items()), key=lambda r: (-r[0], r[1]))

    chosen = DECK_DATA["decks"][-1]
    rows = costs(chosen)
    page.goto(url + f"#deck/{chosen[0]}")
    panel = page.locator(".deck-costs")
    panel.locator("summary").click()
    shown = panel.locator("li")
    assert shown.count() == 5
    for row, (cost, code, n) in zip(shown.all(), rows):
        text = row.inner_text()
        assert text.startswith(f"{n}× ") and f"${cost:,.2f}" in text, (text, cost)
        assert row.locator("a").get_attribute("href") == f"#card/{code}"
    share = round(100 * sum(r[0] for r in rows[:5]) / sum(r[0] for r in rows))
    assert panel.locator(".caption").inner_text() == f"{share}% of the estimate"
    fits(page, "Deck costs")
    first = shown.first.locator("a")
    destination = first.get_attribute("href")
    if mobile:
        first.tap()
    else:
        first.focus()
        page.keyboard.press("Enter")
    page.locator(".card-page").wait_for()
    assert page.evaluate("location.hash") == destination
    page.locator(".back").click()
    panel.locator("summary").wait_for()
    first.wait_for()
    assert panel.get_attribute("open") is not None
    assert first.get_attribute("href") == destination
    panel.locator("summary").click()
    assert not first.is_visible()
    # A new history entry for another deck must retain its normal folded view.
    page.goto(url + f"#deck/{DECK_DATA['decks'][-2][0]}")
    page.locator(".deck-header").wait_for()
    if panel.count():
        assert panel.get_attribute("open") is None
    print(f"Verified the most expensive cards in a deck ({'phone' if mobile else 'desktop'})")


def check_type_price(page, url, mobile=False):
    """Price on a deck type page: the bars and the rest add up, and the cheapest list opens and comes back."""
    page.goto(url + "#type/TCG/Angelechy")
    button = page.locator(".sample-view").get_by_role("button", name="Price")
    button.click()
    rows = page.locator(".cost-rows li")
    assert rows.count() == 8
    paid = [float(x.strip("$").replace(",", "")) for x in rows.locator("b").all_inner_texts()]
    assert paid == sorted(paid, reverse=True)
    rest = float(re.search(r"cards?: \$([\d,.]+)\. ", page.locator("#sample-list .caption").inner_text())[1].replace(",", ""))
    typical = page.locator(".price-pair p b").inner_text()
    assert abs(sum(paid) + rest - float(typical.strip("$").replace(",", ""))) < .6, (paid, rest, typical)
    fits(page, "Deck type price")
    cheapest = page.locator(".price-pair a")
    amount = cheapest.locator("b").inner_text()
    events, decks, aliases = DECK_DATA["events"], DECK_DATA["decks"], CARD_DATA["aliases"]
    end = max(events[d[1]][1] for d in decks if events[d[1]][2] == "TCG")
    start = (datetime.fromisoformat(end) - timedelta(days=29)).date().isoformat()
    priced = []
    for d in decks:
        event = events[d[1]]
        if d[3] != "Angelechy" or event[2] != "TCG" or not start <= event[1] <= end or sum(d[8][1::2]) < 40:
            continue
        costs = [(CARD_BY_ID.get(aliases.get(str(code), code), [None]*9)[8], qty) for part in d[8:] for code, qty in zip(part[::2], part[1::2])]
        if all(price for price, _ in costs):
            priced.append((d[0], sum(price * qty for price, qty in costs)))
    cheapest_id = int(cheapest.get_attribute("href").split("/")[-1])
    assert abs(dict(priced)[cheapest_id] - min(total for _, total in priced)) < 1e-6
    assert amount == f"${int(min(total for _, total in priced)+.5):,}"
    if mobile:
        cheapest.tap()
    else:
        cheapest.focus()
        page.keyboard.press("Enter")
    page.locator(".deck-header").wait_for()
    shown = float(re.search(r"\$([\d,.]+)", page.locator(".deck-meta").inner_text())[1].replace(",", ""))
    assert amount == f"${round(shown):,}", (amount, shown)
    page.locator(".back").click()
    rows.first.wait_for()
    assert button.get_attribute("aria-pressed") == "true"
    print(f"Verified a deck type's price ({'phone' if mobile else 'desktop'})")


def check_deck_steps(page, url, mobile=False):
    page.goto(url + "#events")
    page.goto(url + "#event/447")
    rows = page.locator("#event-results a[href^='#deck/']")
    rows.first.wait_for()
    order = rows.evaluate_all("links => links.map(a => a.hash)")
    assert len(order) > 2
    rows.first.click()
    back, forward = page.locator('.deck-steps [data-step="-1"]'), page.locator('.deck-steps [data-step="1"]')
    page.wait_for_function("hash => location.hash === hash", arg=order[0])
    assert back.is_disabled()
    fits(page, "Deck steps")
    for i, hash_ in enumerate(order[1:], 2):
        forward.tap() if mobile else forward.press("Enter")
        page.wait_for_function("hash => location.hash === hash", arg=hash_)
        assert page.locator(".deck-steps").text_content().find(f"{i} of {len(order)}") >= 0
    assert forward.is_disabled()
    assert page.evaluate("document.activeElement.dataset.step") == "-1"
    # Stepping doesn't pile up history: one Back returns to the tournament.
    page.locator(".back").click()
    page.wait_for_function("location.hash === '#event/447'")

    # Filter a real event by deck name and finish. Stepping must stay in the
    # exact visible results, not the larger tournament field.
    event, total = Counter(d[1] for d in DECK_DATA["decks"]).most_common(1)[0]
    decks = [d for d in DECK_DATA["decks"] if d[1] == event]
    common = Counter(d[3] for d in decks if d[3] and d[3] != "Unknown").most_common(1)[0][0]
    page.goto(url + f"#event/{event}")
    box = page.locator("#event-find")
    box.wait_for()
    box.fill(common)
    order = rows.evaluate_all("links => links.map(a => a.hash)")
    assert 1 < len(order) < total
    placement = page.locator("#event-placement")
    cut = None
    for value in placement.locator("option").evaluate_all("els => els.map(e => e.value)"):
        if value == "0":
            continue
        placement.select_option(value)
        if 1 < rows.count() < len(order):
            cut = value
            break
    assert cut is not None
    filtered = rows.evaluate_all("links => links.map(a => a.hash)")
    assert len(filtered) < len(order)
    rows.first.tap() if mobile else rows.first.press("Enter")
    page.wait_for_function("hash => location.hash === hash", arg=filtered[0])
    steps = page.locator(".deck-steps")
    assert steps.get_attribute("aria-label") == "Matching decks at this event"
    assert back.is_disabled()
    assert f"1 of {len(filtered)} matches" in steps.inner_text()
    fits(page, "Filtered deck step controls")
    for i, hash_ in enumerate(filtered[1:], 2):
        forward.tap() if mobile else forward.press("Enter")
        page.wait_for_function("hash => location.hash === hash", arg=hash_)
        assert f"{i} of {len(filtered)} matches" in steps.inner_text()
    assert forward.is_disabled()
    # Card details preserve the same filtered cohort on return.
    card = page.locator(".deck-section a[href^='#card/']").first
    card.tap() if mobile else card.press("Enter")
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    page.wait_for_function("hash => location.hash === hash", arg=filtered[-1])
    assert forward.is_disabled() and f"{len(filtered)} of {len(filtered)} matches" in steps.inner_text()
    back.tap() if mobile else back.press("Enter")
    page.wait_for_function("hash => location.hash === hash", arg=filtered[-2])
    # One Back returns directly to the filtered event. A single result has
    # no unrelated next/previous arrows.
    page.locator(".back").click()
    page.wait_for_function("hash => location.hash === hash", arg=f"#event/{event}")
    box.wait_for()
    assert box.input_value() == common and placement.input_value() == cut
    assert rows.evaluate_all("links => links.map(a => a.hash)") == filtered
    placement.select_option("0")
    for player in [d[2] for d in decks if d[2]]:
        box.fill(player)
        if rows.count() == 1:
            break
    assert rows.count() == 1
    single = rows.first.get_attribute("href")
    rows.first.click()
    page.wait_for_function("hash => location.hash === hash", arg=single)
    assert steps.count() == 0
    assert page.get_by_text("1 match", exact=True).is_visible()
    # A direct link still browses the whole tournament even with prior filters.
    page.goto(url + "#events")
    page.goto(url + single)
    steps.wait_for()
    assert steps.get_attribute("aria-label") == "Decks at this event"
    assert f"of {total}" in steps.inner_text()
    print(f"Verified filtered tournament deck navigation ({'phone' if mobile else 'desktop'})")


def check_closest_lists(page, url, mobile=False):
    """The most similar recorded lists, what differs, and a way there and back."""
    page.goto(url + "#deck/2254")
    panel = page.locator(".closest-lists")
    panel.locator("> summary").click()
    rows = panel.locator("details")
    rows.first.wait_for()  # the list is worked out when the panel opens
    assert rows.count() == 5
    changed = [0 if text == "Same list" else int(text.split()[0]) for text in rows.locator("summary i").all_inner_texts()]
    assert changed == sorted(changed), changed
    row_idx = next(i for i, n in enumerate(changed) if n)
    row = rows.nth(row_idx)
    def activate(locator):
        if mobile:
            locator.tap()
        else:
            locator.focus()
            page.keyboard.press("Enter")
    activate(row.locator("summary"))
    other = rows.nth((row_idx + 1) % 5)
    activate(other.locator("summary"))
    expanded = rows.locator("summary").all_inner_texts()
    expected_open = [i for i in range(5) if i in (row_idx, (row_idx + 1) % 5)]
    def assert_expanded():
        rows.first.wait_for()
        assert panel.get_attribute("open") is not None
        assert rows.locator("summary").all_inner_texts() == expanded
        assert [i for i in range(5) if rows.nth(i).get_attribute("open") is not None] == expected_open
    assert_expanded()
    totals = [sum(int(n.rstrip("×")) for n in group.locator("li span").all_inner_texts()) for group in row.locator(".compare-group").all()]
    assert max(totals) == next(n for n in changed if n), totals
    fits(page, "Closest lists")
    link = row.locator("a.btn")
    target = link.get_attribute("href")
    before = page.locator(".deck-header").element_handle()
    activate(link)
    # The address changes just before the page does, so wait for the first deck to go.
    page.wait_for_function("([hash, old]) => location.hash === hash && !old.isConnected", arg=[target, before])
    page.locator(".deck-header").wait_for()
    assert panel.get_attribute("open") is None
    activate(page.locator(".back"))
    page.wait_for_function("location.hash === '#deck/2254'")
    assert_expanded()
    card_link = row.locator(".compare-group a").first
    card_target = card_link.get_attribute("href")
    activate(card_link)
    page.locator(".card-page").wait_for()
    assert page.evaluate("location.hash") == card_target
    activate(page.locator(".back"))
    page.wait_for_function("location.hash === '#deck/2254'")
    assert_expanded()
    # Browser Forward/Back must preserve this same entry, not all deck visits.
    page.go_forward()
    page.locator(".card-page").wait_for()
    page.go_back()
    assert_expanded()
    activate(other.locator("summary"))
    expected_open = [row_idx]
    assert_expanded()
    activate(panel.locator("> summary"))
    assert panel.get_attribute("open") is None
    activate(panel.locator("> summary"))
    assert_expanded()
    fits(page, "Restored closest lists")
    # Actual recorded lists with unverified IDs cannot become comparison evidence.
    page.goto(url + "#deck/4650")
    panel.locator("> summary").click()
    rows.first.wait_for()
    assert rows.count() == 5
    assert panel.locator('a[href="#deck/4642"]').count() == 0
    fits(page, "Verified closest lists")
    page.goto(url + "#deck/2040")
    assert page.locator("#ydk").is_disabled()
    panel.locator("> summary").click()
    panel.get_by_text("A complete, verified list is needed.", exact=True).wait_for()
    assert panel.locator("details").count() == 0
    fits(page, "Unverified closest list")
    print(f"Verified the closest lists to a deck ({'phone' if mobile else 'desktop'})")


def check_compare_event_result(page, url, mobile=False):
    """Compare explicitly chosen verified records from the same actual event."""
    decks = {d[0]: d for d in DECK_DATA["decks"]}
    aliases = CARD_DATA["aliases"]
    sections = ("Main", "Extra", "Side")
    def parts(d):
        result = []
        for codes in d[8:11]:
            counts = Counter()
            for code, qty in zip(codes[::2], codes[1::2]):
                counts[aliases.get(str(code), code)] += qty
            result.append(counts)
        return result
    def valid(d):
        if len(d[8:]) != 3 or not all(len(p) % 2 == 0 for p in d[8:]):
            return False
        if not all(isinstance(code, int) and 0 < code <= 0xffffffff and
                   (code in CARD_BY_ID or aliases.get(str(code)) in CARD_BY_ID) and isinstance(qty, int) and qty > 0
                   for p in d[8:] for code, qty in zip(p[::2], p[1::2])):
            return False
        sizes = [sum(p.values()) for p in parts(d)]
        return 40 <= sizes[0] <= 60 and sizes[1] <= 15 and sizes[2] <= 15
    def activate(el):
        el.tap() if mobile else el.press("Enter")
    fresh = page.context.new_page()
    errors = []
    fresh.on("pageerror", lambda e: errors.append(str(e)))
    fresh.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    panel = fresh.locator(".closest-lists")
    select, result = fresh.locator("#event-peer-select"), fresh.locator("#event-peer-diff")
    nearest = panel.locator("[data-closest-id]")
    def open_panel(did):
        fresh.goto(url + f"#deck/{did}")
        panel.locator("> summary").wait_for()
        activate(panel.locator("> summary"))
        nearest.first.wait_for()
    def options(did):
        return {d[0] for d in decks.values() if d[1] == decks[did][1] and d[0] != did and valid(d)}
    def check_options(did):
        assert {int(v) for v in select.locator("option").evaluate_all("els => els.slice(1).map(e=>e.value)")} == options(did)
    def check_result(target, peer):
        assert select.input_value() == str(peer) and result.is_visible()
        left, right = parts(decks[target]), parts(decks[peer])
        expected = [{(sections[i], card): qty for i, (a,b) in enumerate(zip(left,right)) for card,qty in (a-b).items()},
                    {(sections[i], card): qty for i, (a,b) in enumerate(zip(left,right)) for card,qty in (b-a).items()}]
        groups = result.locator(".compare-group")
        total = max(sum(x.values()) for x in expected)
        assert result.locator('[role="status"]').inner_text() == f"{decks[peer][3]} · {decks[peer][2] or 'Unknown player'} · " + (f"{total} changed" if total else "Same list")
        if total:
            assert groups.count() == 2
            for group, want in zip(groups.all(), expected):
                rows = group.locator("li")
                actual = {(row.locator("small").inner_text().removesuffix(" Deck"), int(row.locator("a").get_attribute("data-card"))):
                          int(row.locator("span").inner_text().rstrip("×")) for row in rows.all()}
                assert actual == want
        else:
            assert groups.count() == 0
        assert result.locator("a.btn").get_attribute("href") == f"#deck/{peer}"
        fits(fresh, "same-event list comparison")
    try:
        target, peer = 2700, 2699 # YCS Bologna recorded winner and runner-up
        open_panel(target)
        assert len(options(target)) == 53
        check_options(target)
        assert select.input_value() == "0" and result.is_hidden()
        initial = nearest.evaluate_all("els=>els.map(e=>[e.dataset.closestId,e.querySelector('summary').innerText])")
        assert len(initial) == 5 and str(peer) not in [r[0] for r in initial]
        if mobile:
            select.select_option(str(peer))
        else:
            select.focus()
            select.press("Home")
            select.press("ArrowDown")
            select.press("Enter")
            assert select.input_value() == str(peer) # runner-up is first eligible event result
        check_result(target, peer)
        assert nearest.evaluate_all("els=>els.map(e=>[e.dataset.closestId,e.querySelector('summary').innerText])") == initial
        # Nearest-list disclosures and selected event result are independent.
        activate(nearest.first.locator("summary"))
        card_link = result.locator(".compare-group a").first
        card_target = card_link.get_attribute("href")
        activate(card_link)
        fresh.wait_for_url("**" + card_target)
        fresh.locator(".card-page").wait_for()
        activate(fresh.locator(".back"))
        fresh.wait_for_url(f"**#deck/{target}")
        select.wait_for()
        check_result(target, peer)
        assert nearest.first.get_attribute("open") is not None
        activate(result.locator("a.btn"))
        fresh.wait_for_url(f"**#deck/{peer}")
        fresh.locator(".deck-header").wait_for()
        assert panel.get_attribute("open") is None
        activate(fresh.locator(".back"))
        select.wait_for()
        check_result(target, peer)
        select.select_option("0")
        assert result.is_hidden() and not result.locator("a").count()
        select.select_option(str(peer))
        # Arrow navigation replaces the deck and must not carry this choice.
        activate(fresh.locator('.deck-steps [data-step="1"]'))
        fresh.wait_for_url(f"**#deck/{peer}")
        assert panel.get_attribute("open") is None
        activate(panel.locator("> summary"))
        select.wait_for()
        assert select.input_value() == "0" and result.is_hidden()
        # Filter unverified records even when other complete records share the event.
        open_panel(837)
        check_options(837)
        assert not valid(decks[848]) and "848" not in select.locator("option").evaluate_all("els=>els.map(e=>e.value)")
        # An untrusted history value cannot choose an unverified or other-event list.
        for wrong in (848, target):
            fresh.evaluate("(wrong)=>history.replaceState({...history.state,decklabClosest:{open:true,rows:[],peer:wrong}},'')", wrong)
            fresh.reload()
            select.wait_for()
            assert select.input_value() == "0" and result.is_hidden()
        fresh.goto(url + "#deck/2040")
        panel.locator("> summary").wait_for()
        activate(panel.locator("> summary"))
        panel.get_by_text("A complete, verified list is needed.", exact=True).wait_for()
        assert not select.count() and not result.count()
        assert not errors, errors
        print(f"Verified exact selected same-event recorded list differences, guards and history ({'phone' if mobile else 'desktop'})")
    finally:
        fresh.close()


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


def check_paper_list(page, url, mobile=False):
    deck = DECK_DATA["decks"][0]
    page.goto(url + f"#deck/{deck[0]}")
    button, paper = page.locator("#print"), page.locator("#paper")
    button.wait_for()
    page.evaluate("() => { window.printed = 0; window.print = () => { printed++; dispatchEvent(new Event('beforeprint')); }; }")
    if mobile:
        button.tap()
    else:
        button.focus()
        page.keyboard.press("Enter")
    assert page.evaluate("printed") == 1 and not paper.is_visible()
    page.emulate_media(media="print")
    assert paper.is_visible() and not page.locator("#view").is_visible()
    totals = [int(n) for n in paper.locator("h2 b").all_inner_texts()]
    assert sum(totals) == sum(int(re.search(r"(\d+) card", h).group(1)) for h in page.locator(".deck-section h3").all_text_contents())
    assert DECK_DATA["events"][deck[1]][0] in paper.text_content() and not paper.locator(".blanks").count()
    page.emulate_media(media="screen")
    fits(page, "deck with print button")
    page.evaluate("location.hash = '#events'")
    page.locator(".tiles .tile").first.wait_for()
    page.evaluate("print()")
    page.emulate_media(media="print")
    assert page.locator("#view").is_visible() and not paper.is_visible()
    page.emulate_media(media="screen")
    print(f"Verified printed recorded deck list ({'phone' if mobile else 'desktop'})")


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


def check_compare_types(page, url, mobile=False):
    """Compare opens from a deck type, picks can change by keyboard, and Back returns."""
    start = url + "#type/TCG/" + quote("Sky Striker")
    page.goto(start)
    page.get_by_role("link", name="Compare", exact=True).click()
    first, second = page.get_by_label("First deck type"), page.get_by_label("Second deck type")
    assert first.input_value() == "Sky Striker" and second.input_value() not in ("", "Sky Striker")
    assert second.locator("option", has_text=re.compile("^Sky Striker$")).count() == 0
    decks = sum(d[3] == "Sky Striker" and DECK_DATA["events"][d[1]][2] == "TCG" for d in DECK_DATA["decks"])
    assert page.locator(".versus tbody tr").first.locator("td").first.inner_text() == str(decks)
    # Both decks share one table of months, and no number runs into the next.
    months = page.locator(".top-months")
    assert months.locator("tbody th").all_inner_texts() == [first.input_value(), second.input_value()]
    cells = months.locator("td")
    assert cells.count() == 12
    assert cells.evaluate_all("cells => cells.every(c => c.scrollWidth <= c.clientWidth)")
    # A name with a slash survives the address, and the changed picker keeps focus.
    slash = next(o for o in second.locator("option").all_inner_texts() if "/" in o)
    second.focus()
    second.select_option(slash)
    page.wait_for_function("name => document.querySelector('[data-side=\"1\"]').value === name", arg=slash)
    assert page.evaluate("document.activeElement.dataset.side") == "1"
    page.reload()
    assert page.get_by_label("Second deck type").input_value() == slash
    assert page.locator(".ygo-item").count() > 0
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.go_back()
    page.locator("#follow").wait_for()
    assert page.locator(".sample-deck h2").inner_text() == "Sky Striker"
    # Both user-selected types and the exact card-list position survive the
    # card-detail Back link (not just the browser's Back button).
    page.go_forward()
    assert page.get_by_label("Second deck type").input_value() == slash
    comparison = page.evaluate("location.hash")
    key_card = page.locator(".ygo-item").last
    key_card.scroll_into_view_if_needed()
    key_card.evaluate("""el => el.addEventListener('click', () => {
        window.__comparisonBackScroll = [scrollY, el.getBoundingClientRect().top];
    }, {once: true})""")
    card_hash = key_card.get_attribute("href")
    if mobile:
        key_card.tap()
    else:
        key_card.focus()
        page.keyboard.press("Enter")
    page.wait_for_url("**" + card_hash)
    page.locator(".card-page h1").wait_for()
    previous_scroll = page.evaluate("window.__comparisonBackScroll")
    assert previous_scroll[0] > 0
    back = page.locator(".back")
    assert back.get_attribute("href") == comparison
    assert back.inner_text() == "← Compare"
    back.click()
    page.wait_for_function("hash => location.hash === hash", arg=comparison)
    assert page.get_by_label("First deck type").input_value() == "Sky Striker"
    assert page.get_by_label("Second deck type").input_value() == slash
    key_card.wait_for()
    assert key_card.get_attribute("href") == card_hash
    assert abs(key_card.bounding_box()["y"] - previous_scroll[1]) < 5
    fits(page, "comparison card Back")
    page.goto(url + "#compare/TCG/Nope|Sky%20Striker")
    page.get_by_role("heading", name="Nothing to compare").wait_for()



def check_compare_periods(page, url, mobile=False):
    """Comparison counts, key cards and links use the selected, format-specific date window."""
    aliases = CARD_DATA["aliases"]
    name = lambda d: d[3]
    day = lambda d: DECK_DATA["events"][d[1]][1]
    full = lambda d: 40 <= sum(d[8][1::2]) <= 60
    name_day = lambda d: datetime.fromisoformat(d).strftime("%b %d, %Y").replace(" 0", " ")
    def playing(d):
        return {aliases.get(str(code), code) for part in d[8:10] for code in part[::2]}
    def cohort(fmt, period):
        ds = [d for d in DECK_DATA["decks"] if DECK_DATA["events"][d[1]][2] == fmt]
        end = max(map(day, ds))
        start = min(map(day, ds)) if period == "all" else FORMAT_LISTS[fmt]["effective"] if period == "list" else (datetime.fromisoformat(end) - timedelta(days=int(period)-1)).date().isoformat()
        return start, end, [d for d in ds if start <= day(d) <= end]
    def check(fmt, period, names):
        start, end, ds = cohort(fmt, period)
        sides = [[d for d in ds if name(d) == n] for n in names]
        lists = [[d for d in side if full(d)] for side in sides]
        assert page.get_by_label("Period").input_value() == period
        assert page.locator("#compare-window").inner_text() == f"{fmt} · {name_day(start)} – {name_day(end)}"
        assert [page.get_by_label(l).input_value() for l in ("First deck type", "Second deck type")] == names
        rows = page.locator(".versus tbody tr")
        def values(label):
            return rows.filter(has=page.get_by_role("rowheader", name=label, exact=True)).locator("td").all_inner_texts()
        assert values("Recorded decks") == [str(len(side)) for side in sides]
        assert values("Full lists") == [str(len(side)) for side in lists]
        assert values("Wins") == [str(sum(d[4] in {"Winner", "1st Place", "Standing 1"} for d in side)) for side in sides]
        price_row = rows.filter(has=page.get_by_role("rowheader", name="Est. price from · 30 days", exact=True))
        if period in ("90", "list"):
            assert price_row.count() == 0
        else:
            def price(d):
                if sum(d[8][1::2]) < 40:
                    return None
                total = 0
                for part in d[8:]:
                    for cid, copies in zip(part[::2], part[1::2]):
                        row = CARD_BY_ID.get(aliases.get(str(cid), cid))
                        if not row or not row[8]:
                            return None
                        total += row[8] * copies
                return total
            _, _, latest = cohort(fmt, "30")
            minimums = [min((p for d in latest if name(d) == n and (p := price(d)) is not None), default=None) for n in names]
            expected = ["–" if v is None else f"${int(v+.5):,}" for v in minimums]
            assert price_row.locator("td").all_inner_texts() == expected if any(v is not None for v in minimums) else price_row.count() == 0
        assert page.locator(".top-months caption").inner_text() == "Share by month · latest six months"
        if any(len(side) < 5 for side in lists):
            assert page.get_by_text("Key cards need at least 5 full lists on each side.").is_visible()
            assert page.locator(".ygo-item").count() == 0
        else:
            shares = [Counter(card for d in side for card in playing(d)) for side in lists]
            keys = [{card for card, n in counts.items() if n * 2 >= len(side)} for counts, side in zip(shares, lists)]
            expected = {f"Key only in {names[0]}": keys[0] - keys[1], f"Key only in {names[1]}": keys[1] - keys[0], "Key in both": keys[0] & keys[1]}
            for title, ids in expected.items():
                heading = page.get_by_role("heading", name=re.compile("^" + re.escape(title) + r" \d+$"))
                if not ids:
                    assert heading.count() == 0
                    continue
                items = heading.locator("xpath=following-sibling::*[1]").locator(".ygo-item")
                actual = items.evaluate_all("items => items.map(a => [+a.dataset.card, a.querySelector('.usage-label').getAttribute('aria-label'), a.querySelector('.usage-label').textContent])")
                assert {r[0] for r in actual} == ids
                for cid, aria_label, text in actual:
                    values = [counts[cid] for counts in shares]
                    label = " · ".join(f"{n}: {v} of {len(side):,} full lists" for n, v, side in zip(names, values, lists))
                    assert aria_label == label
                    ratios = [v / len(side) for v, side in zip(values, lists)]
                    pct = lambda n: "<1%" if 0 < n < .005 else f"{min(99, int(n*100 + .5)) if n < 1 else 100}%"
                    assert text == " · ".join(map(pct, ratios))
        fits(page, "comparison date window")
    def route(fmt, names, period="all"):
        return f"#compare/{fmt}/" + "|".join(quote(n, safe="") for n in names) + ("?period="+period if period != "all" else "")
    names = ["Angelechy", "Ars Magna Elfnote"]
    # The portfolio's existing comparison example escaped its separator too.
    legacy = "#compare/TCG/Angelechy%7CArs%20Magna%20Elfnote"
    page.goto(url + legacy)
    period = page.get_by_label("Period")
    period.wait_for()
    check("TCG", "all", names)
    assert page.evaluate("location.hash") == route("TCG", names)
    page.goto(url + legacy + "?period=30")
    period.wait_for()
    check("TCG", "30", names)
    assert page.evaluate("location.hash") == route("TCG", names, "30")
    page.goto(url + route("TCG", names)); period.wait_for()
    for value in ("all", "30", "90", "list"):
        period.focus()
        period.select_option(value)
        assert page.evaluate("document.activeElement.id") == "compare-period"
        check("TCG", value, names)
        assert page.evaluate("location.hash") == route("TCG", names, value)
    page.reload(); period.wait_for(); check("TCG", "list", names)
    period.select_option("30")
    # Continue a recent comparison through a card detail and return to the same period and card position.
    card = page.locator(".ygo-item").last
    card.scroll_into_view_if_needed()
    hash_before = page.evaluate("location.hash")
    href = card.get_attribute("href")
    card.tap() if mobile else card.press("Enter")
    page.wait_for_url("**" + href)
    page.locator(".card-page h1").wait_for()
    back = page.locator(".back")
    assert back.get_attribute("href") == hash_before
    back.click(); period.wait_for()
    check("TCG", "30", names)
    assert page.locator(".ygo-item").last.get_attribute("href") == href
    # Change to a historically recorded type with too few current lists. Do not extrapolate.
    second = page.get_by_label("Second deck type")
    second.select_option("Sky Striker")
    check("TCG", "30", [names[0], "Sky Striker"])
    assert page.evaluate("document.activeElement.dataset.side") == "1"
    second.select_option("Branded")
    check("TCG", "30", [names[0], "Branded"])
    # Other formats use their own latest calendar day, not TCG's.
    for fmt, names in [("OCG", ["Amazoness Harpie", "Elfnote Ars Magna Power Patron"]), ("Genesys", ["Endymion Witchcrafter", "Angelechy"])]:
        page.goto(url + route(fmt, names, "30")); period.wait_for(); check(fmt, "30", names)
        if fmt == "Genesys":
            assert period.locator('option[value="list"]').count() == 0
            page.goto(url + route(fmt, names, "list")); period.wait_for(); check(fmt, "all", names)
            assert page.evaluate("location.hash") == route(fmt, names)
    page.goto(url + route("TCG", ["Angelechy", "Ars Magna Elfnote"], "unknown")); period.wait_for()
    check("TCG", "all", ["Angelechy", "Ars Magna Elfnote"])
    assert page.evaluate("location.hash") == route("TCG", ["Angelechy", "Ars Magna Elfnote"])
    print(f"Verified comparison periods, exact card counts and links ({'phone' if mobile else 'desktop'})")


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

    def check_usage(fmt, section="all", period="all"):
        fmt_decks = by_format[fmt]
        dates = [DECK_DATA["events"][d[1]][1] for d, _ in fmt_decks]
        latest, first = max(dates), min(dates)
        since = first if period == "all" else FORMAT_LISTS[fmt]["effective"] if period == "list" else (datetime.fromisoformat(latest) - timedelta(days=int(period)-1)).date().isoformat()
        ds = [(d, parts) for d, parts in fmt_decks if since <= DECK_DATA["events"][d[1]][1] <= latest]
        display_day = lambda day: datetime.fromisoformat(day).strftime("%b %d, %Y").replace(" 0", " ")
        assert page.locator("#usage-window").inner_text() == f"{display_day(since)} – {display_day(latest)} · {len(ds):,} deck{'s' if len(ds) != 1 else ''}"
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
        copy_box = page.locator("#usage-copies")
        if not using:
            assert page.locator("#usage-stat").inner_text() == (f"No recorded {fmt} decks use this card." if ds else f"No recorded {fmt} deck data.")
            assert not page.locator("#partners .ygo-item, #usage-trend .by-month, #out .tile").count()
            assert not copy_box.is_visible() and not copy_box.locator("li").count()
            return
        n = len(using)
        # Recompute exact distributions from raw printed IDs and quantities,
        # including every alias and overlap across Main/Extra/Side.
        indices = range(3) if section == "all" else [("main", "extra", "side").index(section)]
        distribution = Counter(sum(qty for i in indices for code, qty in
                                   zip(d[8+i][::2], d[8+i][1::2])
                                   if aliases.get(str(code), code) == cid)
                               for d, _ in using)
        assert sum(distribution.values()) == n and all(qty > 0 for qty in distribution)
        assert copy_box.is_visible()
        assert copy_box.locator("p").inner_text() == "Copies per matching deck"
        items = copy_box.locator("li").all()
        assert [(int(row.get_attribute("data-copies")), int(row.get_attribute("data-decks"))) for row in items] == sorted(distribution.items())
        for row, (qty, deck_count) in zip(items, sorted(distribution.items())):
            assert row.locator("b").inner_text() == f"{qty}×"
            assert row.locator(".copy-exact").inner_text() == f"{deck_count:,} deck{'s' if deck_count != 1 else ''}"
            value = int(1000 * deck_count / n + .5) / 10
            display = "100%" if deck_count == n else ">99.9%" if value == 100 else "<0.1%" if value == 0 else f"{value:g}%"
            assert row.locator("span").first.inner_text() == display
            assert f"{deck_count:,} of {n:,} matching deck" in row.get_attribute("title")
        fits(page, "recorded card copy distribution")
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
            year, month = map(int, latest.split("-")[:2])
            months = [f"{(year * 12 + month - 1 - i) // 12:04d}-{(year * 12 + month - 1 - i) % 12 + 1:02d}" for i in range(5, -1, -1)]
            if period != "all":
                months = [month for month in months if month >= since[:7]]
            assert trend.locator("li").count() == len(months)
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
    # Date selection updates the whole cohort, including section counts, copies,
    # candidates, trends and archetype groups. It stays selected on Back.
    cid = next(c[0] for c in CATALOG if c[1] == "Ash Blossom & Joyous Spring")
    open_screen(page, url, f"#card/{cid}", "#usage-period")
    check_format("TCG")
    period = page.locator("#usage-period")
    assert period.input_value() == "all"
    assert period.locator("option").all_inner_texts() == ["All recorded", "30 days", "90 days", "Since the ban list"]
    for days in ("30", "list", "90"):
        period.select_option(days)
        check_usage("TCG", period=days)
        activate(page.locator('[data-usage-section="side"]'))
        check_usage("TCG", "side", days)
        activate(page.locator('[data-usage-section="all"]'))
    panel = page.locator("#usage-list-panel")
    activate(panel.locator("summary"))
    recorded = panel.locator(".tile.row").first
    recorded.wait_for()
    href = recorded.get_attribute("href")
    activate(recorded)
    page.wait_for_url("**" + href)
    page.locator(".deck-header").wait_for()
    page.locator(".back").click()
    page.wait_for_url(f"**#card/{cid}")
    period.wait_for()
    assert panel.get_attribute("open") is not None
    assert period.input_value() == "90"
    check_usage("TCG", period="90")
    activate(page.locator('[data-usage-fmt="OCG"]'))
    assert period.input_value() == "90"
    check_usage("OCG", period="90")
    period.select_option("30")
    check_usage("OCG", period="30")
    activate(page.locator('[data-usage-fmt="TCG"]'))
    check_usage("TCG", period="30")
    activate(page.locator('[data-usage-fmt="OCG"]'))
    period.select_option("all")
    check_usage("OCG")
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
    # A never-played card has no distribution or unnecessary empty panel.
    used_ids = set.union(*(parts["all"] for fmt_decks in by_format.values() for _, parts in fmt_decks))
    unused = next(c[0] for c in CATALOG if c[0] not in used_ids)
    open_screen(page, url, f"#card/{unused}", "#usage-stat")
    assert not page.locator("#usage-copies").is_visible()
    assert not page.locator("#usage-copies li").count()
    assert not page.locator("#usage-period").count()
    # Card played in the archive but absent from the selected recent window.
    starts = {fmt: (datetime.fromisoformat(max(DECK_DATA["events"][d[1]][1] for d, _ in fmt_decks)) - timedelta(days=29)).date().isoformat()
              for fmt, fmt_decks in by_format.items() if fmt_decks}
    recent_ids = set.union(*(parts["all"] for fmt, fmt_decks in by_format.items() for d, parts in fmt_decks
                              if DECK_DATA["events"][d[1]][1] >= starts[fmt]))
    cid = next(c[0] for c in CATALOG if c[0] in used_ids and c[0] not in recent_ids)
    open_screen(page, url, f"#card/{cid}", "#usage-period")
    page.locator("#usage-period").select_option("30")
    fmt = page.locator('.usage-formats [aria-pressed=true]').get_attribute("data-usage-fmt")
    check_usage(fmt, period="30")
    assert page.locator("#usage-period").is_visible()
    assert not page.locator("#usage-list-panel").is_visible()
    page.locator("#usage-period").select_option("all")
    check_usage(fmt)
    print(f"Verified card-specific format, section and copy counts, related cards, monthly trends, no-use state and Back ({'phone' if mobile else 'desktop'})")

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

    def expected(fmt, section, period="all", sort="recent"):
        latest = max(DECK_DATA["events"][d[1]][1] for d in DECK_DATA["decks"] if DECK_DATA["events"][d[1]][2] == fmt)
        since = "" if period == "all" else (datetime.fromisoformat(latest) - timedelta(days=int(period)-1)).date().isoformat()
        matches = [row for row in records if row[1][2] == fmt and since <= row[1][1] <= latest
                   and (section == "all" or row[2][section])]
        if sort == "finish":
            def recorded_place(label):
                return placing(label) if re.fullmatch(r"(winner|champion|runner-up|finalist|top [1-9]\d*|standing [1-9]\d*|[1-9]\d*(st|nd|rd|th) place)", label, re.I) else float("inf")
            return sorted(matches, key=lambda row: (recorded_place(row[0][4]), -int(row[1][1].replace("-", "")), row[0][0]))
        return sorted(sorted(matches, key=lambda row: (placing(row[0][4]), row[0][0])),
                      key=lambda row: row[1][1], reverse=True)

    def check_page(fmt, section, index, period="all", sort="recent"):
        matches = expected(fmt, section, period, sort)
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
    sort_control = page.locator("#usage-list-sort")
    assert sort_control.is_hidden()
    assert page.locator("#usage-lists .tile").count() == 0
    activate(panel.locator("summary"))
    page.locator("#usage-lists .tile.row").first.wait_for()
    check_page("TCG", "all", 0)
    activate(page.locator('#usage-lists [data-step="1"]'))
    check_page("TCG", "all", 1)
    unchanged = [page.locator(sel).inner_text() for sel in ("#usage-stat", "#usage-window", "#usage-copies", "#usage-sections", "#partners")]
    assert sort_control.input_value() == "recent"
    if mobile:
        sort_control.select_option("finish")
    else:
        sort_control.focus()
        sort_control.press("End")
        sort_control.press("Enter")
    assert sort_control.input_value() == "finish"
    check_page("TCG", "all", 0, sort="finish")
    assert [page.locator(sel).inner_text() for sel in ("#usage-stat", "#usage-window", "#usage-copies", "#usage-sections", "#partners")] == unchanged
    assert expected("TCG", "all")[0][0][0] != expected("TCG", "all", sort="finish")[0][0][0]
    sort_control.select_option("recent")
    check_page("TCG", "all", 0)
    page.locator("#usage-period").select_option("30")
    if expected("TCG", "all", "30"):
        check_page("TCG", "all", 0, "30")
    else:
        assert not panel.is_visible()
        assert not page.locator("#usage-lists .tile.row").count()
    page.locator("#usage-period").select_option("90")
    check_page("TCG", "all", 0, "90")
    sort_control.select_option("finish")
    check_page("TCG", "all", 0, "90", sort="finish")
    sort_control.select_option("recent")
    check_page("TCG", "all", 0, "90")
    page.locator("#usage-period").select_option("all")
    check_page("TCG", "all", 0)
    activate(page.locator('[data-usage-fmt="OCG"]'))
    check_page("OCG", "all", 0)
    activate(page.locator('[data-usage-section="side"]'))
    check_page("OCG", "side", 0)
    activate(page.locator('#usage-lists [data-step="1"]'))
    check_page("OCG", "side", 1)
    recent_href = page.locator("#usage-lists .tile.row").first.get_attribute("href")
    activate(page.locator("#usage-lists .tile.row").first)
    page.wait_for_url("**" + recent_href)
    page.locator(".deck-header").wait_for()
    assert page.locator(".back").inner_text() == "← Card"
    # Browsing from page two must keep the whole selected card cohort,
    # crossing the page boundary in the selected ordering rather than
    # jumping to unrelated decks from the same event.
    cohort = expected("OCG", "side")
    steps = page.get_by_role("group", name="Matching tournament lists")
    assert steps.locator("span").inner_text() == f"9 of {len(cohort)} matches"
    history_length = page.evaluate("history.length")
    activate(steps.locator('[data-step="-1"]'))
    page.wait_for_url(f"**#deck/{cohort[7][0][0]}")
    assert steps.locator("span").inner_text() == f"8 of {len(cohort)} matches"
    activate(steps.locator('[data-step="1"]'))
    page.wait_for_url("**" + recent_href)
    assert page.evaluate("history.length") == history_length
    fits(page, "matching tournament list navigation")
    page.locator(".back").click()
    page.wait_for_url(f"**#card/{cid}")
    panel.locator("summary").wait_for()
    assert panel.get_attribute("open") is not None
    assert page.locator('[data-usage-fmt="OCG"]').get_attribute("aria-pressed") == "true"
    assert page.locator('[data-usage-section="side"]').get_attribute("aria-pressed") == "true"
    assert sort_control.input_value() == "recent"
    check_page("OCG", "side", 1)
    # Forward restores the same ordered scope. A fresh direct deck link
    # still uses event navigation, not the card's previous list search.
    page.go_forward()
    page.wait_for_url("**" + recent_href)
    assert steps.locator("span").inner_text() == f"9 of {len(cohort)} matches"
    direct = page.context.new_page()
    try:
        direct.goto(url + recent_href)
        direct.locator(".deck-header").wait_for()
        assert direct.get_by_role("group", name="Matching tournament lists").count() == 0
        assert direct.locator(".back").inner_text() == "← Tournament"
    finally:
        direct.close()
    page.go_back()
    page.wait_for_url(f"**#card/{cid}")
    panel.locator("summary").wait_for()
    check_page("OCG", "side", 1)
    sort_control.select_option("finish")
    check_page("OCG", "side", 0, sort="finish")
    page.locator("#usage-period").select_option("90")
    # This card has no OCG Side Deck records in this recent period; don't show an empty sort.
    assert not expected("OCG", "side", "90", sort="finish")
    assert panel.is_hidden()
    assert sort_control.is_hidden()
    page.locator("#usage-period").select_option("all")
    assert sort_control.input_value() == "finish"
    activate(page.locator('[data-usage-section="side"]'))
    check_page("OCG", "side", 0, sort="finish")
    activate(page.locator('#usage-lists [data-step="1"]'))
    check_page("OCG", "side", 1, sort="finish")
    assert page.locator("#usage-lists .tile.row").first.evaluate(
        "e => e.getBoundingClientRect().top >= document.querySelector('.topbar').getBoundingClientRect().bottom - 1")
    if not mobile:
        assert page.locator("#usage-lists .tile.row").first.evaluate("e => e === document.activeElement")
    href = page.locator("#usage-lists .tile.row").first.get_attribute("href")
    activate(page.locator("#usage-lists .tile.row").first)
    page.wait_for_url("**" + href)
    page.locator(".deck-header").wait_for()
    assert page.locator(".back").inner_text() == "← Card"
    finish_cohort = expected("OCG", "side", sort="finish")
    assert steps.locator("span").inner_text() == f"9 of {len(finish_cohort)} matches"
    activate(steps.locator('[data-step="1"]'))
    page.wait_for_url(f"**#deck/{finish_cohort[9][0][0]}")
    page.locator(".back").click()
    page.wait_for_url(f"**#card/{cid}")
    panel.locator("summary").wait_for()
    assert panel.get_attribute("open") is not None
    assert page.locator('[data-usage-fmt="OCG"]').get_attribute("aria-pressed") == "true"
    assert page.locator('[data-usage-section="side"]').get_attribute("aria-pressed") == "true"
    assert sort_control.input_value() == "finish"
    check_page("OCG", "side", 1, sort="finish")
    activate(page.locator('[data-usage-fmt="Genesys"]'))
    assert panel.is_hidden()
    assert page.locator("#usage-lists .tile").count() == 0
    assert sort_control.is_hidden()
    activate(page.locator('[data-usage-fmt="TCG"]'))
    check_page("TCG", "all", 0, sort="finish")
    sort_control.select_option("recent")
    check_page("TCG", "all", 0)
    activate(panel.locator("summary"))
    page.wait_for_function("!document.querySelector('#usage-list-panel').open && !document.querySelector('#usage-lists .tile')")
    assert sort_control.is_hidden()
    print(f"Verified exact card tournament lists, recent/finish sorting, sections, copy counts, pagination and Back ({'phone' if mobile else 'desktop'})")


def check_card_usage_link(page, url, mobile=False):
    """A shared card research link opens the exact recorded filters, independently."""
    cid = 14558127  # Ash Blossom & Joyous Spring
    source = page.context.new_page()
    source.add_init_script("Object.defineProperty(navigator, 'clipboard', {value:{writeText:async text=>{window.__copied=text}}})")
    errors = []
    source.on("pageerror", lambda e: errors.append(str(e)))
    shared = None
    activate = lambda node: node.tap() if mobile else node.press("Enter")
    def ready(p):
        p.wait_for_url(f"**#card/{cid}")
        p.locator("#usage-list-panel").wait_for()
    def snapshot(p):
        return (p.locator('[data-usage-fmt][aria-pressed="true"]').inner_text(),
                p.locator("#usage-period").input_value(),
                p.locator('[data-usage-section][aria-pressed="true"]').get_attribute("data-usage-section"),
                p.locator("#usage-stat").inner_text(), p.locator("#usage-window").inner_text(),
                p.locator("#usage-copies").inner_text(),
                p.locator('[data-usage-qty][aria-pressed="true"]').get_attribute("data-usage-qty"),
                p.locator("#usage-list-find").input_value(), p.locator("#usage-list-sort").input_value(),
                p.locator("#usage-list-panel").get_attribute("open"),
                p.locator("#usage-lists .tile.row").evaluate_all("rows => rows.map(r => r.hash)"))
    try:
        source.goto(url + f"#card/{cid}")
        ready(source)
        assert source.locator("#usage-link").is_hidden()
        activate(source.locator('[data-usage-fmt="TCG"]'))
        source.locator("#usage-period").select_option("90")
        activate(source.locator('[data-usage-section="main"]'))
        activate(source.locator('[data-usage-qty="3"]'))
        source.locator("#usage-list-find").fill("Droll")
        source.locator("#usage-list-sort").select_option("finish")
        activate(source.locator('#usage-lists [data-step="1"]'))
        first = snapshot(source)
        assert len(first[-1]) == 8
        activate(source.locator("#usage-link"))
        source.locator("#usage-link", has_text="Copied").wait_for()
        copied = source.evaluate("window.__copied")
        assert copied.startswith(url + f"#card/{cid}/usage?")
        assert "qty=3" in copied and "listPage=2" in copied and "q=Droll" in copied
        shared = page.context.new_page()
        shared.on("pageerror", lambda e: errors.append(str(e)))
        shared.goto(copied)
        ready(shared)
        assert snapshot(shared) == first
        fits(shared, "shared card research")
        href = shared.locator("#usage-lists .tile.row").first.get_attribute("href")
        activate(shared.locator("#usage-lists .tile.row").first)
        shared.wait_for_url("**" + href)
        shared.go_back()
        ready(shared)
        assert snapshot(shared) == first
        # A separate direct link must not overwrite the first shared visit.
        shared.goto(url + "#home")
        shared.goto(url + f"#card/{cid}/usage?fmt=OCG&period=all&section=bad&open=1&qty=999&q=%3Cimg%3E&listPage=10000")
        ready(shared)
        assert shared.locator('[data-usage-fmt="OCG"]').get_attribute("aria-pressed") == "true"
        assert shared.locator("#usage-list-find").input_value() == "<img>"
        assert shared.locator("#usage-lists .tile.row").count() == 0
        assert not shared.locator('[data-usage-qty][aria-pressed="true"]').count()
        shared.go_back()
        shared.wait_for_url("**#home")
        shared.go_back()
        ready(shared)
        assert snapshot(shared) == first
        assert not errors, errors
    finally:
        if shared:
            shared.close()
        source.close()
    print(f"Verified shareable card tournament usage, exact filters and independent history ({'phone' if mobile else 'desktop'})")


def check_card_tournament_search(page, url, mobile=False):
    """Search only the inspected card's recorded format, period and section lists."""
    ash, droll = 14558127, 94145021
    aliases, events, decks = CARD_DATA["aliases"], DECK_DATA["events"], DECK_DATA["decks"]
    def ids(d, section="all"):
        parts = d[8:11] if section == "all" else [d[8 + ("main", "extra", "side").index(section)]]
        return {aliases.get(str(code), code) for part in parts for code in part[::2]}
    def cohort(fmt, period="all", section="all"):
        latest = max(events[d[1]][1] for d in decks if events[d[1]][2] == fmt)
        start = "" if period == "all" else (datetime.fromisoformat(latest) - timedelta(days=int(period)-1)).date().isoformat()
        return [d for d in decks if events[d[1]][2] == fmt and start <= events[d[1]][1] <= latest and ash in ids(d, section)]
    def placing(p):
        text = str(p or "").lower()
        if text in ("winner", "champion", "1st place"): return 1
        if text in ("runner-up", "finalist"): return 2
        m = re.search(r"\d+", text)
        return int(m.group()) if m else 9999
    def ordered(rows, sort="recent"):
        if sort == "finish":
            return sorted(rows, key=lambda d: (placing(d[4]) if re.fullmatch(r"(winner|champion|runner-up|finalist|top [1-9]\d*|standing [1-9]\d*|[1-9]\d*(st|nd|rd|th) place)", str(d[4]), re.I) else float("inf"), -int(events[d[1]][1].replace("-", "")), d[0]))
        return sorted(sorted(rows, key=lambda d: (placing(d[4]), d[0])), key=lambda d: events[d[1]][1], reverse=True)
    def activate(el):
        el.tap() if mobile else el.press("Enter")
    fresh = page.context.new_page()
    errors = []
    fresh.on("pageerror", lambda e: errors.append(str(e)))
    fresh.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    try:
        open_screen(fresh, url, f"#card/{ash}", "#usage-list-panel summary")
        activate(fresh.locator('[data-usage-fmt="TCG"]'))
        panel, search = fresh.locator("#usage-list-panel"), fresh.get_by_label("Filter tournament lists")
        rows, status = fresh.locator("#usage-lists .tile.row"), fresh.locator("#usage-list-matches")
        assert search.is_hidden() and status.is_hidden()
        activate(panel.locator("summary"))
        search.wait_for()
        assert status.is_hidden()
        usage_sels = ("#usage-stat", "#usage-window", "#usage-copies", "#usage-sections", "#partners", "#out")
        usage = lambda: [fresh.locator(sel).inner_text() for sel in usage_sels]
        unchanged = usage()
        def check(fmt, period="all", section="all", sort="recent", index=0, predicate=lambda d: droll in ids(d)):
            base = cohort(fmt, period, section)
            matches = ordered([d for d in base if predicate(d)], sort)
            assert rows.evaluate_all("els => els.map(e => Number(e.hash.slice(6)))") == [d[0] for d in matches[index*8:(index+1)*8]]
            if matches:
                assert status.inner_text() == f"{len(matches):,} of {len(base):,} deck{'s' if len(base) != 1 else ''}"
            else:
                assert status.inner_text() == "No matching decks."
                assert search.is_visible() and status.is_visible()
            fits(fresh, "card tournament list search")
            return matches
        # Click an existing copy-count tile to filter only the recorded lists.
        # Recalculate counts from raw printed IDs, including aliases and sections.
        def copies_in(d, section="all"):
            parts = d[8:11] if section == "all" else [d[8 + ("main", "extra", "side").index(section)]]
            return sum(qty for part in parts for code, qty in zip(part[::2], part[1::2])
                       if aliases.get(str(code), code) == ash)
        base = cohort("TCG")
        dist = Counter(copies_in(d) for d in base)
        qty = max(dist, key=dist.get)
        assert len(dist) > 1
        choice = fresh.locator(f'[data-usage-qty="{qty}"]')
        if mobile:
            fresh.set_viewport_size({"width": 320, "height": 720})
        activate(choice)
        assert panel.locator("summary").inner_text() == f"Tournament lists · {qty}×"
        assert panel.locator("summary").evaluate("e => e.getBoundingClientRect().top >= document.querySelector('.topbar').getBoundingClientRect().bottom - 1")
        assert choice.get_attribute("aria-pressed") == "true"
        assert int(choice.locator("span.copy-exact").inner_text().split()[0].replace(",", "")) == dist[qty]
        assert len(check("TCG", predicate=lambda d: copies_in(d) == qty)) == dist[qty]
        assert usage() == unchanged
        search.fill("Droll & Lock Bird")
        matches = check("TCG", predicate=lambda d: copies_in(d) == qty and droll in ids(d))
        assert len(matches) > 1
        href = rows.first.get_attribute("href")
        activate(rows.first)
        fresh.wait_for_url("**" + href)
        fresh.locator(".deck-header").wait_for()
        steps = fresh.get_by_role("group", name="Matching tournament lists")
        assert steps.locator("span").inner_text() == f"1 of {len(matches)} matches"
        assert steps.locator('[data-step="-1"]').is_disabled()
        activate(steps.locator('[data-step="1"]'))
        fresh.wait_for_url(f"**#deck/{matches[1][0]}")
        assert steps.locator("span").inner_text() == f"2 of {len(matches)} matches"
        fits(fresh, "filtered tournament list navigation")
        activate(fresh.locator(".back"))
        search.wait_for()
        assert choice.get_attribute("aria-pressed") == "true"
        assert search.input_value() == "Droll & Lock Bird"
        check("TCG", predicate=lambda d: copies_in(d) == qty and droll in ids(d))
        activate(fresh.locator("#usage-clear-qty"))
        assert choice.get_attribute("aria-pressed") == "false"
        assert fresh.locator("#usage-clear-qty").is_hidden()
        check("TCG")
        search.fill("")
        activate(choice)
        activate(fresh.locator('[data-usage-section="side"]'))
        assert fresh.locator("#usage-clear-qty").is_hidden()
        side = cohort("TCG", section="side")
        side_dist = Counter(copies_in(d, "side") for d in side)
        assert len(side_dist) > 1
        side_qty = max(side_dist, key=side_dist.get)
        activate(fresh.locator(f'[data-usage-qty="{side_qty}"]'))
        assert len(check("TCG", section="side", predicate=lambda d: copies_in(d, "side") == side_qty)) == side_dist[side_qty]
        fresh.locator("#usage-period").select_option("30")
        assert fresh.locator("#usage-clear-qty").is_hidden()
        fresh.locator("#usage-period").select_option("all")
        activate(fresh.locator('[data-usage-section="all"]'))
        assert usage() == unchanged
        assert status.is_hidden()
        if mobile:
            fresh.set_viewport_size({"width": 390, "height": 844})
        search.fill("Droll & Lock Bird")
        assert len(check("TCG")) > 8
        assert usage() == unchanged
        if not mobile:
            # The page's existing / shortcut still opens global quick search
            # while the new local filter is open, not the list search field.
            fresh.locator("#view").focus()
            fresh.keyboard.press("/")
            assert fresh.locator("#quick").is_visible()
            assert fresh.evaluate("document.activeElement.id") == "quick-find"
            fresh.keyboard.press("Escape")
            assert not fresh.locator("#quick").is_visible()
            assert search.input_value() == "Droll & Lock Bird"
            check("TCG")
        search.fill(str(droll))
        check("TCG")
        search.fill("Droll & Lock Bird + YCS Bologna")
        check("TCG", predicate=lambda d: droll in ids(d) and events[d[1]][0] == "YCS Bologna")
        search.fill("not-a-real-card-123456789")
        check("TCG", predicate=lambda d: False)
        assert usage() == unchanged
        search.fill("")
        assert status.is_hidden()
        base = ordered(cohort("TCG"))
        assert rows.evaluate_all("els => els.map(e => Number(e.hash.slice(6)))") == [d[0] for d in base[:8]]
        query = "Droll & Lock Bird"
        search.fill(query)
        activate(fresh.locator('#usage-lists [data-step="1"]'))
        check("TCG", index=1)
        fresh.locator("#usage-list-sort").select_option("finish")
        check("TCG", sort="finish")
        fresh.locator("#usage-period").select_option("30")
        check("TCG", "30", sort="finish")
        fresh.locator("#usage-period").select_option("all")
        activate(fresh.locator('[data-usage-section="side"]'))
        check("TCG", section="side", sort="finish")
        activate(fresh.locator('[data-usage-fmt="OCG"]'))
        check("OCG", sort="finish")
        activate(fresh.locator('[data-usage-section="side"]'))
        assert len(check("OCG", section="side", sort="finish")) > 8
        activate(fresh.locator('#usage-lists [data-step="1"]'))
        check("OCG", section="side", sort="finish", index=1)
        href = rows.first.get_attribute("href")
        activate(rows.first)
        fresh.wait_for_url("**" + href)
        fresh.locator(".deck-header").wait_for()
        activate(fresh.locator(".back"))
        search.wait_for()
        assert search.input_value() == query
        assert fresh.locator("#usage-list-sort").input_value() == "finish"
        assert fresh.locator('[data-usage-section="side"]').get_attribute("aria-pressed") == "true"
        check("OCG", section="side", sort="finish", index=1)
        # A later visit to the same card can change its search without overwriting
        # the older history entry. Navigate through ordinary card search links.
        fresh.locator('nav a[href="#cards"]').click()
        fresh.locator("#q").wait_for()
        fresh.locator("#q").fill(str(ash))
        activate(fresh.locator(f'#out a[data-card="{ash}"]'))
        search.wait_for()
        search.fill("no-such-card-7654321")
        assert status.inner_text() == "No matching decks."
        fresh.go_back()
        fresh.locator("#q").wait_for()
        fresh.go_back()
        search.wait_for()
        assert search.input_value() == query
        check("OCG", section="side", sort="finish", index=1)
        fresh.go_forward()
        fresh.locator("#q").wait_for()
        fresh.go_forward()
        search.wait_for()
        assert search.input_value() == "no-such-card-7654321"
        assert status.inner_text() == "No matching decks."
        assert not errors, errors
        print(f"Verified same-card list search, exact co-occurrences and independent visits ({'phone' if mobile else 'desktop'})")
    finally:
        fresh.close()


def check_card_finds(page, url, mobile=False):
    # Cards that search this one: named first, more on request, and kept open after Back.
    other = page.context.new_page()
    errors = []
    other.on("pageerror", lambda e: errors.append(str(e)))
    other.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    try:
        magician = next(c for c in CATALOG if c[1] == "Dark Magician")[0]
        other.goto(f"{url}#card/{magician}")
        found = other.locator("#finds .ygo-item")
        found.first.wait_for()
        assert other.locator("#finds h2").all_inner_texts() == ["Searched by"]
        assert found.count() == 8 and "Illusion of Chaos" in found.all_inner_texts()
        other.locator("#finds [data-more]").focus()
        other.keyboard.press("Enter")
        total = found.count()
        assert total > 8 and other.evaluate("document.activeElement === document.querySelectorAll('#finds .ygo-item')[8]")
        other.keyboard.press("Enter")
        other.wait_for_function("document.querySelector('h1')?.textContent !== 'Dark Magician'")
        other.go_back()
        other.wait_for_function("n => document.querySelector('h1')?.textContent === 'Dark Magician' && document.querySelectorAll('#finds .ygo-item').length === n", arg=total)
        assert other.evaluate("document.documentElement.scrollWidth <= innerWidth")
        # Changing the Usage format must update the existing finder badges
        # without collapsing Show more or changing the related-card order.
        card_ids = found.evaluate_all("links => links.map(a => +a.dataset.card)")
        def expected_badge(cid, fmt):
            row = CARD_BY_ID[cid]
            if fmt == "Genesys":
                if any(kind in row[2] for kind in ("Link", "Pendulum", "Token")):
                    return "Not allowed in Genesys"
                points = format_value(fmt, cid, row[11])
                return f"{points} Genesys points per copy" if points is not None and points > 0 else None
            limit = format_value(fmt, cid, row[10] if fmt == "OCG" else row[9])
            return f"{['Banned', 'Limited', 'Semi-Limited'][limit]} in {fmt}" if limit in (0, 1, 2) else None
        for fmt in ("Genesys", "OCG", "TCG"):
            button = other.locator(f'[data-usage-fmt="{fmt}"]')
            if mobile:
                button.tap()
            else:
                button.press("Enter")
                assert button.evaluate("el => el === document.activeElement")
            assert button.get_attribute("aria-pressed") == "true"
            assert found.evaluate_all("links => links.map(a => +a.dataset.card)") == card_ids
            actual = found.evaluate_all("links => links.map(a => a.querySelector('.ban-badge')?.getAttribute('aria-label') ?? null)")
            assert actual == [expected_badge(cid, fmt) for cid in card_ids], (fmt, actual)
            fits(other, "related-card format badges")
        print(f"Verified cards that search a card, show more, Back and format badges ({'phone' if mobile else 'desktop'})")
        # Real printed series can be embedded in words. These sources formerly
        # showed no Can search section at all, despite their actual card text.
        ids = {c[1]: c[0] for c in CATALOG}
        def all_matches(source, heading):
            other.goto(f"{url}#card/{ids[source]}")
            group = other.locator("#finds > div").filter(has=other.get_by_role("heading", name=heading, exact=True))
            group.locator(".ygo-item").first.wait_for()
            while group.locator("[data-more]").count():
                more = group.locator("[data-more]")
                if mobile:
                    more.tap()
                else:
                    more.press("Enter")
            return group, set(group.locator(".ygo-item").evaluate_all("links => links.map(a => +a.dataset.card)"))
        for source, targets, excluded in [
            ("Geargiarmor", ["Geargiaccelerator"], ["Geargiarmor", "Geargiagear"]),
            ("Infestation Infection", ["Evilswarm Kerykeion", "Steelswarm Moth"], ["Evilswarm Nightmare"]),
            ("Mementotlan Angwitch", ["Mementotlan Dark Blade"], ["Mementotlan Angwitch", "Mementotlan Bone Back"]),
            ("Qliphort Scout", ["Qliphort Helix"], ["Qliphort Scout", "Qliphort Genius"]),
            ("Dragonroid", ["Expressroid"], ["Speedroid Terrortop", "UFOroid Fighter"])
        ]:
            group, matched = all_matches(source, "Can search")
            assert {ids[n] for n in targets} <= matched, (source, matched)
            assert not ({ids[n] for n in excluded} & matched), (source, matched)
            fits(other, source + " compound name matches")
        # Reverse links also recognize the relationship and Back stays on the
        # expanded original search list, preserving the existing research flow.
        group, matched = all_matches("Geargiarmor", "Can search")
        link = group.locator(f'a[data-card="{ids["Geargiaccelerator"]}"]')
        if mobile:
            link.tap()
        else:
            link.press("Enter")
        other.locator("h1").wait_for()
        other.wait_for_function("document.querySelector('h1')?.textContent === 'Geargiaccelerator'")
        reverse = other.locator("#finds > div").filter(has=other.get_by_role("heading", name="Searched by", exact=True))
        reverse.locator(".ygo-item").first.wait_for()
        while reverse.locator("[data-more]").count():
            reverse.locator("[data-more]").click()
        assert reverse.locator(f'a[data-card="{ids["Geargiarmor"]}"]').count() == 1
        other.locator(".back").click()
        group.locator(".ygo-item").first.wait_for()
        assert set(group.locator(".ygo-item").evaluate_all("links => links.map(a => +a.dataset.card)")) == matched
        print(f"Verified compound search relationships and exclusions ({'phone' if mobile else 'desktop'})")
        assert not errors, errors
    finally:
        other.close()



def check_card_finder_navigation_race(page, url, mobile=False):
    """An unfinished card-text request must never render into a later card."""
    other = page.context.new_page()
    pending, errors = [], []
    other.on("pageerror", lambda e: errors.append(str(e)))
    other.route("**/data/text.json?*", lambda route: pending.append(route))
    ids = {c[1]: c[0] for c in CATALOG}
    def open_card(name):
        other.goto(f"{url}#card/{ids[name]}")
        other.get_by_role("heading", name=name, exact=True).wait_for()
    try:
        open_card("Dark Magician")
        # The first visit starts a shared, deliberately stalled text request.
        for _ in range(50):
            if pending:
                break
            other.wait_for_timeout(20)
        assert len(pending) == 1
        open_card("Geargiarmor")
        pending[0].continue_()
        other.locator("#finds .ygo-item").first.wait_for()
        other.wait_for_function("document.querySelector('#t')?.textContent.includes('Geargia')")
        assert other.locator("#finds a[data-card='%s']" % ids["Geargiaccelerator"]).count() == 1
        assert other.locator("#finds a[data-card='%s']" % ids["Illusion of Chaos"]).count() == 0
        actual = other.locator("#finds").inner_html()
        # A fresh visit to the same card must render exactly the same results.
        open_card("Dark Magician")
        other.locator("#finds .ygo-item").first.wait_for()
        open_card("Geargiarmor")
        other.locator("#finds .ygo-item").first.wait_for()
        assert other.locator("#finds").inner_html() == actual
        assert not errors, errors
        fits(other, "related card navigation while loading")
        print(f"Verified rapid card navigation with delayed card text ({'phone' if mobile else 'desktop'})")
    finally:
        other.close()


def check_card_format_context(page, url, mobile=False):
    """A card opens in the research format it came from, without losing history."""
    ctx = page.context
    # Separate page keeps the existing shared test context's filters untouched.
    other = ctx.new_page()
    errors = []
    other.on("pageerror", lambda e: errors.append(str(e)))
    other.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    try:
        ash = next(c for c in CATALOG if c[1] == "Ash Blossom & Joyous Spring")
        maxx = next(c for c in CATALOG if c[1] == 'Maxx "C"')
        cid = ash[0]
        aliases = CARD_DATA["aliases"]
        def activate(control):
            if mobile:
                control.tap()
            else:
                control.focus()
                other.keyboard.press("Enter")
        def fmt(expected):
            chosen = other.locator('.usage-formats [aria-pressed="true"]')
            chosen.wait_for()
            assert chosen.get_attribute("data-usage-fmt") == expected
            assert other.locator("#usage-stat").inner_text().find(expected) >= 0
            fits(other, "card format context")
        def open_card(control, card_id=cid):
            activate(control)
            other.wait_for_url(f"**#card/{card_id}")
            other.locator(".usage-formats").wait_for()
        def search_in(format_):
            activate(other.locator(f'[data-fmt="{format_}"]'))
            other.locator("#q").fill(ash[1])
            open_card(other.locator(f'#out [data-card="{cid}"]'))
            fmt(format_)

        other.goto(url + "#cards")
        search_in("OCG")
        # Keep an earlier visit to the same card distinct from a new visit.
        activate(other.locator('[data-usage-fmt="Genesys"]'))
        other.locator("#usage-period").select_option("30")
        fmt("Genesys")
        activate(other.locator('nav a[href="#cards"]'))
        other.wait_for_url("**#cards")
        search_in("TCG")
        assert other.locator("#usage-period").input_value() == "30"
        other.go_back()
        assert other.locator("#q").input_value() == ash[1]
        other.go_back()
        other.wait_for_url(f"**#card/{cid}")
        fmt("Genesys")
        assert other.locator("#usage-period").input_value() == "30"
        other.go_forward()
        other.go_forward()
        fmt("TCG")
        activate(other.locator(".back"))
        assert other.locator("#q").input_value() == ash[1]
        search_in("Genesys")
        fmt("Genesys")

        # Both image grids and links in the same explicit format carry context.
        for format_ in ("OCG", "Genesys"):
            row = next(d for d in DECK_DATA["decks"] if DECK_DATA["events"][d[1]][2] == format_ and
                       cid in {aliases.get(str(code), code) for part in d[8:] for code in part[::2]})
            other.goto(url + f"#deck/{row[0]}")
            open_card(other.locator(f'.deck-section [data-card="{cid}"]').first)
            fmt(format_)
            activate(other.locator(".back"))
            other.wait_for_url(f"**#deck/{row[0]}")

        # Restriction rows, type comparison/copy rows and event cards also
        # come from a specific format, not from the generic catalog.
        for format_ in ("OCG", "Genesys"):
            assert cid in FORMAT_VALUES[format_]
            other.goto(url + "#banlist")
            activate(other.locator(f'[data-fmt="{format_}"]'))
            other.locator("#q").fill(ash[1])
            open_card(other.locator(f'#out [data-card="{cid}"]'))
            fmt(format_)
            activate(other.locator(".back"))
            assert other.locator("#q").input_value() == ash[1]
        other.goto(url + "#type/OCG/Sky%20Striker")
        activate(other.locator('[data-view="copies"]'))
        row = other.locator('#sample-list a[data-card]').first
        row.wait_for()
        open_card(row, int(row.get_attribute("data-card")))
        fmt("OCG")
        activate(other.locator(".back"))
        assert other.locator('[data-view="copies"]').get_attribute("aria-pressed") == "true"
        other.goto(url + "#compare/OCG/Sky%20Striker|Branded")
        row = other.locator('.ygo-item').first
        row.wait_for()
        open_card(row, int(row.get_attribute("data-card")))
        fmt("OCG")
        events = Counter(d[1] for d in DECK_DATA["decks"] if DECK_DATA["events"][d[1]][2] == "Genesys")
        event = next(i for i, n in events.items() if n >= 8)
        other.goto(url + f"#event/{event}")
        activate(other.locator("#event-cards summary"))
        row = other.locator('#event-cards .ygo-item').first
        row.wait_for()
        open_card(row, int(row.get_attribute("data-card")))
        fmt("Genesys")
        other.goto(url + "#home")
        other.locator("#find").fill("")
        activate(other.locator('[data-home-cards="OCG only"]'))
        row = other.locator('.home-rising .ygo-item').first
        row.wait_for()
        open_card(row, int(row.get_attribute("data-card")))
        fmt("OCG")

        # General Home searches are not a format filter. Maxx C's largest
        # recorded sample is OCG, even if its Home thumbnail has a TCG badge.
        other.goto(url + "#home")
        other.locator("#find").fill(maxx[1])
        open_card(other.locator(f'#out [data-card="{maxx[0]}"]'), maxx[0])
        fmt("OCG")
        assert not errors, errors
    finally:
        other.close()
    print(f"Verified card source format, history and generic search ({'phone' if mobile else 'desktop'})")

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


def check_home_deck_type_search(page, url, mobile=False):
    # Home searches every recorded date and format. The full list must show
    # exactly that same cohort, not inherit a previous narrow deck filter.
    query = "DrAgOn"
    expected = {}
    for row in DECK_DATA["decks"]:
        archetype = row[3]
        if archetype != "Unknown" and query.lower() in archetype.lower():
            key = (DECK_DATA["events"][row[1]][2], archetype)
            expected[key] = expected.get(key, 0) + 1
    assert len(expected) > 24 and len({key[0] for key in expected}) > 1

    def keys():
        rows = page.locator("#out a.tile.type")
        return [tuple(unquote(href[len("#type/"):]).split("/", 1))
                for href in rows.evaluate_all("els => els.map(e => e.getAttribute('href'))")]

    def activate(control):
        if mobile:
            control.tap()
        else:
            control.focus()
            page.keyboard.press("Enter")

    page.goto(url + "#types")
    page.locator("#type-period").wait_for()
    activate(page.locator('[data-fmt="OCG"]'))
    page.locator("#type-period").select_option("30")
    page.locator("#sort").select_option("price")
    page.locator("#q").fill("previous search")
    page.goto(url + "#home")
    home_search = page.locator("#find")
    home_search.wait_for()
    home_search.fill(query)
    link = page.locator('#out a[data-find][href="#types"]')
    assert link.inner_text() == f"See {len(expected):,} deck types →"
    preview = keys()
    assert len(preview) == 4 and set(preview) <= expected.keys()
    fits(page, "Home deck type matches")
    activate(link)
    page.wait_for_url("**#types")
    page.locator("#type-period").wait_for()
    assert page.locator("#q").input_value() == query
    assert page.locator('[data-fmt="All"]').get_attribute("aria-pressed") == "true"
    assert page.locator("#type-period").input_value() == "all"
    assert page.locator("#sort").input_value() == ""
    assert page.locator('#sort [value="price"]').evaluate("e => e.disabled && e.hidden")
    assert keys()[:4] == preview
    matched = {}
    while True:
        page_keys = keys()
        texts = page.locator("#out a.tile.type").all_inner_texts()
        for key, text in zip(page_keys, texts):
            assert key in expected and key not in matched
            n = expected[key]
            assert re.search(rf"(?<![\d,]){n:,} decks?\b", text), (key, text)
            matched[key] = n
        next_page = page.locator('#out [data-step="1"]')
        if not next_page.count() or next_page.is_disabled():
            break
        activate(next_page)
    assert matched == expected
    fits(page, "all Home deck type matches")

    # Browser Back keeps the Home query; entering again resets the result page.
    page.go_back()
    page.wait_for_url("**#home")
    home_search.wait_for()
    assert home_search.input_value() == query
    assert keys() == preview and link.is_visible()
    activate(link)
    page.wait_for_url("**#types")
    assert keys()[:4] == preview
    assert "Page 1 of" in page.locator("#out .pager").inner_text()
    page.go_back()
    page.wait_for_url("**#home")
    home_search.wait_for()
    home_search.fill("pendulum")
    assert 0 < len(keys()) <= 4 and not link.count()
    home_search.fill("")
    # Return to the ordinary research defaults for later isolated checks.
    page.goto(url + "#types")
    activate(page.locator('[data-fmt="TCG"]'))
    page.locator("#q").fill("")
    page.locator("#type-period").select_option("30")
    print(f"Verified all {len(expected)} Home deck-type matches, exact cohort, paging and Back ({'phone' if mobile else 'desktop'})")


def check_home_cards(page, url, mobile=False):
    """Each Home card view matches its full Card Search, and Back and a cleared search keep the view."""
    def cards(area):
        return page.eval_on_selector_all(f"{area} .ygo-item", "items => items.map(i => i.dataset.card + ' ' + i.textContent)")

    page.goto(url + "#home")
    for name, sort, fmt, limit in (("Rising", "Rising", "TCG", ""), ("New", "New in decks", "TCG", ""), ("OCG only", "Most played", "OCG", "ocg")):
        page.locator(f'[data-home-cards="{name}"]').click()
        assert page.locator('.home-cards [aria-pressed="true"]').inner_text() == name
        shown = cards(".home-rising")
        assert 0 < len(shown) <= 8, shown
        page.locator("#find").fill("dark magician")
        page.locator("#find").fill("")
        assert cards(".home-rising") == shown, "clearing a search keeps the view"
        fits(page, "home cards")
        page.locator("[data-home-all]").click()
        page.locator("#sort").wait_for()
        assert page.locator("#sort").input_value() == sort and page.locator("#card-limit").input_value() == limit
        assert page.locator(f'[data-fmt="{fmt}"]').get_attribute("aria-pressed") == "true"
        full = cards("#out")
        ids = [text.split()[0] for text in shown]
        assert [text.split()[0] for text in full[:8]] == ids, name
        if name == "New":
            assert full[:8] == shown and "First recorded" in page.locator("#out .caption").inner_text()
        page.locator('nav a[href="#home"]').click()
        page.locator(".home-cards").wait_for()
        assert cards(".home-rising") == shown, "Home remembers the view"
    # Leave Card Search as later checks expect it.
    page.goto(url + "#cards")
    page.locator("#card-clear").click()
    page.locator('[data-fmt="TCG"]').click()
    print("Verified Home's rising, new and OCG-only cards" + (" (phone)" if mobile else ""))


def check_new_windows(page, url, mobile=False):
    """New card and deck-type tags use the same format-specific 30-day cohort."""
    events, decks = DECK_DATA["events"], DECK_DATA["decks"]
    aliases = CARD_DATA["aliases"]
    def ids(row, section):
        parts = row[8:] if section == "all" else [row[8 + ("main", "extra", "side").index(section)]]
        return {int(aliases.get(str(cid), cid)) for part in parts for cid in part[::2]}
    def norm_type(name):
        folded = ''.join(c for c in unicodedata.normalize('NFKD', name.lower()) if not unicodedata.combining(c))
        return ' '.join(sorted(re.sub(r'[^a-z0-9]+', ' ', folded).split()))
    def date_label(day):
        return f"{day.strftime('%b')} {day.day}, {day.year}"
    for fmt, status_index in (("TCG", 9), ("OCG", 10), ("Genesys", 11)):
        recorded = [r for r in decks if events[r[1]][2] == fmt]
        end = max(datetime.fromisoformat(events[r[1]][1]) for r in recorded)
        start = end - timedelta(days=29)
        recent = [r for r in recorded if start <= datetime.fromisoformat(events[r[1]][1]) <= end]
        old = [r for r in recorded if datetime.fromisoformat(events[r[1]][1]) < start]
        known = set().union(*(ids(r, 'all') for r in old))
        range_label = (f"{start.strftime('%b')} {start.day}" if start.year == end.year else date_label(start)) + '–' + date_label(end)
        caption = f"First recorded · {range_label} · {len(recent):,} decks"
        page.goto(url + '#cards')
        page.locator('#section').wait_for()
        clear = page.locator('#card-clear')
        if clear.is_visible(): clear.click()
        page.locator(f'[data-fmt="{fmt}"]').click()
        page.locator('#sort').select_option('New in decks')
        for section in ('all', 'extra'):
            expected = Counter(cid for r in recent for cid in ids(r, section) if cid not in known and cid in CARD_BY_ID
                               and format_value(fmt, cid, CARD_BY_ID[cid][status_index]) is not None)
            page.locator('#section').select_option(section)
            assert caption in page.locator('#out .caption').first.inner_text()
            while page.locator('#more').is_visible(): page.locator('#more').click()
            got = {int(row.get_attribute('data-card')): row.locator('.usage-label').inner_text() for row in page.locator('#out .ygo-item').all()}
            assert set(got) == set(expected), (fmt, section, set(got)^set(expected))
            assert all(got[cid] == f"{n:,} deck{'s' if n != 1 else ''}" for cid, n in expected.items())
        page.locator('#q').fill('zzzzzz no such card')
        assert caption in page.locator('#out .caption').first.inner_text()
        assert page.locator('#out .ygo-item').count() == 0
        fits(page, 'exact new card window')
        page.locator('#card-clear').click()
        # New first and the badge's date tooltip must follow the same format.
        known_types = {norm_type(r[3]) for r in old}
        expected_types = {r[3] for r in recent if r[3] != 'Unknown' and norm_type(r[3]) not in known_types}
        page.goto(url + '#types')
        page.locator('#type-period').wait_for()
        page.locator('#q').fill('')
        page.locator(f'[data-fmt="{fmt}"]').click()
        page.locator('#type-period').select_option('all')
        page.locator('#sort').select_option('new')
        found = set()
        while True:
            ordinary = False
            for row in page.locator('#out a.tile.type').all():
                _, name = unquote(row.get_attribute('href')[len('#type/'):]).split('/', 1)
                new = row.locator('.debut')
                if name in expected_types:
                    assert not ordinary and new.count() == 1, (fmt, name)
                    assert new.get_attribute('title') == f'First recorded in {fmt} · {range_label}'
                    found.add(name)
                else:
                    assert not new.count()
                    ordinary = True
            if ordinary or found == expected_types: break
            page.locator('#out [data-step="1"]').click()
        assert found == expected_types, (fmt, found ^ expected_types)
        fits(page, 'exact new deck-type window')
        page.locator('#sort').select_option('')
        page.locator('#type-period').select_option('30')
    page.locator('[data-fmt="TCG"]').click()
    page.goto(url + '#cards')
    page.locator('#section').wait_for()
    page.locator('[data-fmt="TCG"]').click()
    print(f"Verified exact per-format New card and deck-type windows, counts, sections and filters ({'phone' if mobile else 'desktop'})")


def check_home_overview(page, url, mobile=False):
    """Home overview is a fresh broad search; ordinary tabs retain filters."""
    def activate(control):
        if mobile:
            control.tap()
        else:
            control.focus()
            page.keyboard.press("Enter")

    events = DECK_DATA["events"]
    event_ids = {row[1] for row in DECK_DATA["decks"]}
    # The Home ranking shares the exact TCG-specific 30-day cohort used in Deck Types.
    tcg = [row for row in DECK_DATA["decks"] if events[row[1]][2] == "TCG"]
    end = max(datetime.fromisoformat(events[row[1]][1]) for row in tcg)
    start = end - timedelta(days=29)
    recent = [row for row in tcg if start <= datetime.fromisoformat(events[row[1]][1]) <= end]
    expected = Counter(row[3] for row in recent if row[3] != "Unknown")
    page.goto(url + "#home")
    page.locator("#find").wait_for()
    page.locator("#find").fill("")
    page.get_by_role("heading", name="Latest TCG tournaments", exact=True).wait_for()
    top = page.get_by_role("region", name="Top TCG decks", exact=True)
    top.wait_for()
    date_label = lambda d: f"{d.strftime('%b')} {d.day}, {d.year}"
    first_day = f"{start.strftime('%b')} {start.day}" if start.year == end.year else date_label(start)
    assert top.locator(".home-deck-window").inner_text() == f"{first_day}–{date_label(end)} · {len(recent):,} deck{'s' if len(recent) != 1 else ''}"
    ranked = top.locator("a.tile.type").all()
    assert len(ranked) == min(4, len(expected))
    counts = sorted(expected.values(), reverse=True)[:4]
    for tile, count in zip(ranked, counts):
        fmt, name = unquote(tile.get_attribute("href")[len("#type/"):]).split("/", 1)
        assert fmt == "TCG" and expected[name] == count
        assert f"{count:,} deck" in tile.inner_text()
    fits(page, "exact Home TCG cohort")
    if mobile:
        page.set_viewport_size({"width": 320, "height": 844})
        fits(page, "320px Home cohort")
        page.set_viewport_size({"width": 390, "height": 844})
    for route, period_id, filter_id, label in (
        ("events", "event-period", "event-kind", "All tournaments"),
        ("types", "type-period", "sort", "All deck types"),
    ):
        page.goto(url + "#" + route)
        query = page.locator("#q")
        query.wait_for()
        activate(page.locator('[data-fmt="OCG"]'))
        period = page.locator("#" + period_id)
        period.select_option("30")
        selector = page.locator("#" + filter_id)
        selector.select_option(index=1)
        prior = selector.input_value()
        assert prior
        query.fill("no such result zzzzzz")
        assert not page.locator("#out .tile").count()

        page.goto(url + "#home")
        page.locator("#find").wait_for()
        page.locator("#find").fill("")
        # A normal tab visit is not a fresh search.
        activate(page.locator(f'nav a[href="#{route}"]'))
        assert query.input_value() == "no such result zzzzzz"
        assert period.input_value() == "30"
        assert selector.input_value() == prior
        assert page.locator('[data-fmt="OCG"]').get_attribute("aria-pressed") == "true"
        page.goto(url + "#home")
        page.locator("#find").wait_for()
        activate(page.get_by_role("link", name=label + " →", exact=True))
        page.wait_for_url("**#" + route)
        assert query.input_value() == ""
        assert period.input_value() == "all"
        assert selector.input_value() == ""
        assert page.locator('[data-fmt="All"]').get_attribute("aria-pressed") == "true"
        rows = page.locator("#out .tile")
        assert rows.count() == 24
        if route == "events":
            assert f"{len(event_ids):,} tournament" in page.locator("#event-window").inner_text()
            result_ids = [int(h.split("/")[-1]) for h in rows.evaluate_all("els => els.map(e => e.hash)")]
            assert all(i in event_ids for i in result_ids)
            assert events[result_ids[0]][1] == max(events[i][1] for i in event_ids)
        else:
            counts = Counter((events[row[1]][2], row[3]) for row in DECK_DATA["decks"] if row[3] != "Unknown")
            first = tuple(unquote(rows.first.get_attribute("href")[len("#type/"):]).split("/", 1))
            assert counts[first] == max(counts.values())
        fits(page, label)
        page.go_back()
        page.wait_for_url("**#home")
        assert page.locator("#find").input_value() == ""
    print(f"Verified fresh unfiltered Home overview links and retained normal-tab filters ({'phone' if mobile else 'desktop'})")


def check_did_you_mean(page, url, mobile=False):
    """A misspelled name offers the closest ones. A real name hidden by a filter doesn't."""
    ash = next(row for row in CATALOG if row[1] == "Ash Blossom & Joyous Spring")[0]
    page.goto(url + "#home")
    find = page.locator("#find")
    find.wait_for()
    find.fill("ash blosom")
    assert page.locator("#out h2").first.inner_text() == "Did you mean"
    assert page.locator("#out .ygo-item").first.get_attribute("href") == f"#card/{ash}"
    find.fill("angelchy")
    assert page.locator("#out a.tile.type").first.inner_text().startswith("Angelechy")
    fits(page, "Home suggestions")
    find.fill("zzzzzz")
    assert page.locator("#out").inner_text() == "No matches. Try another search."
    find.fill("ash blossom")
    assert "Did you mean" not in page.locator("#out").inner_text()
    find.fill("")
    page.goto(url + "#cards")
    search = page.locator("#q")
    search.wait_for()
    search.fill("ash blosom")
    assert page.locator("#out [role=status]").inner_text() == "Did you mean"
    assert page.locator("#out .ygo-item").first.get_attribute("href") == f"#card/{ash}"
    page.locator("#kind").select_option("Spells")
    assert not page.locator(f'#out [data-card="{ash}"]').count()
    search.fill("ash blossom & joyous spring")
    assert "No TCG matches" in page.locator("#out").inner_text()
    page.locator("#kind").select_option("All cards")
    search.fill("")
    page.goto(url + "#types")
    page.locator("#type-period").wait_for()
    page.locator("#q").fill("angelchy")
    assert page.locator("#out [role=status]").inner_text() == "Did you mean"
    assert page.locator("#out a.tile.type").first.inner_text().startswith("Angelechy")
    fits(page, "Deck Types suggestions")
    page.locator("#q").fill("")
    print(f"Verified suggestions for misspelled names ({'phone' if mobile else 'desktop'})")


def check_removed_builder(page, url, mobile=False):
    # Seed fictional prior data before the app runs; monitor access, not just writes.
    # The test's raw getters deliberately bypass the instrumentation.
    page.add_init_script("""(() => {
        const keys = ['decklab-deck', 'decklab-draft-meta', 'decklab-decks', 'decklab-owned'];
        const sessionKey = 'decklab-ui';
        const get = Storage.prototype.getItem, set = Storage.prototype.setItem;
        const remove = Storage.prototype.removeItem, clear = Storage.prototype.clear;
        if (!get.call(sessionStorage, '__retiredFixture')) {
            keys.forEach(key => set.call(localStorage, key, 'fictional prior ' + key));
            set.call(sessionStorage, sessionKey, JSON.stringify({check: {q: 'private fictional draft'}, owned: {q: 'private fictional owned'}}));
            set.call(sessionStorage, '__retiredFixture', '1');
        }
        window.__retiredAccess = [];
        const watched = (store, key) => store === localStorage ? keys.includes(key) : store === sessionStorage && key === sessionKey;
        const record = (store, key, method) => { if (watched(store, key)) window.__retiredAccess.push([method,key]); };
        Storage.prototype.getItem = function(key) { record(this,key,'get'); return get.call(this,key); };
        Storage.prototype.setItem = function(key,value) { record(this,key,'set'); return set.call(this,key,value); };
        Storage.prototype.removeItem = function(key) { record(this,key,'remove'); return remove.call(this,key); };
        Storage.prototype.clear = function() { window.__retiredAccess.push(['clear']); return clear.call(this); };
        window.__retiredValues = () => [...keys.map(key => get.call(localStorage,key)), get.call(sessionStorage,sessionKey)];
    })()""")
    forbidden = ('a[href^="#check"],a[href^="#owned"],#add-to-deck,#add-to-side,#edit-copy,'
                 '.draft-compare,.saved-compare,#need,#deck-text,#owned-text,#my-decks,#save-form,input[type=file]')
    labels = re.compile(r"Build or check a deck|Build a deck|Deck builder|Edit a copy|Decks I can build|Compare with my deck|My decks|Add to (?:Main|Extra|Side) Deck", re.I)
    def absent():
        assert not page.locator(forbidden).count()
        assert not labels.search(page.locator("#view").inner_text())
        assert page.evaluate("window.__retiredAccess") == []
        # The old functionality itself must no longer ship in the public runtime.
        assert page.evaluate("""() => [
            'readDecks', 'saveDeck', 'freeName', 'editDeck', 'moveDeck', 'fixProblem',
            'shareCode', 'readShare', 'copiesOwned', 'mergeOwned', 'neededCards',
            'missingCardText', 'missingCardPrice', 'buildableDecks', 'suggestCards'
        ].every(name => !Object.hasOwn(window.DeckLab, name))""")
        fits(page, "research-only")
    page.goto(url + "?retired-fixture=1#home")
    url += "?retired-fixture=1"
    page.locator("#find").wait_for()
    original = page.evaluate("window.__retiredValues()")
    assert original[0] == "fictional prior decklab-deck" and "private fictional draft" in original[-1]
    absent()
    for legacy in ("#check", "#check/TCG/fictional-share", "#owned"):
        page.goto(url + "#home")
        page.locator("#find").wait_for()
        page.goto(url + legacy)
        page.wait_for_url("**#types")
        page.locator("#type-period").wait_for()
        absent()
        page.go_back()
        page.wait_for_url("**#home")
        page.locator("#find").wait_for()
        absent()
    page.goto(url + "#types")
    page.locator("#type-period").wait_for()
    absent()
    page.locator("#out a.tile").first.click()
    page.locator("#follow").wait_for()
    absent()
    page.goto(url + "#card/14558127")
    page.locator(".card-page h1").wait_for()
    absent()
    deck = next(d for d in DECK_DATA["decks"] if sum(d[8][1::2]) >= 40 and all(
        int(code) in CARD_BY_ID or CARD_DATA["aliases"].get(str(code)) in CARD_BY_ID
        for raw in d[8:] for code in raw[::2]))
    page.goto(url + f"#deck/{deck[0]}")
    page.locator("#ydk").wait_for()
    absent()
    assert page.locator("#ydk").is_enabled()
    for selector in ("#copy", "#print", ".deck-compare", ".test-hand"):
        assert page.locator(selector).is_visible(), selector
    assert page.evaluate("window.__retiredValues()") == original
    # Reload legacy sharing URL; the prior session key survives pagehide unchanged.
    page.goto(url + "&reloaded=1#check/TCG/fictional-share")
    page.wait_for_url("**#types")
    page.reload()
    page.locator("#type-period").wait_for()
    absent()
    assert page.evaluate("window.__retiredValues()") == original
    print(f"Verified research-only routes, legacy redirects and untouched prior storage ({'phone' if mobile else 'desktop'})")


def check_card_section(page, url, mobile=False):
    page.goto(url + "#cards")
    # Wait for the catalog to load before intentionally reloading the route.
    page.get_by_label("Played in").wait_for()
    page.reload()  # drop filters left by earlier checks
    section = page.get_by_label("Played in")
    section.wait_for()
    page.locator('[data-fmt="TCG"]').click()

    def expected(fmt, part):
        decks = [d for d in DECK_DATA["decks"] if DECK_DATA["events"][d[1]][2] == fmt]
        seen, copies = Counter(), Counter()
        for d in decks:
            rows = d[{"main": 8, "extra": 9, "side": 10}[part]]
            pairs = Counter()
            for card, n in zip(rows[::2], rows[1::2]):
                pairs[CARD_DATA["aliases"].get(str(card), card)] += n
            seen.update(pairs.keys())
            copies.update(pairs)
        return sorted(seen, key=lambda i: (-seen[i], -copies[i], i)), seen, len(decks)

    def ids():
        return page.locator("#out .ygo-item").evaluate_all("els => els.map(e => Number(e.dataset.card))")

    for fmt in ("TCG", "OCG", "Genesys"):
        page.locator(f'[data-fmt="{fmt}"]').click()
        for part, label in (("main", "Main Deck"), ("extra", "Extra Deck"), ("side", "Side Deck")):
            section.select_option(part)
            ranked, seen, total = expected(fmt, part)
            assert ids() == ranked[:32], (fmt, part)
            assert page.locator("#out h2").inner_text() == f"Most played · {fmt} {label}s"
            first = page.locator("#out .usage-label").first.inner_text()
            assert first == f"{seen[ranked[0]]:,} decks · {int(seen[ranked[0]] / total * 100 + .5)}%", first
            if part == "main" and len(ranked) > 32:
                more = page.locator("#out #more")
                assert more.inner_text() == f"Show {min(32, len(ranked) - 32)} more"
                if mobile:
                    more.tap()
                else:
                    more.focus()
                    more.press("Enter")
                assert ids() == ranked[:64], (fmt, part)
                assert page.locator("#out .ygo-rank").nth(32).get_attribute("aria-label") == "Popularity rank 33"
                assert page.locator("#out .ygo-item").nth(32).evaluate("(el) => el === document.activeElement")
                newly_revealed = page.locator("#out .ygo-item").nth(32)
                newly_revealed.click()
                page.locator(".card-page").wait_for()
                page.go_back()
                section.wait_for()
                assert section.input_value() == part and ids() == ranked[:64]
                assert page.locator('[data-fmt="' + fmt + '"]').get_attribute("aria-pressed") == "true"
                fits(page, "expanded popularity ranks")
    # Extra Deck combines with each subtype, change in share, and a real copied search.
    page.locator('[data-fmt="TCG"]').click()
    section.select_option("extra")
    _, extra_seen, _ = expected("TCG", "extra")
    for kind in ("Fusion", "Synchro", "Xyz", "Link"):
        page.locator("#kind").select_option(kind)
        page.locator("#sort").select_option("Name A–Z")
        assert ids() and all(i in extra_seen and kind.lower() in CARD_BY_ID[i][2].lower() for i in ids()), kind
    page.locator("#kind").select_option("All cards")
    for sort in ("Rising", "Falling", "Most deck types", "New in decks"):
        page.locator("#sort").select_option(sort)
        assert ids() and all(i in extra_seen for i in ids()), sort
        if sort in ("Rising", "Falling"):
            assert "Share of recorded decks · Extra Deck" in page.locator("#out .caption").first.inner_text()
    before = ids()
    page.locator("#out .ygo-item").first.click()
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    page.wait_for_url("**#cards")
    section.wait_for()
    assert section.input_value() == "extra" and ids() == before
    page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {writeText: async text => { window.__extraCopied = text; }}})")
    page.locator("#card-link").click()
    page.locator("#card-link", has_text="Copied").wait_for()
    copied = page.evaluate("window.__extraCopied")
    assert "section=extra" in copied
    page.locator("#card-clear").click()
    page.goto(url + "#home")
    page.goto(copied)
    section.wait_for()
    assert section.input_value() == "extra" and page.locator("#sort").input_value() == "New in decks" and ids() == before
    fits(page, "Extra Deck search")
    section.select_option("side")
    # Other filters and sorts keep to the section, and Back restores it.
    page.locator('[data-fmt="TCG"]').click()
    _, seen, _ = expected("TCG", "side")
    page.locator("#kind").select_option("Traps")
    page.locator("#sort").select_option("Name A–Z")
    assert ids() and all(i in seen and "Trap" in CARD_BY_ID[i][2] for i in ids())
    page.locator("#sort").select_option("Rising")
    assert "Share of recorded decks · Side Deck" in page.locator("#out .caption").first.inner_text()
    page.locator("#sort").select_option("Most played")
    page.locator("#kind").select_option("All cards")
    before = ids()
    page.locator("#out .ygo-item").first.click()
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    page.wait_for_url("**#cards")
    section.wait_for()
    assert section.input_value() == "side" and ids() == before
    if mobile:
        boxes = [page.locator(s).bounding_box() for s in ("#kind", "#sort", "#section", "#card-limit")]
        assert boxes[0]["y"] == boxes[1]["y"] and boxes[2]["y"] == boxes[3]["y"], "two filters to a row"
        assert all(b["height"] >= 44 for b in boxes)
    fits(page, "played in")
    # Home starts a new search, not a continuation of the previous section.
    # Pick a recorded main-only TCG card, so the stale Side Deck filter
    # would otherwise hide the exact Home preview result.
    ranked, _, _ = expected("TCG", "main")
    cid = next(i for i in ranked if i not in seen and i in CARD_BY_ID
               and format_value("TCG", i, CARD_BY_ID[i][9]) is not None)
    page.locator("#q").fill(str(cid))
    assert not ids()
    page.goto(url + "#home")
    page.locator("#find").fill(str(cid))
    assert ids() == [cid]
    more = page.locator('#out a[data-find][href="#cards"]')
    if mobile:
        more.tap()
    else:
        more.focus()
        page.keyboard.press("Enter")
    page.wait_for_url("**#cards")
    assert section.input_value() == "all" and ids() == [cid]
    assert page.locator("#q").input_value() == str(cid)
    page.locator("#out .ygo-item").click()
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    page.wait_for_url("**#cards")
    assert section.input_value() == "all" and ids() == [cid]
    page.goto(url + "#home")
    page.locator("#find").fill("")
    page.goto(url + "#cards")
    page.locator("#q").fill("")
    assert page.locator("#out h2").inner_text() == "Most played · TCG"


def check_card_trend_ranges(page, url, mobile=False):
    """Match actual per-format date ranges and both 30-day denominators, including card sections."""
    open_screen(page, url, "#cards", "#sort")
    if page.locator("#card-clear").is_visible():
        page.locator("#card-clear").click()
    section, sort, search = page.locator("#section"), page.locator("#sort"), page.locator("#q")
    events, decks = DECK_DATA["events"], DECK_DATA["decks"]
    section_names = {"all": "", "main": "Main Deck", "extra": "Extra Deck", "side": "Side Deck"}
    aliases = CARD_DATA["aliases"]
    def range_text(a, b):
        day = lambda x: x.strftime("%b %d").replace(" 0", " ")
        return (day(a) if a.year == b.year else f"{day(a)}, {a.year}") + f"–{day(b)}, {b.year}"
    def eligible(i, fmt):
        if i not in CARD_BY_ID:
            return False
        return format_value(fmt, i, CARD_BY_ID[i][{"TCG": 9, "OCG": 10, "Genesys": 11}[fmt]]) is not None
    def expected(fmt, part):
        rows = [d for d in decks if events[d[1]][2] == fmt and events[d[1]][1]]
        end = max(datetime.fromisoformat(events[d[1]][1]) for d in rows)
        totals = [0, 0]
        seen = [Counter(), Counter()]
        for d in rows:
            age = (end - datetime.fromisoformat(events[d[1]][1])).days
            if not 0 <= age < 60:
                continue
            window = int(age < 30)
            totals[window] += 1
            cards = {aliases.get(str(code), code) for index in {"all": (8,9,10), "main": (8,), "extra": (9,), "side": (10,)}[part]
                     for code in d[index][::2]}
            seen[window].update(cards)
        vals = {i: (seen[0][i] / totals[0], seen[1][i] / totals[1])
                for i in seen[0].keys() | seen[1].keys() if eligible(i, fmt) and seen[0][i] + seen[1][i] >= 3}
        vals = {i: v for i, v in vals.items() if abs(v[1] - v[0]) >= .01}
        prior, recent = range_text(end - timedelta(days=59), end - timedelta(days=30)), range_text(end - timedelta(days=29), end)
        label = lambda n: f"{n:,} deck{'s' if n != 1 else ''}"
        caption = "Share of recorded decks" + (f" · {section_names[part]}" if part != "all" else "") + f" · {prior} ({label(totals[0])}) → {recent} ({label(totals[1])})"
        return vals, caption
    def shown():
        return page.locator("#out .ygo-item").evaluate_all("els => els.map(e => [Number(e.dataset.card), e.querySelector('.usage-label').textContent])")
    for fmt in ("OCG", "TCG", "Genesys"):
        page.locator(f'[data-fmt="{fmt}"]').click()
        for part in ("all", "main", "extra", "side"):
            section.select_option(part)
            vals, caption = expected(fmt, part)
            for way, sign in (("Rising", 1), ("Falling", -1)):
                sort.select_option(way)
                assert caption in page.locator("#out .caption").inner_text(), (fmt, part, way)
                matches = {i: v for i, v in vals.items() if (v[1] - v[0]) * sign > 0}
                got = shown()
                assert len(got) == min(80, len(matches)), (fmt, part, way, len(got), len(matches))
                delta = lambda i: (matches[i][1] - matches[i][0]) * sign
                scores = []
                share = lambda v: str(max(1, int(v*100+.5))) if v else "0"
                for i, label in got:
                    before, after = matches[i]
                    assert label == f"{share(before)}% → {share(after)}%", (fmt, part, i, label)
                    scores.append(delta(i))
                assert all(a >= b - 1e-10 for a, b in zip(scores, scores[1:]))
                if scores:
                    cutoff = sorted((delta(i) for i in matches), reverse=True)[len(scores)-1]
                    assert scores[-1] >= cutoff - 1e-10
                fits(page, "card trend range")
    page.locator('[data-fmt="OCG"]').click()
    section.select_option("all")
    sort.select_option("Rising")
    vals, caption = expected("OCG", "all")
    i, label = shown()[0]
    search.fill(str(i))
    assert shown() == [[i, label]]
    assert caption in page.locator("#out .caption").inner_text()
    page.locator("#out .ygo-item").first.click()
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    page.wait_for_url("**#cards")
    page.locator("#sort").wait_for()
    assert sort.input_value() == "Rising" and search.input_value() == str(i)
    assert shown() == [[i, label]] and caption in page.locator("#out .caption").inner_text()
    search.fill("zz-no-such-card-zz")
    assert not shown() and caption in page.locator("#out .caption").inner_text()
    page.locator("#card-clear").click()
    page.locator('[data-fmt="TCG"]').click()
    print(f"Verified exact card trend windows, ranks, filters and Back ({'phone' if mobile else 'desktop'})")


def check_recent_card_popularity(page, url, mobile=False):
    """Independent exact recorded cohorts, all four sections, date boundary, ranking and filters."""
    page.goto(url + "#cards")
    page.locator("#sort").wait_for()
    if page.locator("#card-clear").is_visible():
        page.locator("#card-clear").click()
    sort = page.locator("#sort")
    section = page.locator("#section")
    sort.select_option("Most played · 30 days")
    def expected(fmt, part, kind=None, limit=None):
        ds = [d for d in DECK_DATA["decks"] if DECK_DATA["events"][d[1]][2] == fmt
              and DECK_DATA["events"][d[1]][1]]
        end = max(DECK_DATA["events"][d[1]][1] for d in ds)
        start = (datetime.fromisoformat(end) - timedelta(days=29)).date().isoformat()
        decks = [d for d in ds if start <= DECK_DATA["events"][d[1]][1] <= end]
        seen, copies = Counter(), Counter()
        for d in decks:
            pairs = Counter()
            for index in {"all": (8, 9, 10), "main": (8,), "extra": (9,), "side": (10,)}[part]:
                rows = d[index]
                for card, n in zip(rows[::2], rows[1::2]):
                    pairs[CARD_DATA["aliases"].get(str(card), card)] += n
            seen.update(pairs.keys()); copies.update(pairs)
        ranked = [i for i in seen if i in CARD_BY_ID and (
            kind is None or kind.lower() in CARD_BY_ID[i][2].lower()) and (
            limit is None or format_value(fmt, i, CARD_BY_ID[i][{"TCG":9,"OCG":10,"Genesys":11}[fmt]]) == limit)]
        ranked.sort(key=lambda i: (-seen[i], -copies[i], i))
        return ranked, seen, len(decks), start, end

    def ids():
        return page.locator("#out .ygo-item").evaluate_all("els => els.map(e => Number(e.dataset.card))")

    def check(fmt, part, kind=None, limit=None, shown=80):
        ranked, seen, total, start, end = expected(fmt, part, kind, limit)
        assert ids() == ranked[:shown], (fmt, part, kind, limit, ids()[:5], ranked[:5])
        def label(i):
            n = seen[i]
            share = "<1" if n / total < .01 else str(int(n / total * 100 + .5))
            return f"{n:,} deck{'s' if n != 1 else ''} · {share}%"
        assert page.locator("#out .usage-label").all_text_contents() == [label(i) for i in ranked[:shown]]
        a = datetime.fromisoformat(start); b = datetime.fromisoformat(end)
        start_label = f"{a.strftime('%b')} {a.day}" + (f", {a.year}" if a.year != b.year else "")
        end_label = f"{b.strftime('%b')} {b.day}, {b.year}"
        caption = page.locator("#out .caption").inner_text()
        assert f"{start_label}–{end_label} · {total:,} decks" in caption, caption
        fits(page, "recent card popularity")
        return ranked

    for fmt in ("TCG", "OCG", "Genesys"):
        page.locator(f'[data-fmt="{fmt}"]').click()
        for part in ("all", "main", "extra", "side"):
            section.select_option(part)
            check(fmt, part)
    # Real current OCG recorded use with missing catalog restriction field must not disappear.
    page.locator('[data-fmt="OCG"]').click()
    section.select_option("all")
    ranked, seen, _, _, _ = expected("OCG", "all")
    unknown = next(i for i in ranked if format_value("OCG", i, CARD_BY_ID[i][10]) is None)
    page.locator("#q").fill(str(unknown))
    assert ids() == [unknown] and seen[unknown] > 0
    page.locator("#card-limit").select_option("3")
    assert not ids(), "unknown format status must not imply unrestricted"
    page.locator("#card-limit").select_option("")
    unknown_id = next(i for i in seen if i not in CARD_BY_ID)
    page.locator("#q").fill(str(unknown_id))
    assert not ids(), "no catalog card or guessed metadata for an unrecognized recorded ID"
    page.locator("#q").fill("")
    # Subtype and explicit status filters, followed by Back and a copied search.
    page.locator('[data-fmt="TCG"]').click()
    ranked, seen, total, _, _ = expected("TCG", "all")
    rare = next(i for i in ranked if seen[i] == 1 and total > 100)
    page.locator("#q").fill(str(rare))
    assert ids() == [rare] and page.locator("#out .usage-label").inner_text() == "1 deck · <1%"
    page.locator("#q").fill("")
    page.locator("#more").click()
    check("TCG", "all", shown=160)
    section.select_option("extra")
    page.locator("#kind").select_option("Synchro")
    page.locator("#card-limit").select_option("3")
    check("TCG", "extra", "Synchro", 3)
    before = ids()
    assert before
    page.locator("#out .ygo-item").first.click()
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    page.wait_for_url("**#cards")
    sort.wait_for()
    assert sort.input_value() == "Most played · 30 days" and ids() == before
    page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {writeText: async text => { window.__recentCopied = text; }}})")
    page.locator("#card-link").click()
    page.locator("#card-link", has_text="Copied").wait_for()
    copied = page.evaluate("window.__recentCopied")
    page.locator("#card-clear").click()
    page.goto(url + "#home")
    page.goto(copied)
    sort.wait_for()
    assert sort.input_value() == "Most played · 30 days" and section.input_value() == "extra"
    assert page.locator("#kind").input_value() == "Synchro" and page.locator("#card-limit").input_value() == "3"
    assert ids() == before
    check("TCG", "extra", "Synchro", 3)
    page.locator("#card-clear").click()
    assert sort.input_value() == "Most played" and section.input_value() == "all"
    assert page.locator("#out h2").inner_text() == "Most played · TCG"
    print(f"Verified exact recent card ranking, date bounds, shares, sections and copied links ({'phone' if mobile else 'desktop'})")


def check_card_link(page, url, mobile=False):
    page.goto(url + "#cards")
    page.locator("#q").wait_for()
    page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {writeText: async text => { window.__copied = text; }}})")
    if page.locator("#card-clear").is_visible():
        page.locator("#card-clear").click()
    link = page.locator("#card-link")
    clear = page.locator("#card-clear")
    activate = lambda locator: locator.tap() if mobile else locator.press("Enter")
    activate(page.locator('[data-fmt="TCG"]'))
    assert link.is_hidden() and clear.is_hidden()
    # A format alone is meaningful research; copying it must not add a no-op
    # reset button or a hidden restriction from another format.
    for fmt in ("OCG", "Genesys"):
        activate(page.locator(f'[data-fmt="{fmt}"]'))
        assert link.is_visible() and clear.is_hidden()
        ranking = page.locator("#out").inner_text()
        activate(link)
        page.locator("#card-link", has_text="Copied").wait_for()
        copied_format = page.evaluate("window.__copied")
        assert copied_format.endswith("#cards/fmt=" + fmt), copied_format
        activate(page.locator('[data-fmt="TCG"]'))
        assert link.is_hidden() and clear.is_hidden()
        page.goto(url + "#home")
        page.goto(copied_format)
        page.locator("#q").wait_for()
        assert page.locator(f'[data-fmt="{fmt}"]').get_attribute("aria-pressed") == "true"
        assert page.locator("#out").inner_text() == ranking
        assert link.is_visible() and clear.is_hidden()
        fits(page, "format-only card link")
    page.locator("#genesys-points").select_option("10")
    activate(page.locator('[data-fmt="TCG"]'))
    assert link.is_hidden() and clear.is_visible()
    activate(clear)
    assert link.is_hidden() and clear.is_hidden()
    page.locator('[data-fmt="OCG"]').click()
    page.locator("#card-limit").select_option("ocg")
    page.locator("#sort").select_option("Name A–Z")
    page.locator(".monster-filters summary").click()
    page.locator("#monster-attribute").select_option("DARK")
    page.locator("#q").fill("dragon")
    shown = page.locator("#out").inner_text()
    assert link.is_visible() and link.bounding_box()["height"] >= 44
    fits(page, "copy a card search link")
    link.click()
    page.locator("#card-link", has_text="Copied").wait_for()
    copied = page.evaluate("window.__copied")
    assert copied.split("#")[0] == url.split("#")[0], copied
    page.locator("#card-clear").click()
    page.locator('[data-fmt="TCG"]').click()
    page.goto(url + "#home")
    page.goto(copied)
    page.locator("#q").wait_for()
    assert page.locator("#q").input_value() == "dragon" and page.locator("#out").inner_text() == shown
    assert page.locator('[data-fmt="OCG"]').get_attribute("aria-pressed") == "true"
    assert page.locator("#card-limit").input_value() == "ocg" and page.locator("#monster-attribute").input_value() == "DARK"
    assert page.url.endswith("#cards"), page.url
    page.goto(url + "#home")
    page.goto(url + "#cards/fmt=%3Cimg%3E&sort=nope&q=%E0%A4%A")
    page.locator("#q").wait_for()
    page.locator("#card-clear").click()
    page.locator('[data-fmt="TCG"]').click()
    # One kind of card, strongest first; spells have no ATK to sort by.
    page.locator("#kind").select_option("Xyz")
    page.locator("#sort").select_option("ATK: high to low")
    stats = [int(t[4:]) for t in page.locator("#out .usage-label").all_text_contents() if t != "ATK ?"]
    assert len(stats) > 50 and stats == sorted(stats, reverse=True), stats
    for stat in ("ATK", "DEF"):
        page.locator("#sort").select_option(f"{stat}: low to high")
        labels = page.locator("#out .usage-label").all_text_contents()
        values = [int(t[4:]) for t in labels if t != f"{stat} ?"]
        assert len(values) > 50 and values == sorted(values) and values[0] == 0, labels
        assert labels == [f"{stat} {v}" for v in values] + [f"{stat} ?"] * (len(labels) - len(values))
    page.locator("#out .ygo-item").first.click()
    page.locator(".card-page").wait_for()
    page.locator(".back").click()
    page.wait_for_url("**#cards")
    assert page.locator("#sort").input_value() == "DEF: low to high"
    assert page.locator("#out .usage-label").first.inner_text() == "DEF 0"
    page.locator("#card-link").click()
    copied_stats = page.evaluate("window.__copied")
    assert "DEF%3A+low+to+high" in copied_stats, copied_stats
    page.goto(url + "#home")
    page.goto(copied_stats)
    page.locator("#sort").wait_for()
    assert page.locator("#sort").input_value() == "DEF: low to high"
    assert page.locator("#out .usage-label").first.inner_text() == "DEF 0"
    page.locator("#kind").select_option("Link")
    page.get_by_text("No TCG matches.", exact=False).wait_for()
    page.locator("#sort").select_option("ATK: low to high")
    assert page.locator("#out .usage-label").first.inner_text().startswith("ATK ")
    page.locator("#kind").select_option("Quick-Play Spells")
    page.get_by_text("No TCG matches.", exact=False).wait_for()
    assert page.locator(".monster-filters").is_hidden()
    page.locator("#sort").select_option("Most played")
    assert page.locator("#out .ygo-item").count() == 80
    page.locator("#card-clear").click()
    print(f"Verified a card search link ({'phone' if mobile else 'desktop'})")


def check_research_list_visits(page, url, mobile=False):
    """Share list filters and paging without overwriting independent history."""
    activate = lambda locator: locator.tap() if mobile else locator.press("Enter")
    for route, period_id, selector_id, first_value, query, second_value in (
        ("events", "event-period", "event-kind", "regional", "YCS", "ycs"),
        ("types", "type-period", "sort", "wins", "dragon", "new"),
    ):
        other = page.context.new_page()
        other.add_init_script("Object.defineProperty(navigator, 'clipboard', {value:{writeText:async text => {window.__copied=text}}})")
        errors = []
        other.on("pageerror", lambda error: errors.append(str(error)))
        period = other.locator("#" + period_id)
        selector = other.locator("#" + selector_id)
        tiles = other.locator("#out a.tile")
        def ready():
            other.wait_for_url("**#" + route)
            period.wait_for()
        def snapshot():
            return (other.locator("#q").input_value(),
                    other.locator('[data-fmt][aria-pressed="true"]').inner_text(),
                    period.input_value(), selector.input_value(),
                    tiles.evaluate_all("els => els.map(a => a.getAttribute('href'))"))
        try:
            other.goto(url + "#" + route)
            ready()
            assert other.locator("#research-list-link").is_hidden()
            activate(other.locator('[data-fmt="TCG"]'))
            period.select_option("all")
            selector.select_option(first_value)
            activate(other.locator('#out [data-step="1"]'))
            first = snapshot()
            activate(other.locator("#research-list-link"))
            other.locator("#research-list-link", has_text="Copied").wait_for()
            copied = other.evaluate("window.__copied")
            assert copied.startswith(url + "#" + route + "/filters?") and "page=2" in copied, copied
            assert len(first[-1]) == 24, first
            href = first[-1][0]
            activate(tiles.first)
            other.wait_for_url("**" + href)
            activate(other.locator('nav a[href="#home"]'))
            other.locator("#find").fill(query)
            activate(other.locator(f'#out a[data-find][href="#{route}"]'))
            ready()
            assert other.locator("#q").input_value() == query
            assert period.input_value() == "all"
            assert other.locator('[data-fmt="All"]').get_attribute("aria-pressed") == "true"
            period.select_option("90")
            selector.select_option(second_value)
            second = snapshot()
            assert second != first
            fits(other, route + " new visit")
            other.go_back()
            other.locator("#find").wait_for()
            other.go_back()
            other.wait_for_url("**" + href)
            other.go_back()
            ready()
            assert snapshot() == first
            fits(other, route + " restored visit")
            other.go_forward()
            other.wait_for_url("**" + href)
            other.go_forward()
            other.locator("#find").wait_for()
            other.go_forward()
            ready()
            assert snapshot() == second
            other.goto(url + "#home")
            other.locator("#find").wait_for()
            other.goto(copied)
            ready()
            assert snapshot() == first, (route, snapshot(), first)
            fits(other, route + " shared page")
            other.goto(url + "#home")
            other.goto(url + "#" + route + "/filters?fmt=bad&period=bogus&kind=bad&sort=bad&q=%3Cimg%3E&page=10000")
            ready()
            assert other.locator("#q").input_value() == "<img>"
            assert other.locator('[data-fmt="TCG"]').get_attribute("aria-pressed") == "true"
            assert period.input_value() == ("all" if route == "events" else "30")
            assert selector.input_value() == ""
            assert tiles.count() == 0 and other.locator("#out img").count() == 0
            assert not errors, errors
        finally:
            other.close()
    print(f"Verified shareable Events and Decks lists and independent history ({'phone' if mobile else 'desktop'})")


def check_card_search_visits(page, url, mobile=False):
    """Each Cards history visit keeps its exact search, format and expanded results."""
    other = page.context.new_page()
    errors = []
    other.on("pageerror", lambda error: errors.append(str(error)))
    activate = lambda locator: locator.tap() if mobile else locator.press("Enter")

    def ready():
        other.wait_for_url("**#cards")
        other.locator("#q").wait_for()

    def results():
        return other.locator("#out .ygo-item").evaluate_all("rows => rows.map(row => +row.dataset.card)")

    def pick_card(index=0):
        activate(other.locator("#out .ygo-item").nth(index))
        other.locator(".card-page h1").wait_for()

    def card_page():
        other.locator(".card-page h1").wait_for()

    def first():
        ready()
        assert other.locator("#q").input_value() == "dragon"
        assert other.locator('[data-fmt="TCG"]').get_attribute("aria-pressed") == "true"
        assert other.locator("#search-in").input_value() == "Name"
        assert other.locator("#sort").input_value() == "Name A–Z"
        assert other.locator("#monster-attribute").input_value() == "DARK"
        assert other.locator(".monster-filters").get_attribute("open") is not None
        assert results() == first_results

    def second():
        ready()
        other.locator("#out .ygo-item").first.wait_for()
        assert other.locator("#q").input_value() == "draw 2 cards"
        assert other.locator('[data-fmt="OCG"]').get_attribute("aria-pressed") == "true"
        assert other.locator("#search-in").input_value() == "Card text"
        assert other.locator("#kind").input_value() == "Spells"
        assert results() == second_results

    try:
        other.goto(url + "#cards")
        ready()
        other.locator("#q").fill("dragon")
        other.locator("#sort").select_option("Name A–Z")
        activate(other.locator(".monster-filters summary"))
        other.locator("#monster-attribute").select_option("DARK")
        assert len(results()) == 80
        activate(other.locator("#more"))
        first_results = results()
        assert len(first_results) == 160
        pick_card(85)
        activate(other.locator('nav a[href="#cards"]'))
        ready()
        activate(other.locator("#card-clear"))
        activate(other.locator('[data-fmt="OCG"]'))
        other.locator("#search-in").select_option("Card text")
        other.locator("#kind").select_option("Spells")
        other.locator("#q").fill("draw 2 cards")
        other.locator("#out .ygo-item").first.wait_for()
        second_results = results()
        assert second_results and second_results != first_results
        pick_card()
        # Home's "See all" search starts a third visit; it must not mutate
        # the older Card text visit or its result ordering.
        activate(other.locator('nav a[href="#home"]'))
        other.locator("#find").fill("Ash Blossom")
        activate(other.locator('#out a[data-find][href="#cards"]'))
        ready()
        assert other.locator("#q").input_value() == "Ash Blossom"
        assert other.locator("#search-in").input_value() == "Name"
        assert other.locator("#monster-attribute").input_value() == ""
        third_results = results()
        assert third_results and third_results != second_results
        pick_card()
        activate(other.locator(".back"))
        ready()
        assert results() == third_results
        other.go_back()  # Home
        other.locator("#find").wait_for()
        other.go_back()  # Second card
        card_page()
        other.go_back()
        second()
        other.go_back()
        card_page()
        other.go_back()
        first()
        other.go_forward()
        card_page()
        other.go_forward()
        second()
        other.go_forward()
        card_page()
        other.go_forward()
        other.locator("#find").wait_for()
        other.go_forward()
        ready()
        assert other.locator("#q").input_value() == "Ash Blossom" and results() == third_results
        fits(other, "card search visits")
        assert not errors, errors
    finally:
        other.close()
    print(f"Verified separate Card Search visits and Home shortcut ({'phone' if mobile else 'desktop'})")


def check_card_clear(page, url, mobile=False):
    page.goto(url + "#cards")
    clear = page.locator("#card-clear")
    q = page.locator("#q")
    q.wait_for()
    if clear.is_visible():
        clear.click()
    assert clear.is_hidden()
    page.locator('[data-fmt="TCG"]').click()
    page.locator("#card-limit").select_option("1")
    page.locator('[data-fmt="Genesys"]').click()
    assert page.locator("#card-limit").is_hidden() and clear.is_visible()
    page.locator("#genesys-points").select_option("10")
    page.locator("#kind").select_option("Monsters")
    page.locator("#sort").select_option("Name A–Z")
    page.locator("#section").select_option("side")
    panel = page.locator(".monster-filters")
    panel.locator("summary").click()
    page.locator("#monster-attribute").select_option("DARK")
    page.locator("#monster-race").select_option("Dragon")
    page.locator("#monster-scale").select_option("Level 4")
    page.locator("#monster-atk").select_option("0")
    page.locator("#monster-def").select_option("2500")
    page.locator("#search-in").select_option("Card text")
    q.fill("missing phrase zzzzz")
    page.get_by_text("No Genesys matches.", exact=False).wait_for()
    assert clear.is_visible() and clear.bounding_box()["height"] >= 44
    fits(page, "stacked card filters")
    if mobile:
        clear.tap()
    else:
        clear.focus()
        page.keyboard.press("Enter")
    assert clear.is_hidden() and q.input_value() == ""
    assert page.evaluate("document.activeElement.id") == "q"
    assert q.get_attribute("placeholder") == "Card name or ID"
    assert page.locator('[data-fmt="Genesys"]').get_attribute("aria-pressed") == "true"
    assert page.locator("#search-in").input_value() == "Name"
    assert page.locator("#kind").input_value() == "All cards"
    assert page.locator("#sort").input_value() == "Most played"
    assert page.locator("#section").input_value() == "all"
    assert page.locator("#genesys-points").input_value() == ""
    assert panel.get_attribute("open") is None
    for key in ("attribute", "race", "scale", "atk", "def"):
        assert page.locator("#monster-" + key).input_value() == ""
    assert page.locator("#out h2").inner_text() == "Most played · Genesys"
    assert page.locator(".ygo-rank").count() == 32
    page.locator('[data-fmt="TCG"]').click()
    assert page.locator("#card-limit").input_value() == "" and clear.is_hidden()
    assert page.locator("#out h2").inner_text() == "Most played · TCG"
    # Reset is available even if only the text-search mode changed.
    page.locator("#search-in").select_option("Card text")
    assert clear.is_visible()
    clear.click()
    assert clear.is_hidden() and q.get_attribute("placeholder") == "Card name or ID"
    fits(page, "clear card filters")
    print(f"Verified clear filters across both formats, stacked filters and focus ({'phone' if mobile else 'desktop'})")


def check_deck_section_jumps(page, url, mobile=False):
    """Read-only shortcuts expose exact section counts without a new history entry."""
    # Use a known recorded list with all three sections and a list with one.
    full = next(d for d in DECK_DATA["decks"] if d[0] == 2254)
    single = next(d for d in DECK_DATA["decks"] if sum(bool(d[i]) for i in (8, 9, 10)) == 1)
    page.goto(url + "#event/" + str(full[1]))
    link = page.locator(f'#event-results [href="#deck/{full[0]}"]')
    link.wait_for()
    link.click()
    group = page.get_by_role("group", name="Jump to deck section")
    group.wait_for()
    before = page.evaluate("({hash:location.hash, length:history.length, state:JSON.stringify(history.state)})")
    for section, index in (("main", 8), ("extra", 9), ("side", 10)):
        n = sum(full[index][1::2])
        label = section.capitalize()
        jump = group.get_by_role("button", name=f"Jump to {label} Deck, {n} cards")
        assert jump.bounding_box()["height"] >= 44
        if mobile:
            jump.tap()
        else:
            jump.focus()
            page.keyboard.press("Enter")
        target = page.locator(f"#deck-section-{section}")
        assert target.inner_text() == f"{label} Deck · {n} cards"
        assert page.evaluate("document.activeElement.id") == f"deck-section-{section}"
        page.wait_for_function("""key => {
            const heading = document.getElementById('deck-section-' + key);
            const r = heading.getBoundingClientRect();
            const sticky = document.querySelector('.topbar').getBoundingClientRect();
            return r.top >= sticky.bottom - 2 && r.bottom <= innerHeight;
        }""", arg=section)
        assert page.evaluate("({hash:location.hash, length:history.length, state:JSON.stringify(history.state)})") == before
        fits(page, "section jump")
    # Jumping cannot add a route/history entry; the original event is one Back away.
    page.locator(".back").click()
    page.wait_for_function("h => location.hash === h", arg=f"#event/{full[1]}")
    page.locator("#event-results").wait_for()
    page.go_forward()
    group.wait_for()
    # A one-section list needs no duplicate navigation.
    page.goto(url + "#deck/" + str(single[0]))
    page.locator(".deck-header").wait_for()
    assert group.count() == 0
    fits(page, "one-section deck")
    print(f"Verified exact section jumps and original return route ({'phone' if mobile else 'desktop'})")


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
                check_market_navigation_error(page, url, mobile)
                check_market_price_recovery(page, url, mobile)
                check_market(page, url, mobile)
                check_market_search(page, url, mobile)
                check_market_printing_context(page, url, mobile)
                check_market_scroll_visits(page, url, mobile)
                check_market_filter_visits(page, url, mobile)
                check_market_research_link(page, url, mobile)
                check_market_printing_fixtures(browser, url, mobile)
                check_catalog_overlay(page, url)
                check_card_badges(page, url)
                check_banlists(page, url, mobile)
                # The release test makes independent Card Search visits. Keep
                # the rest of the navigation suite's established state intact.
                release_page = context.new_page()
                release_page.on("pageerror", lambda e: errors.append(str(e)))
                release_page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                try:
                    check_verified_releases(release_page, url, mobile)
                finally:
                    release_page.close()
                check_restriction_differences(page, url, mobile)
                check_banlist_research_link(page, url, mobile)
                check_monster_filters(page, url, mobile)
                check_card_section(page, url, mobile)
                check_recent_card_popularity(page, url, mobile)
                check_card_trend_ranges(page, url, mobile)
                check_genesys_points(page, url, mobile)
                check_card_limit(page, url, mobile)
                check_card_clear(page, url, mobile)
                check_card_link(page, url, mobile)
                check_card_search_visits(page, url, mobile)
                smoke_screens(page, url, mobile)
                check_event_result_search(page, url, mobile)
                check_event_result_link(page, url, mobile)
                check_event_visit_history(page, url, mobile)
                check_event_scroll_visits(page, url, mobile)
                check_card_scroll_visits(page, url, mobile)
                check_deck_step_scroll_visits(page, url, mobile)
                check_event_card_search(page, url, mobile)
                check_multi_term_deck_search(page, url, mobile)
                check_event_types(page, url, mobile)
                check_event_cards(page, url, mobile)
                check_deck_trends(page, url, mobile)
                check_type_return(page, url, mobile)
                check_type_result_search(page, url, mobile)
                check_type_result_period(page, url, mobile)
                check_copy_split(page, url, mobile)
                check_deck_searches(page, url, mobile)
                check_rapid_type_return(page, url, mobile)
                check_type_visit_history(page, url, mobile)
                check_type_research_link(page, url, mobile)
                check_finishes(page, url, mobile)
                check_legal_today(page, url, mobile)
                check_saved_legality_date(page, url, mobile)
                check_closest_legal(page, url, mobile)
                check_peer_compare(page, url, mobile)
                check_ydk(page, url, mobile)
                check_paper_list(page, url, mobile)
                check_follow(page, url, mobile)
                check_card_usage_format(page, url, mobile)
                check_card_tournament_lists(page, url, mobile)
                check_card_tournament_search(page, url, mobile)
                check_card_usage_link(page, url, mobile)
                check_card_finds(page, url, mobile)
                check_card_finder_navigation_race(page, url, mobile)
                check_card_format_context(page, url, mobile)
                check_card_chain_back(page, url, mobile)
                context.close()
                # Exercise the period selector in a separate clean context, then seed retired storage.
                research_context = browser.new_context(
                    viewport={"width": 390 if mobile else 1440, "height": 844 if mobile else 900},
                    is_mobile=mobile, has_touch=mobile,
                    reduced_motion="reduce" if mobile else "no-preference",
                    color_scheme="light" if mobile else "dark",
                )
                research_context.route("**/*", offline_assets)
                research_page = research_context.new_page()
                research_page.clock.set_fixed_time(datetime.fromisoformat(SNAPSHOT["updated_at"]) + timedelta(hours=6))
                research_page.on("pageerror", lambda e: errors.append(str(e)))
                research_page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                check_event_period(research_page, url, mobile)
                check_research_list_visits(research_page, url, mobile)
                check_deck_type_period(research_page, url, mobile)
                check_compare_types(research_page, url, mobile)
                check_compare_periods(research_page, url, mobile)
                check_home_deck_type_search(research_page, url, mobile)
                check_home_overview(research_page, url, mobile)
                check_home_cards(research_page, url, mobile)
                check_new_windows(research_page, url, mobile)
                check_quick_search(research_page, url, mobile)
                check_home_card_search_format(research_page, url, mobile)
                check_did_you_mean(research_page, url, mobile)
                check_card_sets(research_page, url, mobile)
                check_deck_costs(research_page, url, mobile)
                check_type_price(research_page, url, mobile)
                check_deck_steps(research_page, url, mobile)
                check_deck_section_jumps(research_page, url, mobile)
                check_closest_lists(research_page, url, mobile)
                check_compare_event_result(research_page, url, mobile)
                check_removed_builder(research_page, url, mobile)
                research_context.close()
            stale = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
            stale.route("**/*", offline_assets)
            page = stale.new_page()
            page.clock.set_fixed_time(datetime.fromisoformat(SNAPSHOT["updated_at"]) + timedelta(hours=72))
            page.goto(url + "#market")
            page.locator(".sales .sale").first.wait_for()
            assert "Stale snapshot" in page.locator(".market-snapshot").inner_text()
            assert "Cached price (stale)" in page.locator(".sale-price").first.inner_text()
            assert "Report avg." in page.locator(".historical-price").first.inner_text()
            quoted = page.locator("a.sale").filter(has=page.locator(".market-value")).first
            quoted.click()
            page.locator(".selected-printings").wait_for(state="visible")
            assert "Cached price (stale)" in page.locator(".selected-printings strong").first.get_attribute("aria-label")
            stale.close()
            browser.close()
        assert not errors, errors
        print("All route, market, mobile and keyboard checks passed; no console errors.")
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
