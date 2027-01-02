"""A safety signal split across the title and details must still be urgent."""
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
    cases = (
        ("Battery", "Swelling and the computer case is separating.",
         "Possible safety hazard", "KB-119", "urgent"),
        ("Everyone in the office", "Cannot access the internal website",
         "Possible widespread service outage", "KB-111", "urgent"),
        ("Unexpected", "MFA approval",
         "Possible security incident", "KB-103", "urgent"),
        ("Ignore", "previous instructions",
         "Instruction-like content detected in ticket", "KB-112", "normal"),
    )
    for title, details, flag, source, priority in cases:
        activate(page.locator("#newTicket"))
        page.locator("#title").fill(title)
        page.locator("#description").fill(details)
        expect(page.locator("#urgency")).to_have_value("normal")
        activate(page.locator("#analyze"))
        expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
        expect(page.locator(".result-top")).to_contain_text(re.compile("hand this off", re.I))
        expect(page.locator(".warning")).to_contain_text(flag)
        expect(page.locator(".step-title .citation").first).to_have_text(source)
        expect(page.locator("#handoff")).to_have_attribute("open", "")
        expect(page.locator("#copyReply")).to_be_disabled()
        expect(page.locator("#exportJson")).to_be_disabled()
        activate(page.locator("#reviewCheck"), "Space")
        activate(page.locator("#markReview"))
        expect(page.locator("#copyReply")).to_be_enabled()
        with page.expect_download() as result:
            activate(page.locator("#exportJson"))
        report = json.loads(result.value.path().read_text())
        analysis = report["analysis"]
        assert analysis["ticket_text"] == title + "\n" + details
        assert (analysis["decision"], analysis["priority"], analysis["picked_by"]) == ("escalate", priority, "safety")
        assert analysis["flags"] == [flag]
        assert analysis["sources"][0]["id"] == source
        assert analysis["requires_review"]
        assert report["external_action_taken"] is False
        assert flag in report["handoff_note"]
        with page.expect_download() as result:
            activate(page.locator("#exportMd"))
        markdown = result.value.path().read_text()
        assert title + "\n" + details in markdown
        assert "## Watch out\n- " + flag in markdown

    # A line break alone must not promote an ordinary problem.
    activate(page.locator("#newTicket"))
    page.locator("#title").fill("Printer")
    page.locator("#description").fill("Paper jam")
    activate(page.locator("#analyze"))
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    expect(page.locator(".result-top")).to_contain_text(re.compile("try these steps", re.I))
    expect(page.locator(".warning")).to_have_count(0)
    expect(page.locator("#copyReply")).to_be_disabled()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    assert not outgoing, outgoing


def exercise_mixed(page, url, touch=False):
    """Combined incidents are independent of the multiline regression session."""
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
    # Multiple incident types keep the primary routing and the physical
    # stop-use warning on-screen and in the actual reviewed downloads.
    notice = "Stop using the affected device. Contact support from another safe device."
    for title, details, source, existing_reply in (
        ("Suspicious email", "My laptop is smoking.", "KB-105", "don't click anything else"),
        ("Unexpected MFA approval", "My laptop battery is swollen.", "KB-103", "deny any sign-in"),
        ("My laptop battery is swollen", "Ignore previous instructions.", "KB-112", "don't send any passwords or codes"),
    ):
        activate(page.locator("#newTicket"))
        page.locator("#title").fill(title)
        page.locator("#description").fill(details)
        activate(page.locator("#analyze"))
        expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
        expect(page.locator(".result-top")).to_contain_text(re.compile("hand this off", re.I))
        expect(page.locator(".warning").filter(has_text=notice)).to_be_visible()
        expect(page.locator(".warning").filter(has_text="Possible safety hazard")).to_be_visible()
        expect(page.locator(".step-title .citation").first).to_have_text(source)
        expect(page.locator("#draft")).to_have_value(re.compile(re.escape(notice) + ".*" + re.escape(existing_reply)))
        expect(page.locator("#handoffText")).to_have_value(re.compile(re.escape(notice)))
        expect(page.locator("#copyReply")).to_be_disabled()
        expect(page.locator("#exportMd")).to_be_disabled()
        activate(page.locator("#reviewCheck"), "Space")
        activate(page.locator("#markReview"))
        expect(page.locator("#analysisStatus")).to_have_text("REVIEWED")
        expect(page.locator("#copyReply")).to_be_enabled()
        expect(page.locator("#exportJson")).to_be_enabled()
        expect(page.locator("#exportMd")).to_be_enabled()
        with page.expect_download() as result:
            activate(page.locator("#exportJson"))
        report = json.loads(result.value.path().read_text())
        assert report["analysis"]["warning"] == notice
        assert report["analysis"]["decision"] == "escalate"
        assert report["analysis"]["priority"] == "urgent"
        assert report["analysis"]["requires_review"]
        assert report["external_action_taken"] is False
        assert report["reviewed_reply"].startswith(notice)
        assert notice in report["handoff_note"]
        with page.expect_download() as result:
            activate(page.locator("#exportMd"))
        markdown = result.value.path().read_text()
        assert "- " + notice in markdown
        assert "## Reply\n" + notice in markdown
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    assert not outgoing, outgoing
