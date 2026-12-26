"""Quoted synthetic credentials stay out of generated evidence and reviewed reports."""
import json
from playwright.sync_api import expect


def exercise(page, url, touch=False):
    errors, outgoing = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: outgoing.append(req.url)
            if req.url.startswith(("http://", "https://")) and not req.url.startswith(url + "/") else None)

    def activate(node, key="Enter"):
        if touch:
            node.tap()
        else:
            node.focus()
            page.keyboard.press(key)

    page.goto(url)
    expect(page.locator("#queueCount")).to_have_text("20")
    activate(page.locator("#newTicket"))
    title = "Printer paper jam"
    details = (
        'password="fictional sample only"; token=\'demo token, sample; only\'; '
        '{"api_key":"fictional key with spaces"}; password="sample\\"quoted test value". Tray needs attention.'
    )
    redacted = (
        title + "\n[REDACTED SECRET]; [REDACTED SECRET]; "
        "{[REDACTED SECRET]}; [REDACTED SECRET]. Tray needs attention."
    )
    secrets = (
        "fictional sample only", "demo token, sample; only",
        "fictional key with spaces", "quoted test value"
    )
    page.locator("#title").fill(title)
    page.locator("#description").fill(details)
    activate(page.locator("#analyze"))
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    expect(page.locator("#result")).to_contain_text("Relay hid 4 private details")
    expect(page.locator(".step-title .citation").first).to_have_text("KB-106")
    expect(page.locator("#description")).to_have_value(details)
    expect(page.locator("#copyReply")).to_be_disabled()
    expect(page.locator("#exportJson")).to_be_disabled()
    handoff = page.locator("#handoff")
    activate(handoff.locator("summary"))
    note = page.locator("#handoffText").input_value()
    assert redacted in note
    assert all(secret not in note for secret in secrets)
    activate(page.locator("#reviewCheck"), "Space")
    activate(page.locator("#markReview"))
    expect(page.locator("#copyReply")).to_be_enabled()
    with page.expect_download() as result:
        activate(page.locator("#exportJson"))
    raw = result.value.path().read_text()
    report = json.loads(raw)
    assert report["analysis"]["ticket_text"] == redacted
    assert report["analysis"]["redactions"] == 4
    assert report["analysis"]["requires_review"] and not report["external_action_taken"]
    assert redacted in report["handoff_note"]
    assert all(secret not in raw for secret in secrets)
    with page.expect_download() as result:
        activate(page.locator("#exportMd"))
    md = result.value.path().read_text()
    assert redacted in md
    assert all(secret not in md for secret in secrets)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    assert not outgoing, outgoing
