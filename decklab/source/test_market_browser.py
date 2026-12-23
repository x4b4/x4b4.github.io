"""Offline Deck Lab browser price regression.
Run with Python Playwright and Chromium; DECKLAB_CHROMIUM optionally selects executable.
Real local JSON is used; external artwork and fonts are stubbed.
"""
import functools
import json
import os
from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
CATALOG = json.loads((ROOT / "decklab/data/cards.json").read_text())["cards"]
REPORT = json.loads((ROOT / "decklab/data/home.json").read_text())["market"]
CARD_BY_ID = {row[0]: row for row in CATALOG}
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


def read_price(locator):
    return locator.inner_text().strip().splitlines()[-1]


def fits(page, route):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), route


def check_market(page, url, mobile=False):
    page.goto(url + "#market")
    page.locator(".sales .sale").first.wait_for()
    assert REPORT["period"] in page.locator("#view").inner_text()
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
            assert "Avg. sale" in row.locator(".sale-price").inner_text()
            assert read_price(row.locator(".sale-price")) == usd(amount)
            cid = row.get_attribute("data-card")
            if cid and CARD_BY_ID[int(cid)][8] and CARD_BY_ID[int(cid)][8] != amount:
                candidates.append((i, j, int(cid), amount, set_name))
        fits(page, "Market")
    assert candidates, "A different report versus catalog price is needed"
    first = next((r for r in candidates if sum(x[2] == r[2] for x in candidates) > 1), candidates[0])
    same_card = [r for r in candidates if r[2] == first[2]]
    for i, j, cid, price, set_name in same_card:
        bands.nth(i).click()
        row = page.locator(".sale").nth(j)
        if not mobile:
            row.hover()
            page.locator("#peek.on").wait_for()
            assert read_price(page.locator("#peek .card-price")) == usd(price)
            info = page.locator("#peek .peek-sale-context").inner_text()
            assert set_name in info and REPORT["period"] in info
            assert "Average sale (USD)" in page.locator("#peek").inner_text()
        else:
            assert page.locator("#peek").is_hidden()
    i, j, cid, price, set_name = first
    bands.nth(i).click()
    page.locator(".sale").nth(j).click()
    page.locator(".card-page").wait_for()
    page.locator("#market-card-sales").wait_for(state="visible")
    generic = CARD_BY_ID[cid][8]
    detail = page.locator(".detail-price").inner_text()
    assert "Catalog estimate (USD)" in detail and usd(generic) in detail
    assert REPORT["period"] in page.locator("#market-card-sales").inner_text()
    for _, _, _, amount, set_name in same_card:
        assert page.locator("#market-card-sales li").filter(has_text=set_name).filter(has_text=usd(amount)).count() > 0
    print(f"Verified {len(same_card)} separate market values versus catalog for card {cid} ({'phone' if mobile else 'desktop'})")


def open_screen(page, url, hash_, ready):
    page.goto(url + hash_)
    page.locator(ready).first.wait_for()
    fits(page, hash_)


def smoke_screens(page, url):
    for route, ready in (("#home", "#find"), ("#cards", ".ygo-item"), ("#types", ".tile.type"),
                         ("#events", ".tile"), ("#market", ".sales .sale")):
        open_screen(page, url, route, ready)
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


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(ROOT)))
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/decklab/"
    errors = []
    try:
        with sync_playwright() as p:
            launch = {"headless": True}
            if os.environ.get("DECKLAB_CHROMIUM"):
                launch["executable_path"] = os.environ["DECKLAB_CHROMIUM"]
            browser = p.chromium.launch(**launch)
            for mobile in (False, True):
                context = browser.new_context(
                    viewport={"width": 390 if mobile else 1440, "height": 844 if mobile else 900},
                    is_mobile=mobile, has_touch=mobile,
                    reduced_motion="reduce" if mobile else "no-preference",
                    color_scheme="light" if mobile else "dark",
                )
                context.route("**/*", offline_assets)
                page = context.new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                check_market(page, url, mobile)
                smoke_screens(page, url)
                context.close()
            browser.close()
        assert not errors, errors
        print("All route, market, mobile and keyboard checks passed; no console errors.")
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
