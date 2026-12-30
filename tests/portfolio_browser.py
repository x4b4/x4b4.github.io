"""Browser regressions for the public portfolio's interactive hero.

Run from the repository root after installing Playwright browsers:
    python tests/portfolio_browser.py chromium
    python tests/portfolio_browser.py webkit
"""
import functools
import http.server
import pathlib
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


BORDER_HITS = """() => {
  // One bubble at a time, thrown at each border. No frame runs in between.
  const { B, step } = window.__bubbles, play = document.getElementById('top'), W = play.clientWidth, H = play.clientHeight;
  const p = play.getBoundingClientRect(), h = document.getElementById('hero').getBoundingClientRect();
  const keep = B.map(b => ({ ...b })), b = B[B.length - 1], r = b.r, out = {};
  B.forEach(o => { o.gone = o !== b; });
  const hit = (name, x, y, vx, vy) => { Object.assign(b, { x, y, vx, vy, sq: 0, st: 9, hov: false }); step(1 / 120, 0); out[name] = { squish: b.sq > 0, turned: vx ? b.vx * vx < 0 : b.vy * vy < 0 }; };
  hit('left', r + 1, H - r - 5, -300, 0); hit('right', W - r - 1, H - r - 5, 300, 0);
  const top = Math.max(66, document.querySelector('nav').getBoundingClientRect().bottom + 6);
  hit('menu', r + 5, top + r + 1, 0, -300); hit('bottom', r + 5, H - r - 1, 0, 300);
  hit('intro', h.left - p.left + h.width / 2, h.bottom - p.top + r + 1, 0, -300);
  B.forEach((o, i) => Object.assign(o, keep[i]));
  out.bottomIsEdge = Math.abs(H - scrollY - innerHeight) <= 2;
  return out;
}"""


def positions(page):
    return page.evaluate("window.__bubbles.B.map(b => [b.x, b.y])")


def moving(page):
    initial = positions(page)
    page.wait_for_function(
        """initial => window.__bubbles.B.some((b, i) =>
           Math.hypot(b.x - initial[i][0], b.y - initial[i][1]) > 2)""",
        arg=initial,
        timeout=10000,  # a busy runner can take a few seconds after decoding every picture
    )


def backdrop(page):
    return page.evaluate("""() => {
      const bg = document.querySelector('.bg'), halves = [...document.querySelectorAll('.bg-half')];
      const mobile = getComputedStyle(bg).display === 'none';
      const layers = mobile ? halves : [bg];
      const boxes = layers.map(el => {
        const r = el.getBoundingClientRect(), s = getComputedStyle(el);
        const paint = mobile ? getComputedStyle(el, '::before') : s;
        const blend = getComputedStyle(el, '::after');
        return {left:r.left, top:r.top, right:r.right, width:r.width, height:r.height,
                position:s.position, image:paint.backgroundImage, paintWidth:parseFloat(paint.width),
                blend:{image:blend.backgroundImage, position:blend.position, top:blend.top,
                       width:parseFloat(blend.width), height:parseFloat(blend.height),
                       pointerEvents:blend.pointerEvents, content:blend.content}};
      });
      return {left:boxes[0].left, top:boxes[0].top, width:boxes.reduce((n,b)=>n+b.width,0),
              height:Math.min(...boxes.map(b=>b.height)), viewportWidth:innerWidth,
              viewportHeight:innerHeight, scrollWidth:document.documentElement.scrollWidth,
              layers:boxes, mobile};
    }""")


def verify_backdrop(info):
    assert abs(info["left"]) <= 1 and abs(info["top"]) <= 1, info
    assert info["width"] >= info["viewportWidth"] - 1, info
    assert info["height"] >= info["viewportHeight"] - 1, info
    assert info["scrollWidth"] <= info["viewportWidth"] + 1, info
    for box in info["layers"]:
        assert box["position"] == "fixed" and abs(box["top"]) <= 1, info
        assert "liquid.jpg" in box["image"], info
    if info["mobile"]:
        left, right = info["layers"]
        assert abs(left["right"] - right["left"]) <= 1, info
        assert all(b["width"] < info["viewportWidth"] * .6 for b in (left, right)), info
        assert all(abs(b["paintWidth"] - info["viewportWidth"]) <= 2 for b in (left, right)), info
        for box in (left, right):
            blend = box["blend"]
            assert blend["position"] == "absolute", info
            assert blend["top"] == "0px" and blend["pointerEvents"] == "none", info
            assert abs(blend["width"] - box["width"]) <= 1, info
            assert abs(blend["height"] - info["viewportHeight"]) <= 2, info
            assert "rgb(16, 27, 60)" in blend["image"] and "rgb(13, 11, 42)" in blend["image"], info
    else:
        assert info["layers"][0]["blend"]["image"] == "none", info


def closed_overlays(page):
    # A closed fixed overlay must have no renderer, not merely zero opacity
    # or hidden visibility: Safari's native edge tint can otherwise persist.
    assert page.evaluate("""() => ['#sheet', '#lb'].every(sel => {
      const el = document.querySelector(sel);
      return getComputedStyle(el).display === 'none' && el.getClientRects().length === 0;
    })""")


def project_collision_at_walls(browser, base):
    """A neighboring project cannot push a circle through a wall."""
    for width, height in ((820, 1180), (390, 844), (1440, 900)):
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto(base + "/?debug", wait_until="domcontentloaded")
        page.wait_for_function("window.__bubbles")
        bounds = page.evaluate("""() => {
          const {B, step} = window.__bubbles, play = document.getElementById('top');
          const W = play.clientWidth, H = play.clientHeight;
          const [a, c] = B.filter(b => b.el.dataset.open && b.labelSpace);
          const saved = B.map(b => ({...b})), result = {};
          B.forEach(b => b.gone = b !== a && b !== c);
          for (const dir of ['left', 'right', 'bottom']) {
            const x = dir === 'left' ? a.r : dir === 'right' ? W - a.r : W / 2;
            const y = H - a.r - a.labelSpace;
            Object.assign(a, {x, y, vx: 0, vy: 0, st: 9, hov: false, drag: null});
            Object.assign(c, {x: dir === 'left' ? x + a.r + c.r - 24 :
              dir === 'right' ? x - a.r - c.r + 24 : x,
              y: dir === 'bottom' ? y - a.r - c.r + 24 : y,
              vx: 0, vy: 0, st: 9, hov: false, drag: null});
            step(1 / 120, 0);
            result[dir] = Math.min(a.x - a.r, W - a.x - a.r, H - a.y - a.r - a.labelSpace);
          }
          B.forEach((b, i) => Object.assign(b, saved[i]));
          return result;
        }""")
        assert min(bounds.values()) >= -0.1, (width, height, bounds)
        page.close()


def clear_introduction(browser, base):
    """Project bubbles never settle over the name or its buttons, or leave the screen."""
    for width, height in ((1440, 900), (1366, 768), (1280, 720), (1024, 768), (900, 700), (820, 1180), (390, 844)):
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto(base + "/?debug", wait_until="domcontentloaded")
        page.wait_for_function("window.__bubbles")
        worst = page.evaluate("""() => {
          const { B, step } = window.__bubbles, W = document.getElementById('top').clientWidth;
          const p = document.getElementById('top').getBoundingClientRect(), h = document.getElementById('hero').getBoundingClientRect();
          const out = { intro: 0, edge: 0, pair: 0 }, main = B.filter(b => b.el.dataset.open);
          const check = () => main.forEach((b, i) => {
            const x = b.x + p.left, y = b.y + p.top;
            out.intro = Math.max(out.intro, b.r - Math.hypot(x - Math.max(h.left, Math.min(x, h.right)), y - Math.max(h.top, Math.min(y, h.bottom))));
            out.edge = Math.max(out.edge, b.r - b.x, b.x + b.r - W);
          });
          // The first frame, half a minute of drifting, then one dropped in the middle.
          check();
          for (let i = 0; i < 3600; i++) { step(1 / 120, i / 120); check(); }
          main.forEach((b, i) => main.slice(i + 1).forEach(o => { out.pair = Math.max(out.pair, b.r + o.r - Math.hypot(b.x - o.x, b.y - o.y)); }));
          Object.assign(main[0], { x: h.left - p.left + h.width / 2, y: h.bottom - p.top - 20, vx: 0, vy: 0 });
          for (let i = 0; i < 240; i++) step(1 / 120, i / 120);
          check();
          return out;
        }""")
        assert worst["intro"] <= 1 and worst["edge"] <= 8 and worst["pair"] <= 8, (width, height, worst)
        page.close()


def exercise(browser, options, base):
    ctx = browser.new_context(**options)
    # Old visitors who hit Pause must animate again after this release.
    ctx.add_init_script("localStorage.setItem('portfolio-bubble-motion', 'off')")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(base + "/?debug", wait_until="domcontentloaded")
    page.wait_for_function("window.__bubbles && window.__bubbles.B.length >= 8")
    page.wait_for_timeout(500)
    assert page.locator("#motion-toggle").count() == 0
    assert page.get_by_role("button", name="Animate bubbles").count() == 0
    assert page.get_by_role("button", name="Pause bubbles").count() == 0
    assert page.locator("[data-open='card-relay']").count() == 1
    assert page.locator(".bubble[data-open]").count() == 9
    assert page.locator("[data-open='card-mirage']").count() == 1
    geometry = page.evaluate("""() => ({
      width: innerWidth, height: innerHeight,
      playHeight: document.querySelector('.play').clientHeight,
      hero: document.querySelector('.hero').getBoundingClientRect().toJSON(),
      decorations: document.querySelectorAll('.bubble.deco').length,
      projectWidths: [...new Set([...document.querySelectorAll('.bubble[data-open]:not([data-open="card-about"]):not([data-open="card-contact"])')].map(e => e.offsetWidth))],
      largeWidth: document.querySelector('.bubble[data-size="lg"]').offsetWidth
    })""")
    assert len(geometry["projectWidths"]) == 1, geometry
    if geometry["width"] <= 560:
        assert geometry["playHeight"] >= max(1000, geometry["height"] * 1.2), geometry
        assert geometry["decorations"] == 10, geometry
        assert geometry["largeWidth"] >= 108, geometry
        assert geometry["hero"]["bottom"] <= geometry["height"], geometry
        nav = page.locator("nav").bounding_box()
        assert geometry["hero"]["top"] >= nav["y"] + nav["height"] + 8, (nav, geometry)
        assert page.locator(".hint").is_hidden()
        assert page.locator("#hero .mobile-hint").is_visible()
        hint = page.locator(".mobile-hint").bounding_box()
        actions = page.locator(".hero-actions").bounding_box()
        assert hint["y"] >= actions["y"] + actions["height"], (hint, actions)
        assert hint["y"] + hint["height"] <= geometry["hero"]["bottom"] + 1, (hint, geometry)
    elif geometry["width"] > 820:
        assert geometry["decorations"] == 22, geometry
        assert page.locator(".hint").is_visible()
        assert page.locator(".mobile-hint").is_hidden()
        assert abs(geometry["playHeight"] - geometry["height"]) <= 1, geometry
    # Phones show one detail per project until More is tapped; wide screens show all.
    more = page.locator(".projects .proof-more")
    assert more.count() == 6
    phone = options["viewport"]["width"] <= 560
    for i in range(more.count()):
        details = page.locator(".projects .proof:has(+ .proof-more)").nth(i).locator("li")
        assert more.nth(i).is_visible() == phone
        assert details.last.is_visible() != phone
        if phone:
            assert more.nth(i).get_attribute("aria-expanded") == "false"
            more.nth(i).evaluate("el => el.click()")
            assert more.nth(i).get_attribute("aria-expanded") == "true"
            assert details.last.is_visible()
    assert page.locator("#card-relay a[href*='/relay/']").count() >= 1
    assert page.locator("#card-decklab a[href='/decklab/']").count() == 1
    decklab = page.locator("#card-decklab")
    proof = decklab.locator(".proof").inner_text()
    assert "opening-hand odds" in proof and "Recorded lists" in proof and "legal today" in proof and "what a deck costs" in proof
    assert "Main, Extra or Side Deck" in proof
    assert all(term not in decklab.inner_text().lower() for term in
               ("your deck:", "build, fix", "cards can build", "deck checker", "deck checks"))
    assert decklab.locator('img[src="assets/decklab/fix.jpg"]').count() == 0
    assert decklab.locator('img[src="assets/decklab/research.jpg"]').count() == 1
    assert decklab.locator('.peeks figcaption').first.inner_text() == "Compare a list with similar tournament decks."
    assert page.locator("#card-mirage .project-links a").count() == 1
    assert "v2.1" in page.locator("#card-mirage h3").inner_text()
    mirage = page.evaluate("""async () => Promise.all([...document.querySelectorAll('#card-mirage .zoom img')].map(async i => {
      const probe = new Image(); probe.src = i.src; return probe.decode().then(() => true, () => false); }))""")
    assert mirage == [True] * 3, mirage
    assert page.locator("[data-open='card-stride']").count() == 1
    assert page.locator("#card-stride a[href='/stride/']").count() == 1
    stride_proof = page.locator("#card-stride .proof").inner_text().lower()
    assert all(feature in stride_proof for feature in ("calendar", "drag tasks on the board, list", "paste a list", "trello", "one line", "several tasks", "one undo", "every friday", "how long tasks take", "who has the most to do", "timer on top", "stand-up", "save filters", "print your tasks", "as a link", "spreadsheet")), stride_proof
    assert page.locator("#card-stride .nums b").first.inner_text() == "700+"
    assert "Say how much time you have" in page.locator("#card-stride figcaption").nth(1).inner_text()
    assert "which tasks wait on which" in page.locator("#card-stride figcaption").nth(2).inner_text()
    # Each case link must name a different Signal example, on the card and in its pop-up copy.
    cases = page.locator("#card-signal .cases a").evaluate_all("links => links.map(a => a.href)")
    assert len(cases) == len(set(cases)) == 8, cases
    assert any(c.endswith("#example=mailbox") for c in cases), cases
    assert any(c.endswith("#example=github") for c in cases), cases
    assert any(c.endswith("#example=router") for c in cases), cases
    assert any(c.endswith("#example=homeserver") for c in cases), cases
    assert any(c.endswith("#example=camera") for c in cases), cases
    assert any(c.endswith("#example=dns") for c in cases), cases
    assert all(c.startswith("https://x4b4.github.io/signal-log-investigator/#example=") for c in cases), cases
    assert cases[0].endswith("#example=ransomware"), cases
    # The card explains Signal's replay. Its picture is decoded with the other enlargeable ones below.
    replay = page.locator("#card-signal .peeks .wide")
    assert "replay it" in replay.inner_text().lower()
    assert all(name in page.locator("#card-signal .proof").inner_text().lower() for name in ("pfsense", "fortigate"))
    signal_proof = page.locator("#card-signal .proof").inner_text().lower()
    assert "names the files opened" in signal_proof and "lists who logged in" in signal_proof, signal_proof
    assert "explains the commands used" in signal_proof, signal_proof
    assert "att&ck navigator" in page.locator("#card-signal .proof").inner_text().lower()
    assert "select event details to find matches" in page.locator("#card-signal .proof").inner_text().lower()
    # Live tools show their numbers right after the introduction, like the featured cards.
    for card in ("relay", "stride", "signal"):
        assert page.locator(f"#card-{card} .project-lead + .nums").count() == 1, card
    # The three numbers on a card stay on one row, on phones too.
    # Neither column of cards may end far above the other on a wide screen.
    ends = page.locator(".stack").evaluate_all("els => els.map(e => e.lastElementChild.getBoundingClientRect().bottom)")
    assert len(ends) == 2 and (page.viewport_size["width"] <= 820 or abs(ends[0] - ends[1]) < 400), ends
    rows = page.locator(".card .nums").evaluate_all("els => els.map(e => new Set([...e.children].map(c => c.offsetTop)).size)")
    assert set(rows) == {1}, rows
    assert page.locator("#card-signal .project-links a[href='https://x4b4.github.io/signal-log-investigator/#example=breach&replay']").count() == 1
    assert page.locator("#card-signal .nums b").all_inner_texts() == ["75", "42", "450+"]
    formats = page.locator("#card-signal .technical").text_content()
    assert all(name in formats for name in ("Apache and Nginx error logs", "MikroTik")), formats
    # Live backdrop blur is what made scrolling slow; the frost is a pre-blurred image.
    assert page.evaluate("""() => [...document.querySelectorAll('.glass, .box')].every(el => {
      const s = getComputedStyle(el); return (s.backdropFilter || s.webkitBackdropFilter || 'none') === 'none'; })""")
    # Every ECHO.EXE picture and the Mirage logo must exist and decode.
    pictures = page.evaluate("""async () => Promise.all([...document.querySelectorAll('#card-gh .shots img, #card-gh .peeks img, .mirage-logo')].map(async i => {
      const probe = new Image(); probe.src = i.src;
      return [i.getAttribute('src'), await probe.decode().then(() => true, () => false)];
    }))""")
    assert len(pictures) == 7 and all(ok for _, ok in pictures), pictures
    assert page.locator("a[href*='x4b4/mirage']").count() == 0, "Mirage's repository is private"
    moving(page)
    before = backdrop(page)
    verify_backdrop(before)
    assert page.locator("#sheet").evaluate("el => getComputedStyle(el).visibility") == "hidden"
    closed_overlays(page)
    if page.evaluate("matchMedia('(pointer: coarse)').matches"):
        assert page.locator(".bg").is_hidden()
        assert page.locator(".bg-half").count() == 2
        assert page.evaluate("""() => [...document.querySelectorAll('meta[name="theme-color"]')].every(m => m.media && !matchMedia(m.media).matches)""")
    assert page.locator(".bubble.blur").first.evaluate(
        "el => { const s=getComputedStyle(el); return (s.backdropFilter || s.webkitBackdropFilter || 'none') === 'none'; }"
    )

    # Keep the same backdrop while scrolling, and skip offscreen physics.
    page.evaluate("window.scrollTo({top:document.querySelector('.play').offsetHeight + 200,behavior:'instant'})")
    page.wait_for_function("scrollY > document.querySelector('.play').offsetHeight")
    page.wait_for_timeout(350)
    after = backdrop(page)
    verify_backdrop(after)
    assert (before["width"], before["height"], before["top"]) == (after["width"], after["height"], after["top"]), (before, after)
    stationary = positions(page)
    page.wait_for_timeout(250)
    assert stationary == positions(page), "offscreen animation still running"
    page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
    page.wait_for_function("scrollY === 0")
    moving(page)

    # Bubbles squish on the edges of the screen, never on an invisible border.
    hits = page.evaluate(BORDER_HITS)
    for name, squish in {"left": True, "right": True, "menu": False, "intro": False, "bottom": hits["bottomIsEdge"]}.items():
        assert hits[name] == {"squish": squish, "turned": True}, (name, hits)

    # Named bubbles reserve space for the entire label when thrown downwards.
    label_hit = page.evaluate("""() => {
      const { B, step } = window.__bubbles, H = document.querySelector('.play').clientHeight;
      const b = B.find(b => b.el.dataset.open === 'card-stride'), keep = B.map(o => ({...o}));
      B.forEach(o => { o.gone = o !== b; });
      Object.assign(b, {x: b.r + 10, y: H - b.r - b.labelSpace + 1, vx: 0, vy: 300, sq: 0, st: 9, hov: false});
      step(1 / 120, 0);
      const out = {room: H - b.y - b.r, label: b.el.querySelector('.name').offsetHeight, bounced: b.vy < 0};
      B.forEach((o, i) => Object.assign(o, keep[i]));
      return out;
    }""")
    assert label_hit["room"] >= label_hit["label"] + 2 and label_hit["bounced"], label_hit
    assert page.locator(".stride-logo").evaluate("el => el.tagName.toLowerCase()") == "svg"
    assert page.locator(".stride-logo path").evaluate_all("paths => paths.map(p => p.getAttribute('stroke'))") == ["#f8fafc", "#0794f6"]
    stride_mark = page.locator(".stride-logo").evaluate("el => { const b = el.getBBox(); return [b.x,b.y,b.x+b.width,b.y+b.height]; }")
    assert min(stride_mark[:2]) >= 10 and max(stride_mark[2:]) <= 110, stride_mark
    assert page.locator(".relay-logo").count() == 1
    assert page.locator(".relay-logo path").evaluate_all("paths => paths.map(p => p.getAttribute('fill'))") == ["#f8fafc", "#39ecc3"]
    relay_mark = page.locator(".relay-logo").evaluate("el => { const b = el.getBBox(); return [b.x,b.y,b.x+b.width,b.y+b.height]; }")
    assert min(relay_mark[:2]) >= 10 and max(relay_mark[2:]) <= 110, relay_mark
    assert page.locator(".deck-logo").evaluate("el => getComputedStyle(el).objectFit") == "contain"

    # Keyboard access remains available for all the project bubbles.
    # These cards show real screenshots that load and can be enlarged.
    for card, shots in (("gh", 2), ("decklab", 2), ("relay", 3), ("signal", 4), ("stride", 4)):
        sizes = page.evaluate("""async sel => Promise.all([...document.querySelectorAll(sel)].map(async i => { i.loading = 'eager'; await i.decode(); return i.naturalWidth; }))""", f"#card-{card} .zoom img")
        assert len(sizes) == shots and min(sizes) >= 900, (card, sizes)
        page.locator(f"#card-{card} .zoom").first.click()
        assert page.locator("#lb").evaluate("d => d.open && d.querySelector('img').src.includes('/assets/')")
        page.keyboard.press("Escape")
        assert not page.locator("#lb").evaluate("d => d.open")
        closed_overlays(page)
    relay = page.get_by_role("button", name="Open Relay")
    relay.focus()
    # Focus scrolls there smoothly. Opening before it arrives leaves the bubbles off screen, where they rest.
    page.wait_for_function("scrollY < document.querySelector('.play').offsetHeight")
    relay.press("Enter")
    page.wait_for_selector(".sheet.open .inner .relay")
    assert page.locator("#sheet").evaluate("el => getComputedStyle(el).display") == "grid"
    page.wait_for_function("getComputedStyle(document.querySelector('.sheet .inner')).opacity === '1'")
    assert page.locator(".sheet .inner a[href*='/relay/']").count() >= 1
    assert page.locator("#sheet .box").get_attribute("aria-labelledby") == "sheet-title"
    assert "Relay" in page.locator("#sheet-title").inner_text()
    assert page.evaluate("['nav','header','main','footer'].every(s => document.querySelector(s).inert)")
    # Shift+Tab from Close wraps to the last visible control; Tab returns to Close.
    page.locator("#sheet .close").focus()
    page.keyboard.press("Shift+Tab")
    assert page.evaluate("document.querySelector('#sheet .box').contains(document.activeElement)")
    assert page.evaluate("document.activeElement !== document.querySelector('#sheet .close')")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement === document.querySelector('#sheet .close')")
    # Native lightbox keeps its own focus and Escape closes only that dialog.
    page.locator("#sheet .zoom").first.click()
    assert page.locator("#lb").evaluate("d => d.open")
    page.keyboard.press("Escape")
    assert not page.locator("#lb").evaluate("d => d.open")
    assert page.locator("#sheet").get_attribute("aria-hidden") == "false"
    page.keyboard.press("Escape")
    page.wait_for_function("document.querySelector('.sheet').getAttribute('aria-hidden') === 'true'")
    assert page.evaluate("['nav','header','main','footer'].every(s => !document.querySelector(s).inert)")
    assert relay.evaluate("el => document.activeElement === el")
    closed_overlays(page)
    moving(page)
    assert not errors, errors
    ctx.close()


def exercise_gallery(browser, options, base):
    """The current game screenshot can be selected and enlarged using only the keyboard."""
    ctx = browser.new_context(**options)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(base + "/?debug", wait_until="domcontentloaded")
    gallery = page.locator("#card-gh [data-gallery]")
    control = gallery.locator(".shots")
    control.scroll_into_view_if_needed()
    # A native button has a keyboard action and announces the active image.
    assert control.evaluate("el => el.tagName === 'BUTTON' && el.tabIndex === 0")
    dots = gallery.locator(".dots button")
    targets = dots.evaluate_all("""els => els.map(el => {
      const r = el.getBoundingClientRect(); return {left:r.left, right:r.right, width:r.width, height:r.height};
    })""")
    assert len(targets) == 4 and all(t["width"] >= 44 and t["height"] >= 44 for t in targets), targets
    assert all(a["right"] <= b["left"] + .1 for a, b in zip(targets, targets[1:])), targets
    control.focus()
    before = control.get_attribute("aria-label")
    assert before.startswith("Enlarge ECHO.EXE: ")
    page.wait_for_timeout(4250)
    assert control.get_attribute("aria-label") == before, "gallery rotated while focused"
    marks = dots.evaluate_all("""els => els.map(el => {
      const style = getComputedStyle(el, '::before');
      return {width:parseFloat(style.width), height:parseFloat(style.height)};
    })""")
    assert all(m["width"] <= 20 and m["height"] == 7 for m in marks), marks
    # Arrow keys navigate from the image itself; the image remains focused.
    page.keyboard.press("Home")
    assert control.get_attribute("aria-label") == "Enlarge ECHO.EXE: Sentinel boss"
    page.keyboard.press("ArrowLeft")
    assert control.get_attribute("aria-label") == "Enlarge ECHO.EXE: TRACE DODGE breach"
    page.keyboard.press("ArrowRight")
    assert control.get_attribute("aria-label") == "Enlarge ECHO.EXE: Sentinel boss"
    page.keyboard.press("End")
    assert dots.last.get_attribute("aria-pressed") == "true"
    assert control.evaluate("el => el === document.activeElement")
    # From a focused indicator, arrows both select a screenshot and move focus.
    dots.nth(1).focus()
    page.keyboard.press("ArrowRight")
    assert dots.nth(2).evaluate("el => el === document.activeElement")
    assert control.get_attribute("aria-label") == "Enlarge ECHO.EXE: ROOT boss"
    page.keyboard.press("Home")
    assert dots.first.evaluate("el => el === document.activeElement")
    assert dots.first.get_attribute("aria-pressed") == "true"
    # The selected dot and image label remain synchronized.
    dot = dots.nth(2)
    dot.focus()
    page.keyboard.press("Enter")
    assert dot.get_attribute("aria-pressed") == "true"
    assert gallery.locator(".dots button[aria-pressed=true]").count() == 1
    assert control.get_attribute("aria-label") == "Enlarge ECHO.EXE: ROOT boss"
    if options.get("has_touch"):
        # Tap well outside the 7px visual dot but inside its generous target.
        dots.first.tap(position={"x": 3, "y": 3})
        assert control.get_attribute("aria-label") == "Enlarge ECHO.EXE: Sentinel boss"
        # The surrounding strip must not intercept taps meant to zoom the image.
        height = control.bounding_box()["height"]
        control.tap(position={"x": 10, "y": height - 14})
        assert page.locator("#lb").evaluate("d => d.open")
        page.keyboard.press("Escape")
        assert not page.locator("#lb").evaluate("d => d.open")
    control.focus()
    image = gallery.locator(".shots img.on").get_attribute("src")
    page.keyboard.press("Space")
    assert page.locator("#lb").evaluate("d => d.open")
    assert page.locator("#lb img").get_attribute("src").endswith(image)
    dialog = page.locator("#lb")
    nav = dialog.get_by_role("group", name="Screenshot navigation")
    prev = nav.get_by_role("button", name="Previous screenshot")
    nxt = nav.get_by_role("button", name="Next screenshot")
    close = dialog.get_by_role("button", name="Close screenshot")
    assert close.evaluate("el => el === document.activeElement")
    assert nav.is_visible()

    def selected(index, name, source=gallery):
        assert dialog.evaluate("el => el.open")
        assert dialog.get_attribute("aria-label") == f"Enlarged screenshot: ECHO.EXE: {name}"
        assert dialog.locator("img").get_attribute("alt") == f"ECHO.EXE: {name}"
        assert nav.locator(".lb-count").inner_text() == f"{index+1} / 4"
        assert nav.get_by_role("status").inner_text() == f"Screenshot {index+1} of 4: ECHO.EXE: {name}"
        assert source.locator(".dots button").nth(index).get_attribute("aria-pressed") == "true"
        assert source.locator(".dots button[aria-pressed=true]").count() == 1
        assert source.locator(".shots img.on").get_attribute("src") in dialog.locator("img").get_attribute("src")

    page.keyboard.press("Home")
    selected(0, "Sentinel boss")
    page.keyboard.press("ArrowLeft")
    selected(3, "TRACE DODGE breach")
    page.keyboard.press("ArrowRight")
    selected(0, "Sentinel boss")
    assert close.evaluate("el => el === document.activeElement")
    if options.get("has_touch"):
        nxt.tap(position={"x": 4, "y": 4})
        selected(1, "THE WORM boss")
        prev.tap(position={"x": 4, "y": 4})
        selected(0, "Sentinel boss")
    else:
        nxt.focus()
        page.keyboard.press("Enter")
        selected(1, "THE WORM boss")
        assert nxt.evaluate("el => el === document.activeElement")
        page.keyboard.press("ArrowRight")
        selected(2, "ROOT boss")
        assert nxt.evaluate("el => el === document.activeElement")
        prev.focus()
        page.keyboard.press("Space")
        selected(1, "THE WORM boss")
    # The toolbar stays above the picture, including short landscape and 320px.
    original = page.viewport_size
    for width, height in ((320, 568), (844, 390), (1440, 900)):
        page.set_viewport_size({"width": width, "height": height})
        page.add_style_tag(content=":root { --safe-top: 26px; --safe-bottom: 26px; }")
        page.wait_for_function("document.querySelector('#lb img').complete && document.querySelector('#lb img').naturalWidth > 0")
        geometry = dialog.evaluate("""d => {
          const img = d.querySelector('img').getBoundingClientRect();
          return {width:innerWidth,height:innerHeight,top:img.top,
            controls:[...d.querySelectorAll('button')].map(e=>{const r=e.getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,width:r.width,height:r.height}}),
            scroll:[d.scrollWidth-d.clientWidth,d.scrollHeight-d.clientHeight]};
        }""")
        for r in geometry["controls"]:
            assert r["width"] >= 44 and r["height"] >= 44, geometry
            assert r["left"] >= -1 and r["right"] <= geometry["width"] + 1, geometry
            assert r["top"] >= 0 and r["bottom"] <= geometry["top"] + 1, geometry
        assert all(a["right"] <= b["left"] + .1 for a, b in zip(geometry["controls"], geometry["controls"][1:])), geometry
        assert max(geometry["scroll"]) <= 1, geometry
    page.set_viewport_size(original)
    page.keyboard.press("End")
    selected(3, "TRACE DODGE breach")
    page.keyboard.press("Escape")
    assert not dialog.evaluate("d => d.open")
    assert control.evaluate("el => el === document.activeElement")
    assert control.get_attribute("aria-label") == "Enlarge ECHO.EXE: TRACE DODGE breach"
    # Reopening the gallery uses the last viewed image, and image-click closes.
    page.keyboard.press("Space")
    selected(3, "TRACE DODGE breach")
    dialog.evaluate("d => d.addEventListener('close', () => { window.__lbClosed = true; }, { once: true })")
    if options.get("has_touch"):
        dialog.locator("img").tap()
    else:
        dialog.locator("img").click()
    assert not dialog.evaluate("d => d.open")
    # The close event returns focus a moment later. Wait, or it takes focus from the next picture.
    page.wait_for_function("window.__lbClosed")
    closed_overlays(page)
    # A standalone screenshot opened after a gallery has no stale arrows.
    standalone = page.locator("#card-gh .peeks .zoom").first
    standalone.focus()
    page.keyboard.press("Enter")
    assert dialog.evaluate("d => d.open") and not nav.is_visible()
    old = dialog.locator("img").get_attribute("src")
    page.keyboard.press("ArrowRight")
    assert dialog.locator("img").get_attribute("src") == old
    page.keyboard.press("Escape")
    assert standalone.evaluate("el => el === document.activeElement")

    # A normal deep link remains intact before, during and after a sheet.
    page.goto(base + "/?debug#card-gh", wait_until="domcontentloaded")
    anchor_url = page.url
    anchored = page.get_by_role("button", name="Open Relay")
    anchored.focus()
    anchored.press("Enter")
    page.wait_for_selector(".sheet.open .inner .relay")
    assert page.url == anchor_url
    page.keyboard.press("Escape")
    page.wait_for_function("document.querySelector('#sheet').getAttribute('aria-hidden') === 'true' && !history.state?.portfolioSheet")
    assert page.url == anchor_url
    closed_overlays(page)

    # The same native control works inside the project details sheet, where
    # Tab and Escape are also handled by the enclosing project dialog.
    bubble = page.get_by_role("button", name="Open ECHO.EXE")
    bubble.focus()
    bubble.press("Enter")
    page.wait_for_selector(".sheet.open .inner [data-gallery]")
    page.wait_for_function("getComputedStyle(document.querySelector('.sheet .inner')).opacity === '1'")
    detail = page.locator("#sheet [data-gallery] .shots")
    page.locator("#sheet .close").focus()
    page.keyboard.press("Tab")
    assert detail.evaluate("el => el === document.activeElement")
    page.keyboard.press("End")
    assert detail.get_attribute("aria-label") == "Enlarge ECHO.EXE: TRACE DODGE breach"
    assert page.locator("#sheet .dots button[aria-pressed=true]").count() == 1
    page.keyboard.press("Enter")
    assert page.locator("#lb").evaluate("d => d.open")
    selected(3, "TRACE DODGE breach", page.locator("#sheet [data-gallery]"))
    page.keyboard.press("ArrowRight")
    selected(0, "Sentinel boss", page.locator("#sheet [data-gallery]"))
    page.keyboard.press("Escape")
    assert page.locator("#sheet").get_attribute("aria-hidden") == "false"
    assert detail.evaluate("el => el === document.activeElement")
    assert detail.get_attribute("aria-label") == "Enlarge ECHO.EXE: Sentinel boss"
    page.keyboard.press("Escape")
    page.wait_for_function("document.querySelector('#sheet').getAttribute('aria-hidden') === 'true'")
    assert bubble.evaluate("el => el === document.activeElement")
    closed_overlays(page)
    assert not errors, errors
    ctx.close()


def exercise_screenshot_viewer(browser, options, base):
    """Enlarged images and Close stay fully visible, including short screens."""
    ctx = browser.new_context(**options)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(base, wait_until="domcontentloaded")
    trigger = page.locator("#card-relay .zoom").first
    dialog = page.locator("#lb")
    close = dialog.get_by_role("button", name="Close screenshot")
    trigger.focus()
    page.keyboard.press("Enter")
    assert dialog.evaluate("el => el.open")
    page.wait_for_function("document.querySelector('#lb img').complete && document.querySelector('#lb img').naturalWidth > 0")
    assert close.evaluate("el => el === document.activeElement")
    assert not dialog.locator(".lb-gallery").is_visible()
    original_image = dialog.locator("img").get_attribute("src")
    page.keyboard.press("ArrowRight")
    assert dialog.locator("img").get_attribute("src") == original_image
    for width, height in ((1440, 900), (320, 568), (390, 844), (844, 390)):
        page.set_viewport_size({"width": width, "height": height})
        # Simulated mobile safe areas keep the picture clear of notches too.
        page.add_style_tag(content=":root { --safe-top: 26px; --safe-bottom: 26px; }")
        page.wait_for_timeout(100)
        geometry = dialog.evaluate("""d => {
          const im = d.querySelector('img'), b = d.querySelector('.lb-close');
          const i = im.getBoundingClientRect(), c = b.getBoundingClientRect();
          return {width: innerWidth, height: innerHeight,
                  image: {top:i.top,right:i.right,bottom:i.bottom,left:i.left,width:i.width,height:i.height},
                  close: {top:c.top,right:c.right,bottom:c.bottom,left:c.left,width:c.width,height:c.height},
                  aspect: im.naturalWidth/im.naturalHeight,
                  scroll: [d.scrollWidth-d.clientWidth,d.scrollHeight-d.clientHeight]};
        }""")
        for r in (geometry["image"], geometry["close"]):
            assert r["left"] >= -1 and r["top"] >= -1, geometry
            assert r["right"] <= geometry["width"] + 1 and r["bottom"] <= geometry["height"] + 1, geometry
        assert geometry["close"]["width"] >= 44 and geometry["close"]["height"] >= 44, geometry
        assert geometry["close"]["bottom"] <= geometry["image"]["top"] + 1, geometry
        assert abs(geometry["image"]["width"]/geometry["image"]["height"] - geometry["aspect"]) < .02, geometry
        assert max(geometry["scroll"]) <= 1, geometry
    if options.get("has_touch"):
        close.tap()
    else:
        page.keyboard.press("Enter")
    page.wait_for_function("!document.querySelector('#lb').open")
    assert trigger.evaluate("el => el === document.activeElement")
    closed_overlays(page)

    # Opening a screenshot from a project bubble still returns to that
    # project's sheet, and a second Escape is what dismisses the sheet.
    page.set_viewport_size(options["viewport"])
    bubble = page.get_by_role("button", name="Open Relay")
    bubble.focus()
    bubble.press("Enter")
    page.wait_for_selector(".sheet.open .inner .relay")
    page.wait_for_function("getComputedStyle(document.querySelector('.sheet .inner')).opacity === '1'")
    detail = page.locator("#sheet .zoom").first
    detail.focus()
    page.keyboard.press("Enter")
    assert close.evaluate("el => el === document.activeElement")
    close.click()
    page.wait_for_function("!document.querySelector('#lb').open")
    assert page.locator("#sheet").get_attribute("aria-hidden") == "false"
    assert detail.evaluate("el => el === document.activeElement")
    page.keyboard.press("Escape")
    page.wait_for_function("document.querySelector('#sheet').getAttribute('aria-hidden') === 'true'")
    assert bubble.evaluate("el => el === document.activeElement")
    closed_overlays(page)
    assert not errors, errors
    ctx.close()


def exercise_decklab_links(browser, base):
    """Each Deck Lab shortcut opens the screen it names, so a data update can't leave a dead link."""
    page = browser.new_page()
    page.goto(base, wait_until="domcontentloaded")
    links = page.locator("#card-decklab .cases a").evaluate_all("els => els.map(a => a.href)")
    page.close()
    ready = ("#type/", ".sample-section"), ("#compare/", "h2:has-text('Compare decks')"), ("#cards/", ".ygo-item"), ("#card/", "#finds h2:has-text('Searched by')")
    assert len(links) == len(ready), links
    for link, (route, selector) in zip(links, ready):
        assert "/decklab/" + route in link, link
        page = browser.new_page()
        page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
        page.goto(link, wait_until="domcontentloaded")
        page.locator(selector).first.wait_for(timeout=30000)
        if route == "#cards/":
            assert page.get_by_label("Restriction").input_value() == "ocg"
        page.close()


def exercise_relay_results(browser, base):
    """The page and bubble sheet both lead straight to Relay's actual benchmark."""
    for mobile in (False, True):
        for sheet in (False, True):
            context = browser.new_context(
                viewport={"width": 320 if mobile else 1440, "height": 568 if mobile else 900},
                is_mobile=mobile, has_touch=mobile, reduced_motion="reduce",
            )
            page = context.new_page()
            errors, requests = [], []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.on("request", lambda request: requests.append(request.url))
            page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
            page.goto(base, wait_until="domcontentloaded")
            if sheet:
                bubble = page.get_by_role("button", name="Open Relay")
                bubble.focus()
                bubble.press("Enter")
                page.wait_for_selector(".sheet.open .inner .relay")
                page.wait_for_function("getComputedStyle(document.querySelector('.sheet .inner')).opacity === '1'")
                row = page.locator("#sheet .relay .project-links")
            else:
                row = page.locator("#card-relay .project-links")
            assert row.get_by_role("link").all_inner_texts() == ["Try Relay", "Test results", "View source"]
            link = row.get_by_role("link", name="Test results", exact=True)
            assert link.get_attribute("href") == "/relay/#test-results"
            assert row.evaluate("""r => r.scrollWidth <= r.clientWidth + 1 &&
              [...r.querySelectorAll('a')].every(a => {
                const x = a.getBoundingClientRect(), p = r.getBoundingClientRect();
                return x.left >= p.left - 1 && x.right <= p.right + 1;
              })""")
            if mobile:
                link.tap()
            else:
                link.focus()
                assert link.evaluate("a => a === document.activeElement")
                page.keyboard.press("Enter")
            page.wait_for_url(base + "/relay/#test-results")
            page.locator("#evalDialog[open]").wait_for()
            page.locator("#evalCases .source").nth(51).wait_for(state="attached")
            assert page.locator("#evalCases .source").count() == 52
            assert page.locator("#evalScope").inner_text() == "I wrote 52 fictional tickets with expected answers. These test built-in matching only, not local AI or real-world accuracy."
            assert page.locator("#queueCount").inner_text() == "20"
            assert page.locator("#analysisStatus").inner_text() == "READY"
            assert not page.locator("#copyReply").count()
            assert page.locator("#evalDialog").evaluate("e => e.scrollWidth <= e.clientWidth + 1")
            assert not any("/api/analyze" in request for request in requests)
            assert not errors, errors
            if mobile:
                page.locator("#closeEval").tap()
            else:
                page.keyboard.press("Escape")
            page.wait_for_url(base + "/relay/")
            assert not page.locator("#evalDialog").is_visible()
            assert page.locator("#analysisStatus").inner_text() == "READY"
            page.go_back()
            assert page.url.startswith(base + "/") and "/relay/" not in page.url
            assert not errors, errors
            context.close()


def exercise_relay_case(browser, base):
    """The existing technical details point to one public fictional safety case."""
    for mobile in (False, True):
        for sheet in (False, True):
            context = browser.new_context(
                viewport={"width": 320 if mobile else 1440, "height": 568 if mobile else 900},
                is_mobile=mobile, has_touch=mobile, reduced_motion="reduce",
            )
            page = context.new_page()
            errors, requests = [], []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.on("request", lambda request: requests.append(request.url))
            page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
            page.goto(base, wait_until="domcontentloaded")
            if sheet:
                bubble = page.get_by_role("button", name="Open Relay")
                bubble.focus()
                bubble.press("Enter")
                page.wait_for_selector(".sheet.open .inner .relay")
                page.wait_for_function("getComputedStyle(document.querySelector('.sheet .inner')).opacity === '1'")
                card = page.locator("#sheet .relay")
            else:
                card = page.locator("#card-relay")
                if mobile:
                    card.get_by_role("button", name="More about Relay").tap()
            technical = card.locator(".technical")
            assert not technical.evaluate("el => el.open")
            summary = technical.locator("summary")
            if sheet:
                close = page.locator("#sheet .close")
                close.focus()
                page.keyboard.press("Shift+Tab")
                assert summary.evaluate("el => document.activeElement === el")
                page.keyboard.press("Tab")
                assert close.evaluate("el => document.activeElement === el")
            if mobile:
                summary.tap()
            else:
                summary.focus()
                page.keyboard.press("Enter")
            assert technical.evaluate("el => el.open")
            link = technical.get_by_role("link", name="One fictional MFA case")
            assert link.get_attribute("href") == "/relay/#test-results/EV-06"
            assert link.evaluate("el => getComputedStyle(el).textDecorationLine.includes('underline')")
            assert "not local AI or real-world accuracy" in technical.inner_text()
            assert technical.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
            if sheet:
                close.focus()
                page.keyboard.press("Shift+Tab")
                assert link.evaluate("el => document.activeElement === el")
                page.keyboard.press("Tab")
                assert close.evaluate("el => document.activeElement === el")
            if mobile:
                link.tap()
            else:
                link.focus()
                assert link.evaluate("a => a === document.activeElement")
                page.keyboard.press("Enter")
            page.wait_for_url(base + "/relay/#test-results/EV-06")
            page.locator("#evalDialog[open]").wait_for()
            case = page.locator('#evalCases details[data-case-id="EV-06"][open]')
            case.wait_for()
            assert case.locator("summary").evaluate("el => document.activeElement === el")
            assert "unexpected MFA approval requests" in case.inner_text()
            assert "Guide: KB-103 · matched" in case.inner_text()
            assert "Next move: Hand it off · matched" in case.inner_text()
            assert page.locator("#evalCases details[data-case-id]").count() == 52
            assert page.locator("#evalScope").inner_text() == "I wrote 52 fictional tickets with expected answers. These test built-in matching only, not local AI or real-world accuracy."
            assert page.locator("#queueCount").inner_text() == "20"
            assert page.locator("#analysisStatus").inner_text() == "READY"
            assert not page.locator("#copyReply").count()
            assert not any("/api/analyze" in request for request in requests)
            assert not errors, errors
            if mobile:
                page.locator("#closeEval").tap()
            else:
                page.keyboard.press("Escape")
            page.wait_for_url(base + "/relay/")
            page.go_back()
            assert page.url.startswith(base + "/") and "/relay/" not in page.url
            assert not errors, errors
            context.close()


def exercise_mobile_taps(browser, iphone, base):
    """Real touch activation cannot navigate through a sheet or lose named bubbles."""
    ctx = browser.new_context(**iphone)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(base + "/?debug", wait_until="domcontentloaded")
    page.wait_for_function("window.__bubbles && window.__bubbles.B.length >= 9")
    page.evaluate("window.scrollTo({top:250,behavior:'instant'})")
    page.wait_for_function("scrollY >= 249")

    def target(card):
        # Place the selected moving circle in a hittable spot for reproducible
        # touchscreen coordinates, without stopping the real physics loop.
        return page.evaluate("""card => {
          const b = window.__bubbles.B.find(o => o.el.dataset.open === card);
          const h = document.querySelector('#hero').getBoundingClientRect();
          const y = Math.max(h.bottom + scrollY + b.r + 14, scrollY + 240);
          const H = document.querySelector('#top').clientHeight;
          // Clear the target's landing area so random collisions cannot move
          // it out from under the touch between coordinate read and dispatch.
          for (const o of window.__bubbles.B) {
            if (o === b) continue;
            Object.assign(o, {x: o.r + (o.x % Math.max(1, innerWidth - 2 * o.r)),
                y: H - o.r - o.labelSpace, vx: 0, vy: 0, hov: false, st: 9, tx: ''});
            o.el.style.transform = 'translate3d(' + (o.x - o.r) + 'px,' + (o.y - o.r) + 'px,0)';
          }
          Object.assign(b, {x: innerWidth / 2, y, vx: 0, vy: 0, hov: false, st: 9, tx: ''});
          b.el.style.transform = 'translate3d(' + (b.x - b.r) + 'px,' + (b.y - b.r) + 'px,0)';
          b.el.style.zIndex = '12';
          const r = b.el.getBoundingClientRect();
          return [r.left + r.width / 2, r.top + r.height / 2];
        }""", card)

    def clear_target(card):
        page.locator(f'[data-open="{card}"]').evaluate("el => el.style.zIndex = ''")

    def all_present():
        assert page.evaluate("""() => window.__bubbles.B.filter(b => b.el.dataset.open).every(
          b => !b.gone && !b.drag && getComputedStyle(b.el).opacity === '1' &&
          Number.isFinite(b.x) && Number.isFinite(b.y) && getComputedStyle(b.el).visibility === 'visible')""")

    def tap(card):
        x, y = target(card)
        page.touchscreen.tap(x, y)
        page.wait_for_function("document.querySelector('#sheet')?.classList.contains('open')", timeout=5000)
        assert page.url.endswith('/?debug'), page.url
        assert page.locator('#sheet .inner').evaluate("el => el.children.length === 1")
        assert page.evaluate("""card => {
          const original = document.getElementById(card).querySelector('h2,h3,h4');
          const shown = document.querySelector('#sheet .inner h2, #sheet .inner h3, #sheet .inner h4');
          return !!original && !!shown && original.textContent === shown.textContent;
        }""", card), card
        all_present()
        assert page.locator("#sheet").evaluate("el => getComputedStyle(el).display") == "grid"
        clear_target(card)

    def close():
        page.wait_for_function("""() => {
          const b = document.querySelector('#sheet .box');
          return b.getAnimations().length === 0 && getComputedStyle(b).opacity === '1';
        }""")
        r = page.locator("#sheet .close").bounding_box()
        page.touchscreen.tap(r["x"] + r["width"] / 2, r["y"] + r["height"] / 2)

    cards = page.locator(".bubble[data-open]").evaluate_all("els => els.map(e => e.dataset.open)")
    for card in cards:
        tap(card)
        close()
        page.wait_for_function("document.querySelector('#sheet').getAttribute('aria-hidden') === 'true'")
        closed_overlays(page)
        all_present()
    # Native browser navigation dismisses and restores the same bubble
    # without leaving this page or changing its URL.
    tap("card-relay")
    old_url = page.url
    old_scroll = page.evaluate("scrollY")
    page.go_back()
    page.wait_for_function("document.querySelector('#sheet').getAttribute('aria-hidden') === 'true'")
    assert page.url == old_url and abs(page.evaluate("scrollY") - old_scroll) <= 2
    assert page.locator('[data-open="card-relay"]').evaluate("el => el === document.activeElement")
    closed_overlays(page)
    all_present()
    page.go_forward()
    page.wait_for_selector(".sheet.open .inner .relay")
    assert page.url == old_url
    close()
    page.wait_for_function("document.querySelector('#sheet').getAttribute('aria-hidden') === 'true'")
    assert page.evaluate("!history.state?.portfolioSheet")
    closed_overlays(page)
    all_present()

    # Rapidly tapping through a closing overlay must neither open a stale
    # blank sheet nor leave a project bubble permanently hidden.
    tap("card-relay")
    close()
    x, y = target("card-stride")
    page.touchscreen.tap(x, y)
    page.wait_for_function("document.querySelector('#sheet').getAttribute('aria-hidden') === 'true'")
    closed_overlays(page)
    all_present()
    assert not page.locator("#lb").evaluate("el => el.open")
    clear_target("card-stride")
    tap("card-stride")
    close()
    # If a browser cancels an in-flight animation, cleanup must still happen.
    page.evaluate("document.querySelector('#sheet .box').getAnimations().forEach(a => a.cancel())")
    page.wait_for_function("document.querySelector('#sheet').getAttribute('aria-hidden') === 'true'")
    closed_overlays(page)
    all_present()

    # A canceled pointer cannot leave a bubble dragging or accidentally
    # activate the project. The next actual tap still works.
    bubble = page.locator('[data-open="card-relay"]')
    x, y = target("card-relay")
    event = {"pointerId": 99, "pointerType": "touch", "isPrimary": True, "button": 0, "clientX": x, "clientY": y}
    bubble.dispatch_event("pointerdown", event)
    assert page.evaluate("window.__bubbles.B.some(b => b.drag && b.drag.id === 99)")
    bubble.dispatch_event("pointercancel", event)
    all_present()
    assert page.locator("#sheet").get_attribute("aria-hidden") == "true"
    tap("card-relay")
    close()
    page.wait_for_function("document.querySelector('#sheet').getAttribute('aria-hidden') === 'true'")
    closed_overlays(page)
    moving(page)
    assert not errors, errors
    ctx.close()


def settled(page):
    page.evaluate("""async () => {
      for (let last = -1, same = 0; same < 6;) {
        await new Promise(requestAnimationFrame);
        same = scrollY === last ? same + 1 : 0; last = scrollY;
      }
    }""")


def exercise_skills(browser, options, base):
    """A skill opens only the projects that list it, and Show all brings the rest back."""
    ctx = browser.new_context(**options, reduced_motion="reduce")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(base + "/", wait_until="domcontentloaded")
    cards = page.locator(".projects .card")
    shown = lambda: [c.get_attribute("id") for c in cards.all() if c.is_visible()]
    everything = shown()
    for skill, expected in (("Python", {"card-gh", "card-decklab", "card-mirage", "card-relay"}),
                            ("SQL", {"card-decklab", "card-stride"}), ("GSC", {"card-xz"})):
        chip = page.locator(f'.chips button[aria-label^="{skill}: "]')
        assert chip.get_attribute("aria-label") == f"{skill}: show {len(expected)} project{'s' if len(expected) > 1 else ''}"
        chip.focus()
        # The page scrolls smoothly to a focused skill; WebKit is still moving here.
        settled(page)
        page.keyboard.press("Enter")
        settled(page)
        assert set(shown()) == expected, (skill, shown())
        picked = page.locator("#picked")
        assert picked.locator("[role=status]").inner_text() == f"Projects with {skill}"
        box = picked.bounding_box()
        assert 0 < box["y"] < page.evaluate("innerHeight"), box
        page.keyboard.press("Enter")
        assert shown() == everything and not picked.is_visible()
        assert page.evaluate("document.activeElement.textContent") == "My projects"
    # A skill no project card lists stays plain text.
    assert page.locator(".chips button", has_text="Cisco IOS").count() == 0
    assert page.locator(".chips span", has_text="Cisco IOS").count() == 1
    assert not errors, errors
    ctx.close()


def exercise_project_index(browser, options, base):
    """Stationary project links work with keyboard, touch, filters and native history."""
    context = browser.new_context(**options, reduced_motion="reduce")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
    page.goto(base + "/#work", wait_until="domcontentloaded")
    index = page.locator("#project-index")
    summary = index.locator("summary")
    links = index.locator(".project-index-links a")
    cards = page.locator(".projects .card")
    hashes = cards.evaluate_all("els => els.map(e => '#' + e.id)")
    assert links.evaluate_all("els => els.map(e => e.hash)") == hashes
    assert links.all_text_contents() == ["ECHO.EXE", "Deck Lab", "Mirage", "Relay", "Stride", "Signal", "X-Zombies"]
    assert not index.evaluate("e => e.open") and not links.first.is_visible()
    assert summary.bounding_box()["height"] >= 44
    summary.focus()
    settled(page)
    page.keyboard.press("Enter")
    assert index.evaluate("e => e.open")
    page.keyboard.press("Tab")
    assert links.first.evaluate("e => e === document.activeElement")
    page.keyboard.press("Escape")
    assert not index.evaluate("e => e.open") and summary.evaluate("e => e === document.activeElement")
    mobile = options.get("has_touch", False)

    def open_index():
        if not index.evaluate("e => e.open"):
            if mobile:
                summary.tap()
            else:
                summary.focus()
                settled(page)
                page.keyboard.press("Enter")
        assert index.evaluate("e => e.open")
        assert links.evaluate_all("""els => els.every(e => {
          const r = e.getBoundingClientRect();
          return r.height >= 44 && r.left >= 0 && r.right <= innerWidth + 1;
        })""")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")

    def jump(card_id):
        open_index()
        link = index.locator(f'a[href="#{card_id}"]')
        if mobile:
            link.tap()
        else:
            link.focus()
            settled(page)
            page.keyboard.press("Enter")
        page.wait_for_url(base + f"/#{card_id}")
        card = page.locator(f"#{card_id}")
        heading = card.locator("h3")
        page.wait_for_function("id => document.activeElement === document.querySelector('#' + id + ' h3')", arg=card_id)
        settled(page)
        assert not index.evaluate("e => e.open")
        assert card.is_visible() and heading.is_visible()
        assert card.evaluate("""el => {
          const top = el.getBoundingClientRect().top, nav = document.querySelector('nav').getBoundingClientRect().bottom;
          return top >= nav - 2 && top < innerHeight;
        }"""), card_id
        assert not page.locator("#sheet.open").count()

    jump("card-relay")
    assert page.locator("#card-relay .project-links a").first.get_attribute("href") == "/relay/"
    page.go_back()
    page.wait_for_url(base + "/#work")
    assert not index.evaluate("e => e.open")

    # Choosing a result already in a skill view does not discard its filter.
    chip = page.locator('.chips button[aria-label^="GSC: "]')
    if mobile:
        chip.tap()
    else:
        chip.focus()
        settled(page)
        page.keyboard.press("Enter")
    picked = page.locator("#picked")
    assert picked.is_visible()
    jump("card-xz")
    assert picked.is_visible() and cards.filter(visible=True).count() == 1

    # A different project is hidden by that skill, so reveal it and all other
    # cards before the ordinary anchor scrolls, including a hidden stack.
    jump("card-decklab")
    assert not picked.is_visible() and cards.filter(visible=True).count() == 7
    page.go_back()
    page.wait_for_url(base + "/#card-xz")
    page.go_forward()
    page.wait_for_url(base + "/#card-decklab")

    # The permalink still targets the current public card in a new tab, not a
    # bubble sheet or a stored preference.
    fresh = context.new_page()
    fresh.goto(base + "/#card-relay", wait_until="domcontentloaded")
    fresh.locator("#card-relay h3").wait_for()
    assert fresh.url.endswith("#card-relay")
    assert fresh.locator("#card-relay .project-links a").first.get_attribute("href") == "/relay/"
    assert not fresh.locator("#sheet.open").count()
    fresh.close()
    assert not errors, errors
    context.close()
    print(f"Project index: exact links, keyboard, touch/desktop, scoped filters and shareable history ({'phone' if mobile else 'desktop'})")


def exercise_contact_copy(browser, options, base):
    """Copy the existing address in Contact and its sheet, or reveal it on denial."""
    ctx = browser.new_context(**options, reduced_motion="reduce")
    # Distinguish the page's requested value from a browser-level permissions
    # denial; the native Chromium clipboard path is exercised below separately.
    ctx.add_init_script("""
      window.copiedEmails = []; window.denyClipboard = false;
      Object.defineProperty(navigator, 'clipboard', { configurable: true, value: {
        writeText: text => {
          if (window.denyClipboard) return Promise.reject(new Error('Denied'));
          window.copiedEmails.push(text); return Promise.resolve();
        }
      } });
    """)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    mobile = options.get("has_touch", False)

    def activate(button):
        if mobile:
            button.tap()
        else:
            button.focus()
            settled(page)
            page.keyboard.press("Enter")

    def check_contact(root):
        email = root.locator('a[href^="mailto:"]').get_attribute("href").removeprefix("mailto:")
        assert email == "joshua.tsche@gmail.com"
        button = root.get_by_role("button", name="Copy email")
        status = root.locator(".copy-feedback")
        assert status.text_content() == ""
        page.wait_for_function("el => el.getBoundingClientRect().height >= 44", arg=button.element_handle())
        assert button.bounding_box()["height"] >= 44
        before = page.evaluate("copiedEmails.length")
        activate(button)
        page.wait_for_function("el => el.textContent === 'Email copied.'", arg=status.element_handle())
        assert button.inner_text() == "Copied"
        assert status.text_content() == "Email copied."
        assert page.evaluate("copiedEmails.length") == before + 1
        assert page.evaluate("copiedEmails.at(-1)") == email
        page.evaluate("window.denyClipboard = true")
        activate(button)
        status_text = "Copy manually: " + email
        page.wait_for_function("el => el.classList.contains('manual') && el.getBoundingClientRect().width > 50", arg=status.element_handle())
        assert status.text_content() == status_text
        assert status.evaluate("el => el.classList.contains('manual') && el.getBoundingClientRect().width > 50")
        assert page.evaluate("copiedEmails.length") == before + 1
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        assert button.inner_text() == "Copy email"
        page.evaluate("window.denyClipboard = false")
        activate(button)
        page.wait_for_function("el => el.textContent === 'Email copied.'", arg=status.element_handle())
        assert status.text_content() == "Email copied."
        assert status.evaluate("el => !el.classList.contains('manual')")
        assert page.evaluate("copiedEmails.at(-1)") == email

    page.goto(base + "/#contact", wait_until="domcontentloaded")
    check_contact(page.locator("#contact"))
    page.goto(base + "/?debug", wait_until="domcontentloaded")
    page.wait_for_function("window.__bubbles && window.__bubbles.B.length >= 8")
    bubble = page.locator('[data-open="card-contact"]')
    bubble.focus()
    page.keyboard.press("Enter")
    sheet = page.get_by_role("dialog", name="Let's talk.")
    sheet.wait_for()
    check_contact(sheet)
    sheet.get_by_role("button", name="Close").click()
    page.locator("#sheet").wait_for(state="hidden")
    assert not errors, errors
    ctx.close()


def exercise_native_email_clipboard(browser, base):
    """The Chromium test computer's clipboard receives the exact existing address."""
    if browser.browser_type.name != "chromium":
        return
    ctx = browser.new_context(permissions=["clipboard-read", "clipboard-write"], reduced_motion="reduce")
    page = ctx.new_page()
    page.goto(base + "/#contact", wait_until="domcontentloaded")
    button = page.locator("#contact").get_by_role("button", name="Copy email")
    button.click()
    page.wait_for_function("document.querySelector('#contact .copy-feedback').textContent === 'Email copied.'")
    assert page.evaluate("navigator.clipboard.readText()") == "joshua.tsche@gmail.com"
    ctx.close()


def exercise_iphone_sizes(browser, iphone, base):
    """Short portrait viewport, larger safe areas, and landscape must not clip the title."""
    ctx = browser.new_context(**iphone, reduced_motion="reduce")
    page = ctx.new_page()
    page.goto(base + "/?debug", wait_until="domcontentloaded")
    page.wait_for_function("window.__bubbles && window.__bubbles.B.length >= 8")
    # Browser emulators report zero insets; inject a realistic notch/home
    # indicator to exercise the same CSS variables on both engines.
    page.add_style_tag(content=":root { --safe-top: 47px; --safe-bottom: 34px; }")
    for width, height in ((320, 568), (375, 667), (390, 660), (390, 844), (844, 390)):
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(200)
        nav = page.locator("nav").bounding_box()
        title = page.locator("h1").bounding_box()
        hero = page.locator("#hero").bounding_box()
        assert title["y"] >= nav["y"] + nav["height"] + 8, (width, height, title, nav)
        assert title["x"] >= 0 and title["x"] + title["width"] <= width + 1
        if width <= 560:
            assert hero["y"] + hero["height"] <= height + 1, (width, height, hero)
        verify_backdrop(backdrop(page))
        before = backdrop(page)
        page.evaluate("window.scrollTo({top:200, behavior:'instant'})")
        page.wait_for_function("scrollY >= 199")
        verify_backdrop(backdrop(page))
        assert backdrop(page)["height"] == before["height"]
        page.evaluate("window.scrollTo({top:0, behavior:'instant'})")
        page.wait_for_function("scrollY === 0")
    ctx.close()

def main(engine):
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Handler, directory=str(ROOT))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = getattr(p, engine).launch()
            base = f"http://127.0.0.1:{server.server_port}"
            # WebKit uses the iPhone profile; desktop Chromium/WebKit cover
            # non-touch interaction and reduced-motion legacy state.
            exercise(browser, p.devices["iPhone 13"], base)
            exercise_gallery(browser, {"viewport": {"width": 1440, "height": 900}}, base)
            exercise_gallery(browser, {**p.devices["iPhone 13"], "reduced_motion": "reduce"}, base)
            exercise_screenshot_viewer(browser, {"viewport": {"width": 1440, "height": 900}}, base)
            exercise_screenshot_viewer(browser, {**p.devices["iPhone 13"], "reduced_motion": "reduce"}, base)
            exercise_skills(browser, {"viewport": {"width": 1440, "height": 900}}, base)
            exercise_skills(browser, {**p.devices["iPhone 13"]}, base)
            exercise_project_index(browser, {"viewport": {"width": 1440, "height": 900}}, base)
            exercise_project_index(browser, {"viewport": {"width": 320, "height": 568}, "is_mobile": True, "has_touch": True}, base)
            exercise_contact_copy(browser, {"viewport": {"width": 1440, "height": 900}}, base)
            exercise_contact_copy(browser, {**p.devices["iPhone 13"]}, base)
            exercise_native_email_clipboard(browser, base)
            clear_introduction(browser, base)
            project_collision_at_walls(browser, base)
            exercise_decklab_links(browser, base)
            exercise_relay_results(browser, base)
            exercise_relay_case(browser, base)
            exercise_iphone_sizes(browser, p.devices["iPhone 13"], base)
            exercise_mobile_taps(browser, p.devices["iPhone 13"], base)
            exercise(browser, {"viewport": {"width": 1440, "height": 900}, "reduced_motion": "reduce"}, base)
            browser.close()
            print(f"{engine}: mobile and desktop animation, backdrop, scroll, and Relay navigation passed")
    finally:
        server.shutdown()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "chromium")
