"""A clear short title is enough; blank tickets still need input."""
import json
import re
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
    expect(page.get_by_label("Details (optional)")).to_be_visible()
    activate(page.locator("#newTicket"))
    expect(page.locator("#title")).to_be_focused()
    page.locator("#title").fill("   ")
    page.locator("#description").fill("  ")
    activate(page.locator("#analyze"))
    expect(page.get_by_role("alert")).to_contain_text("Describe the problem first")
    expect(page.locator("#title")).to_be_focused()
    expect(page.locator("#analysisStatus")).to_have_text("READY")
    expect(page.locator("#draft")).to_have_count(0)

    # One useful field is enough for an exact built-in plan.
    page.locator("#description").fill("")
    page.locator("#title").fill("Printer paper jam")
    activate(page.locator("#analyze"))
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    expect(page.get_by_role("alert")).to_be_hidden()
    expect(page.locator(".step-title .citation").first).to_have_text("KB-106")
    expect(page.locator("#copyReply")).to_be_disabled()
    expect(page.locator("#exportJson")).to_be_disabled()
    activate(page.locator("#reviewCheck"), "Space")
    activate(page.locator("#markReview"))
    expect(page.locator("#copyReply")).to_be_enabled()
    with page.expect_download() as result:
        activate(page.locator("#exportJson"))
    report = json.loads(result.value.path().read_text())
    assert report["analysis"]["ticket_text"] == "Printer paper jam"
    assert report["analysis"]["decision"] == "triage"
    assert report["analysis"]["requires_review"] and not report["external_action_taken"]

    # Later details invalidate the existing plan and approval.
    page.locator("#description").fill("Paper jam near the tray.")
    expect(page.locator("#analysisStatus")).to_have_text("READY")
    expect(page.locator("#draft")).to_have_count(0)
    activate(page.locator("#analyze"))
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    expect(page.locator("#copyReply")).to_be_disabled()

    # Vague and high-risk short titles still follow their appropriate routes.
    activate(page.locator("#newTicket"))
    page.locator("#title").fill("Help")
    activate(page.locator("#analyze"))
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    expect(page.locator(".result-top")).to_contain_text(re.compile("need more info", re.I))
    expect(page.locator(".step-title .citation").first).to_have_text("KB-112")
    expect(page.locator("#copyReply")).to_be_disabled()
    activate(page.locator("#newTicket"))
    page.locator("#title").fill("Swollen battery")
    activate(page.locator("#analyze"))
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    expect(page.locator(".warning")).to_contain_text("Possible safety hazard")
    expect(page.locator(".result-top")).to_contain_text(re.compile("hand this off", re.I))
    expect(page.locator(".step-title .citation").first).to_have_text("KB-119")
    expect(page.locator("#copyReply")).to_be_disabled()

    # Description-only remains valid, as before.
    activate(page.locator("#newTicket"))
    page.locator("#description").fill("Printer paper jam")
    activate(page.locator("#analyze"))
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    expect(page.locator(".step-title .citation").first).to_have_text("KB-106")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    assert not outgoing, outgoing
