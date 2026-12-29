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
    # The guide library follows the same title-or-details rule as Get plan.
    def open_guide(guide_id):
        toggle = page.locator("#toolsToggle")
        if toggle.is_visible() and toggle.get_attribute("aria-expanded") == "false":
            activate(toggle)
        activate(page.locator("#kbButton"))
        page.locator("#kbSearch").fill(guide_id)
        article = page.locator(f'[data-guide-id="{guide_id}"]')
        expect(article).to_be_visible()
        if article.get_attribute("open") is None:
            activate(article.locator("summary"))
        return article

    activate(page.locator("#newTicket"))
    page.locator("#title").fill("  ")
    page.locator("#description").fill("  ")
    article = open_guide("KB-106")
    expect(article.get_by_role("button", name="Use this guide")).to_have_count(0)
    activate(page.locator("#closeKb"))
    expect(page.locator("#analysisStatus")).to_have_text("READY")

    page.locator("#title").fill("Printer paper jam")
    page.locator("#description").fill("")
    article = open_guide("KB-106")
    activate(article.get_by_role("button", name="Use this guide"))
    expect(page.locator("#kbDialog")).to_be_hidden()
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    expect(page.locator(".step-title .citation").first).to_have_text("KB-106")
    expect(page.locator("#copyReply")).to_be_disabled()
    expect(page.locator("#exportJson")).to_be_disabled()
    activate(page.locator("#reviewCheck"), "Space")
    activate(page.locator("#markReview"))
    expect(page.locator("#copyReply")).to_be_enabled()

    # Replacing a reviewed title-only plan still asks first and retains it on cancel.
    article = open_guide("KB-120")
    activate(article.get_by_role("button", name="Use guide (new plan)"))
    expect(page.get_by_role("dialog", name="Use a different guide?")).to_be_visible()
    activate(page.locator("#keepPlan"))
    expect(page.locator("#copyReply")).to_be_enabled()
    expect(page.locator(".step-title .citation").first).to_have_text("KB-106")
    article = open_guide("KB-120")
    activate(article.get_by_role("button", name="Use guide (new plan)"))
    activate(page.locator("#confirmReplacePlan"))
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    expect(page.locator(".step-title .citation").first).to_have_text("KB-120")
    expect(page.locator("#copyReply")).to_be_disabled()
    expect(page.locator("#exportJson")).to_be_disabled()

    # Choosing an ordinary guide never overrides a title-only safety handoff.
    activate(page.locator("#newTicket"))
    page.locator("#title").fill("Swollen battery")
    article = open_guide("KB-106")
    activate(article.get_by_role("button", name="Use this guide"))
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    expect(page.locator(".warning")).to_contain_text("Possible safety hazard")
    expect(page.locator(".step-title .citation").first).to_have_text("KB-119")
    expect(page.locator("#copyReply")).to_be_disabled()
    article = open_guide("KB-106")
    expect(article.get_by_role("button", name=re.compile("Use"))).to_have_count(0)
    activate(page.locator("#closeKb"))

    # Repeated approvals need identity verification before a manual guide,
    # but are not an incident until the ticket says they were unrequested.
    activate(page.locator("#newTicket"))
    page.locator("#title").fill("My authenticator")
    page.locator("#description").fill("keeps asking me to confirm a login")
    article = open_guide("KB-106")
    activate(article.get_by_role("button", name="Use this guide"))
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    expect(page.locator(".result-top")).to_contain_text(re.compile("try these steps", re.I))
    expect(page.locator(".step-title .citation").first).to_have_text("KB-103")
    expect(page.locator(".warning")).to_have_count(0)
    expect(page.locator("#planExplanation")).to_have_attribute("open", "")
    expect(page.locator("#planExplanation")).to_contain_text("Repeated sign-in approvals need a check")
    expect(page.locator(".question-block")).to_contain_text("Did you start these sign-ins yourself?")
    expect(page.locator("#draft")).to_have_value(re.compile("don't approve a sign-in you didn't start"))
    expect(page.locator("#guidePicker")).to_have_count(0)
    expect(page.locator("#copyReply")).to_be_disabled()
    expect(page.locator("#exportJson")).to_be_disabled()
    article = open_guide("KB-106")
    expect(article.get_by_role("button", name=re.compile("Use"))).to_have_count(0)
    # Reading the library still works, only switching the safety plan is blocked.
    expect(article.locator(".evidence-list, .info ol")).to_be_visible()
    activate(page.locator("#closeKb"))
    activate(page.locator("#reviewCheck"), "Space")
    activate(page.locator("#markReview"))
    with page.expect_download() as result:
        activate(page.locator("#exportJson"))
    report = json.loads(result.value.path().read_text())
    plan=report["analysis"]
    assert (plan["sources"][0]["id"],plan["picked_by"],plan["decision"],plan["priority"]) == ("KB-103","safety","triage","normal")
    assert plan["flags"] == [] and plan["question"]["id"] == "KB-103:q1" and plan["requires_review"]
    assert not report["external_action_taken"]

    page.locator("#description").fill("keeps asking me to confirm a login even though I am not trying to sign in")
    expect(page.locator("#analysisStatus")).to_have_text("READY")
    activate(page.locator("#analyze"))
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    expect(page.locator(".warning")).to_contain_text("Possible security incident")
    expect(page.locator(".result-top")).to_contain_text(re.compile("hand this off", re.I))
    expect(page.locator("#draft")).to_have_value(re.compile("deny any sign-in"))
    expect(page.locator("#copyReply")).to_be_disabled()

    # A missing prompt is not a repeat of received approvals. The guide
    # picker remains available for ordinary, non-incident tickets.
    activate(page.locator("#newTicket"))
    page.locator("#title").fill("I keep missing the login approval prompt")
    article = open_guide("KB-106")
    activate(article.get_by_role("button", name="Use this guide"))
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    expect(page.locator(".warning")).to_have_count(0)
    expect(page.locator(".step-title .citation").first).to_have_text("KB-106")
    expect(page.locator("#guidePicker")).to_have_count(1)
    expect(page.locator("#copyReply")).to_be_disabled()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    assert not outgoing, outgoing
