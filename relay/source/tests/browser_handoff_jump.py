"""Jump to existing handoff evidence without sending, approving or changing work."""
import os
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import Handler


def exercise(page, url, touch):
    errors = []
    plans = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("request", lambda req: plans.append(req.url) if req.url.endswith("/api/analyze") else None)

    def use(control, key="Enter"):
        if touch:
            control.tap()
        else:
            control.focus()
            page.keyboard.press(key)

    def choose(ticket):
        toggle = page.locator("#queueToggle")
        if toggle.is_visible() and toggle.get_attribute("aria-expanded") == "false":
            use(toggle)
        use(page.locator(f'[data-ticket-id="{ticket}"]'))

    def analyze():
        use(page.locator("#analyze"))
        expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")

    page.goto(url)
    analyze()
    jump = page.locator("#jumpHandoff")
    expect(jump).to_be_hidden()
    for n in range(1, 5):
        use(page.get_by_role("checkbox", name=f"Step {n} done"), "Space")
    expect(jump).to_be_visible()
    panel = page.locator("#handoff")
    use(panel.locator("summary"))
    expect(panel).not_to_have_attribute("open", "")
    text = page.locator("#handoffText").input_value()
    reply = page.locator("#draft").input_value()
    count = len(plans)
    use(jump)
    expect(panel.locator("summary")).to_be_focused()
    expect(panel).to_have_attribute("open", "")
    expect(page.locator("#handoffText")).to_have_value(text)
    expect(page.locator("#draft")).to_have_value(reply)
    expect(page.locator("#copyReply")).to_be_disabled()
    assert len(plans) == count
    use(page.get_by_role("checkbox", name="Step 4 done"), "Space")
    expect(jump).to_be_hidden()
    choose("HD-2402")
    analyze()
    expect(jump).to_be_visible()
    expect(page.locator("#stepProgress")).to_have_text("0 of 4 done")
    use(page.locator("#reviewCheck"), "Space")
    use(page.locator("#markReview"))
    expect(page.locator("#copyReply")).to_be_enabled()
    use(panel.locator("summary"))
    expect(panel).not_to_have_attribute("open", "")
    reply = page.locator("#draft").input_value()
    text = page.locator("#handoffText").input_value()
    count = len(plans)
    use(jump)
    expect(panel.locator("summary")).to_be_focused()
    expect(panel).to_have_attribute("open", "")
    expect(page.locator("#handoffText")).to_have_value(text)
    expect(page.locator("#draft")).to_have_value(reply)
    expect(page.locator("#copyReply")).to_be_enabled()
    expect(page.locator("#stepProgress")).to_have_text("0 of 4 done")
    assert len(plans) == count
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as p:
            options = {"headless": True, "args": ["--no-sandbox"]}
            if os.getenv("CHROMIUM_EXECUTABLE"):
                options["executable_path"] = os.environ["CHROMIUM_EXECUTABLE"]
            browser = p.chromium.launch(**options)
            for url in (f"http://127.0.0.1:{server.server_port}", (ROOT.parent / "index.html").as_uri()):
                for width, touch in ((1440, False), (390, False), (320, True)):
                    with browser.new_context(viewport={"width": width, "height": 844},
                            reduced_motion="reduce", has_touch=touch, is_mobile=touch) as context:
                        exercise(context.new_page(), url, touch)
            browser.close()
        print("PASS local and published handoff jump, desktop/phone keyboard and touch")
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == "__main__":
    main()
