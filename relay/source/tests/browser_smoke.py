"""Optional Chromium/Playwright UI smoke test, no external network; python tests/browser_smoke.py."""
import base64, json, os, re, sys, threading
from pathlib import Path
from http.server import ThreadingHTTPServer
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from server import Handler
from playwright.sync_api import sync_playwright,expect

def next_plan_flow(page, touch=False):
    # A new synthetic session. Move through the urgent-first planning queue
    # without losing reviewed work or starting another analysis automatically.
    page.reload()
    expect(page.locator("#queueCount")).to_have_text("20")
    def open_queue():
        if page.locator("#queueBody").get_attribute("data-collapsed") == "true":
            page.locator("#queueToggle").click()
    def activate(node):
        if touch:
            node.tap()
        else:
            node.focus();page.keyboard.press("Enter")
    open_queue()
    activate(page.locator('[data-filter="unplanned"]'))
    expect(page.locator("#tickets .ticket")).to_have_count(20)
    assert page.locator("#tickets .ticket").evaluate_all("rows => rows.slice(0,3).map(row => row.dataset.ticketId)") == ["HD-2402","HD-2404","HD-2411"]
    activate(page.locator('[data-ticket-id="HD-2401"]'))
    page.locator("#analyze").click()
    expect(page.locator("#nextPlanTicket")).to_be_visible()
    page.locator("#draft").fill("Reviewed fictional reply")
    page.locator("#reviewCheck").check();page.locator("#markReview").click()
    expect(page.locator("#copyReply")).to_be_enabled()
    open_queue()
    page.locator("#search").fill("zz-no-match")
    expect(page.locator("#nextPlanTicket")).to_be_hidden()
    page.locator("#search").fill("Finance")
    expect(page.locator("#tickets .ticket")).to_have_count(2)
    expect(page.locator("#tickets .ticket").first).to_have_attribute("data-ticket-id","HD-2404")
    reset = page.locator("#clearQueueFilters")
    expect(reset).to_be_visible()
    activate(reset)
    expect(page.locator("#search")).to_have_value("")
    expect(page.locator("#search")).to_be_focused()
    expect(page.locator('[data-filter="all"]')).to_have_attribute("aria-pressed", "true")
    expect(reset).to_be_hidden()
    expect(page.locator("#ticketId")).to_have_text("HD-2401")
    expect(page.locator("#draft")).to_have_value("Reviewed fictional reply")
    expect(page.locator("#copyReply")).to_be_enabled()
    activate(page.locator('[data-filter="unplanned"]'))
    page.locator("#search").fill("Finance")
    expect(page.locator("#tickets .ticket")).to_have_count(2)
    activate(page.locator("#nextPlanTicket"))
    expect(page.locator("#ticketId")).to_have_text("HD-2404")
    expect(page.locator("#search")).to_have_value("Finance")
    expect(page.locator("#ticketHeading")).to_be_focused()
    expect(page.locator("#analysisStatus")).to_have_text("READY")
    expect(page.locator("#draft")).to_have_count(0)
    expect(page.locator("#reviewCount")).to_have_text("1")
    page.locator("#analyze").click()
    expect(page.locator("#copyReply")).to_be_disabled()
    activate(page.locator("#nextPlanTicket"))
    expect(page.locator("#ticketId")).to_have_text("HD-2418")
    expect(page.locator("#analysisStatus")).to_have_text("READY")
    page.locator("#analyze").click()
    expect(page.locator("#copyReply")).to_be_disabled()
    expect(page.locator("#nextPlanTicket")).to_be_hidden()
    open_queue()
    page.locator("#search").fill("")
    activate(page.locator('[data-filter="all"]'))
    activate(page.locator('[data-ticket-id="HD-2401"]'))
    expect(page.locator("#draft")).to_have_value("Reviewed fictional reply")
    expect(page.locator("#copyReply")).to_be_enabled()
    expect(page.locator("#reviewCount")).to_have_text("1")
    expect(page.locator("#nextPlanTicket")).to_be_hidden()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Horizontal overflow in planning queue"

def scoped_review_flow(page, touch=False):
    """Complete only the matching review queue, keeping urgent plans first."""
    page.reload()
    expect(page.locator("#queueCount")).to_have_text("20")
    def open_queue():
        if page.locator("#queueBody").get_attribute("data-collapsed") == "true":
            page.locator("#queueToggle").click()
    def activate(node):
        if touch:
            node.tap()
        else:
            node.focus();page.keyboard.press("Enter")
    def approve():
        page.locator("#reviewCheck").check()
        page.locator("#markReview").click()
    for ticket in ("HD-2402","HD-2411","HD-2406","HD-2403"):
        open_queue()
        activate(page.locator(f'[data-ticket-id="{ticket}"]'))
        page.locator("#analyze").click()
        expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    page.locator("#draft").fill("Reviewed fictional scoped reply")
    open_queue()
    activate(page.locator('[data-filter="pending"]'))
    page.locator("#search").fill("Operations")
    expect(page.locator("#tickets .ticket")).to_have_count(3)
    approve()
    expect(page.locator("#nextReview")).to_be_visible()
    open_queue()
    page.locator("#search").fill("not matching")
    expect(page.locator("#nextReview")).to_be_hidden()
    page.locator("#search").fill("Operations")
    activate(page.locator("#nextReview"))
    expect(page.locator("#ticketId")).to_have_text("HD-2411")
    expect(page.locator("#search")).to_have_value("Operations")
    expect(page.locator("#planHeading")).to_be_focused()
    expect(page.locator("#copyReply")).to_be_disabled()
    expect(page.locator("#exportJson")).to_be_disabled()
    approve()
    activate(page.locator("#nextReview"))
    expect(page.locator("#ticketId")).to_have_text("HD-2406")
    expect(page.locator("#copyReply")).to_be_disabled()
    approve()
    expect(page.locator("#nextReview")).to_be_hidden()
    expect(page.locator("#reviewPendingCount")).to_have_text("1")
    open_queue()
    page.locator("#search").fill("")
    expect(page.locator("#nextReview")).to_be_visible()
    activate(page.locator("#nextReview"))
    expect(page.locator("#ticketId")).to_have_text("HD-2402")
    expect(page.locator("#copyReply")).to_be_disabled()
    open_queue()
    activate(page.locator('[data-filter="all"]'))
    activate(page.locator('[data-ticket-id="HD-2403"]'))
    expect(page.locator("#draft")).to_have_value("Reviewed fictional scoped reply")
    expect(page.locator("#copyReply")).to_be_enabled()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def plan_reading_flow(page, touch=False):
    # Folded steps and evidence belong to the exact plan, not a ticket ID.
    page.reload()
    expect(page.locator("#queueCount")).to_have_text("20")
    def activate(node):
        if touch:
            node.tap()
        else:
            node.focus();page.keyboard.press("Enter")
    def select(ticket):
        if page.locator("#queueBody").get_attribute("data-collapsed") == "true":
            page.locator("#queueToggle").click()
        activate(page.locator(f'[data-ticket-id="{ticket}"]'))
        expect(page.locator("#ticketId")).to_have_text(ticket)
    select("HD-2401")
    page.locator("#analyze").click()
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    activate(page.locator("#planExplanation summary"))
    page.get_by_role("checkbox",name="Step 1 done").check()
    activate(page.get_by_role("button",name="Show step 1 details"))
    activate(page.get_by_role("button",name="Open guide KB-101").first)
    expect(page.locator("#return-KB-101")).to_be_visible()
    select("HD-2402")
    page.locator("#analyze").click()
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    assert page.locator("#planExplanation").get_attribute("open") is None
    select("HD-2401")
    assert page.locator("#planExplanation").get_attribute("open") is not None
    assert page.locator("#source-KB-101").get_attribute("open") is not None
    expect(page.locator("#return-KB-101")).to_be_hidden()
    expect(page.locator("#step-instructions-1")).to_be_visible()
    expect(page.get_by_role("checkbox",name="Step 1 done")).to_be_checked()
    expect(page.locator("#copyReply")).to_be_disabled()
    activate(page.locator("#planExplanation summary"))
    activate(page.locator("#source-KB-101 summary"))
    activate(page.get_by_role("button",name="Hide step 1 details"))
    select("HD-2402");select("HD-2401")
    assert page.locator("#planExplanation").get_attribute("open") is None
    assert page.locator("#source-KB-101").get_attribute("open") is None
    expect(page.locator("#step-instructions-1")).to_be_hidden()
    # Replacing the plan, even with the same guide, starts fresh.
    activate(page.locator("#planExplanation summary"))
    activate(page.get_by_role("button",name="Show step 1 details"))
    activate(page.get_by_role("button",name="Open guide KB-101").first)
    page.locator("#analyze").click()
    expect(page.locator("#replacePlanDialog")).to_be_visible()
    page.locator("#confirmReplacePlan").click()
    expect(page.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
    assert page.locator("#planExplanation").get_attribute("open") is None
    assert page.locator("#source-KB-101").get_attribute("open") is None
    expect(page.locator("#return-KB-101")).to_be_hidden()
    expect(page.get_by_role("checkbox",name="Step 1 done")).not_to_be_checked()
    expect(page.locator("#step-instructions-1")).to_be_visible()
    expect(page.locator("#copyReply")).to_be_disabled()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def main():
    server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    url=f"http://127.0.0.1:{server.server_port}"
    report=ROOT/"docs"
    errors=[]
    try:
        with sync_playwright() as p:
            executable=os.getenv("CHROMIUM_EXECUTABLE","")
            browser=p.chromium.launch(executable_path=executable if executable and Path(executable).exists() else None,headless=True,args=["--no-sandbox"])
            context=browser.new_context(viewport={"width":1440,"height":1060},permissions=["clipboard-read","clipboard-write"],accept_downloads=True)
            page=context.new_page()
            page.on("pageerror", lambda error:errors.append(str(error)))
            page.goto(url);expect(page.get_by_text("HD-2401",exact=True).first).to_be_visible()
            icon_bytes=(ROOT/"web"/"icon.svg").read_bytes()
            assert b"#f8fafc" in icon_bytes and b"#39ecc3" in icon_bytes
            assert page.request.get(url+"/icon.svg").body()==icon_bytes
            expect(page.locator('link[rel="icon"]')).to_have_attribute("href","/icon.svg")
            for selector in (".brand .mark",".empty-logo"):
                mark=page.locator(selector)
                expect(mark).to_be_visible()
                assert "/icon.svg" in mark.evaluate("el => getComputedStyle(el).backgroundImage")
            page.get_by_role("link",name="Relay workspace").focus()
            expect(page.get_by_role("link",name="Relay workspace")).to_be_focused()
            page.keyboard.press("Enter")
            expect(page).to_have_url(re.compile(r"#workspace$"))

            expect(page.locator("#queueCount")).to_have_text("20")
            unplanned=page.locator('[data-filter="unplanned"]')
            expect(page.locator("#unplannedCount")).to_have_text("20")
            unplanned.focus();page.keyboard.press("Enter")
            expect(unplanned).to_have_attribute("aria-pressed","true")
            expect(page.locator("#tickets .ticket")).to_have_count(20)
            page.locator("#search").fill("Alex internet")
            expect(page.locator("#tickets .ticket")).to_have_count(1)
            expect(page.locator("#tickets .ticket").first).to_contain_text("HD-2401")
            page.locator("#search").fill("")
            page.locator('[data-filter="all"]').click()
            # Tabbing from a selected ticket still works after the queue rerenders.
            last_ticket=page.locator("#tickets .ticket").last
            last_ticket.focus()
            before=page.locator("#tickets").evaluate("el => el.scrollTop")
            assert before>0
            page.keyboard.press("Enter")
            expect(last_ticket).to_be_focused()
            assert page.locator("#tickets").evaluate("el => el.scrollTop")==before
            page.locator("#search").fill("Wi-Fi")
            assert page.locator("#tickets").evaluate("el => el.scrollTop")==0
            page.locator("#search").fill("")
            page.get_by_role("button",name="HD-2401",exact=False).click()
            pending=page.locator('[data-filter="pending"]')
            pending.focus();page.keyboard.press("Enter")
            expect(pending).to_have_attribute("aria-pressed","true")
            expect(page.locator("#reviewPendingCount")).to_have_text("0")
            expect(page.locator("#tickets")).to_contain_text("No plans need review")
            page.get_by_role("button",name="Get a",exact=False).click()
            expect(page.get_by_text("Do these in order",exact=True)).to_be_visible()
            expect(page.locator("#result")).to_contain_text("KB-101")
            expect(page.locator("#reviewPendingCount")).to_have_text("1")
            expect(page.locator("#unplannedCount")).to_have_text("19")
            expect(page.locator("#tickets .ticket")).to_have_count(1)
            expect(page.get_by_role("button",name="Copy reply",include_hidden=True)).to_be_disabled()
            expect(page.locator("#copyReply")).to_be_hidden()
            question_cite=page.get_by_role("button",name="Guide for this question KB-101")
            source=page.locator("#source-KB-101")
            return_button=page.locator("#return-KB-101")
            expect(return_button).to_be_hidden()
            question_cite.focus()
            page.keyboard.press("Enter")
            expect(source.locator("summary")).to_be_focused()
            expect(return_button).to_have_text("Back to question")
            return_button.focus()
            page.keyboard.press("Enter")
            expect(question_cite).to_be_focused()
            expect(return_button).to_be_hidden()
            cites=page.get_by_role("button",name="Open guide KB-101",exact=True)
            cites.nth(1).click()
            expect(return_button).to_have_text("Back to step 2")
            return_button.click()
            expect(cites.nth(1)).to_be_focused()
            expect(return_button).to_be_hidden()
            expect(page.locator("#copyReply")).to_be_disabled()
            step=page.get_by_role("checkbox",name="Step 1 done")
            details=page.locator("#step-instructions-1")
            expect(details).to_be_visible()
            expect(page.locator("#nextStep")).to_be_hidden()
            step.focus();page.keyboard.press("Space")
            expect(details).to_be_hidden()
            toggle=page.get_by_role("button",name="Show step 1 details")
            expect(toggle).to_have_attribute("aria-expanded","false")
            expect(page.locator("#step-instructions-2")).to_be_visible()
            next_step=page.locator("#nextStep")
            expect(next_step).to_be_visible()
            expect(page.locator("#tickets .ticket").first).to_contain_text("To review · 1/4")
            next_step.focus();page.keyboard.press("Enter")
            expect(page.get_by_role("checkbox",name="Step 2 done")).to_be_focused()
            expect(page.get_by_role("checkbox",name="Step 2 done")).not_to_be_checked()
            expect(page.locator("#stepProgress")).to_have_text("1 of 4 done")
            expect(page.get_by_role("button",name="Copy reply",include_hidden=True)).to_be_disabled()
            expect(page.locator("#copyReply")).to_be_hidden()
            toggle.focus();page.keyboard.press("Enter")
            expect(details).to_be_visible()
            expect(page.get_by_role("button",name="Hide step 1 details")).to_have_attribute("aria-expanded","true")
            step.uncheck();expect(details).to_be_visible()
            expect(next_step).to_be_hidden()
            expect(page.locator('[aria-controls="step-instructions-1"]')).to_be_hidden()
            page.get_by_role("button",name="Open guide KB-101").first.click()
            expect(page.locator("#source-KB-101")).to_have_attribute("open","")
            page.locator("#source-KB-101 summary").click()
            page.get_by_role("checkbox",name="I read this reply",exact=False).check()
            page.get_by_role("button",name="Approve it").click()
            expect(page.locator("#analysisStatus")).to_have_text("REVIEWED")
            expect(page.locator("#reviewCount")).to_have_text("1")
            expect(page.locator("#reviewPendingCount")).to_have_text("0")
            expect(page.locator("#tickets")).to_contain_text("No plans need review")
            page.get_by_role("button",name="Copy reply").click()
            expect(page.locator("#reviewStatus")).to_contain_text("copied")
            with page.expect_download() as download:
                page.get_by_role("button",name="Save as JSON").click()
            file=download.value.path()
            exported=json.loads(Path(file).read_text())
            assert exported["ticket_id"]=="HD-2401" and exported["external_action_taken"] is False
            page.locator("#draft").fill("Edited after review")
            expect(page.get_by_role("button",name="Copy reply",include_hidden=True)).to_be_disabled()
            expect(page.locator("#copyReply")).to_be_hidden()
            expect(page.locator("#reviewCount")).to_have_text("0")
            expect(page.locator("#reviewPendingCount")).to_have_text("1")
            expect(page.locator("#tickets .ticket")).to_have_count(1)
            page.get_by_role("button",name="Urgent",exact=True).click()
            expect(page.locator("#tickets .ticket")).to_have_count(3)
            page.get_by_role("button",name="HD-2402",exact=False).click()
            page.get_by_role("button",name="Get a",exact=False).click()
            expect(page.locator("#result")).to_contain_text("Possible security incident")
            expect(page.locator("#result")).to_contain_text("KB-103")
            page.get_by_role("button",name="All",exact=True).click()
            page.get_by_role("button",name="HD-2401",exact=False).click()
            page.get_by_role("button",name="Get a",exact=False).focus()
            page.keyboard.press("Control+Enter")
            expect(page.locator("#replacePlanDialog")).to_be_visible()
            expect(page.locator("#keepPlan")).to_be_focused()
            page.keyboard.press("Escape")
            expect(page.locator("#replacePlanDialog")).to_be_hidden()
            expect(page.locator("#draft")).to_have_value("Edited after review")
            page.get_by_role("button",name="Get a",exact=False).click()
            page.get_by_role("button",name="Replace plan",exact=True).click()
            expect(page.locator("#result")).to_contain_text("KB-101")
            expect(page.locator("#draft")).not_to_have_value("Edited after review")
            page.screenshot(path=str(report/"relay-desktop.png"),full_page=True)
            page.get_by_role("checkbox",name="Step 1 done").check()
            page.get_by_role("button",name="Guides",exact=False).click()
            expect(page.get_by_role("dialog")).to_be_visible()
            expect(page.locator("#kbArticles .dialog-article")).to_have_count(21)
            # A modal shortcut must not silently replace the background plan.
            page.locator("#kbSearch").fill("KB-120")
            page.keyboard.press("Control+Enter")
            expect(page.locator("#result")).to_contain_text("KB-101")
            expect(page.locator("#kbDialog")).to_be_visible()
            article=page.locator("#kbArticles .dialog-article")
            article.locator("summary").focus();page.keyboard.press("Enter")
            article.get_by_role("button",name="Use guide (new plan)").focus();page.keyboard.press("Enter")
            expect(page.locator("#kbDialog")).to_be_hidden()
            expect(page.locator("#replacePlanDialog")).to_be_visible()
            expect(page.locator("#result")).to_contain_text("KB-101")
            page.get_by_role("button",name="Replace plan",exact=True).click()
            expect(page.locator("#result")).to_contain_text("KB-120")
            expect(page.locator("#planHeading")).to_be_focused()
            expect(page.get_by_role("button",name="Copy reply",include_hidden=True)).to_be_disabled()
            expect(page.locator("#copyReply")).to_be_hidden()
            page.get_by_role("button",name="Save / open",exact=True).click()
            snapshot={"format":"relay-workspace","version":1,"cases":[{"original_id":"HD-C90","title":"Imported VPN request","description":"VPN connected but internal site fails","urgency":"normal","notes":"Fictional note","draft":"Imported reply","reviewed":True,"analysis":{"fake":True}}]}
            page.locator("#workspaceFile").set_input_files({"name":"workspace.json","mimeType":"application/json","buffer":json.dumps(snapshot).encode()})
            expect(page.locator("#workspaceStatus")).to_contain_text("1 ticket added")
            page.get_by_role("button",name="Close workspace").click()
            expect(page.locator("#analysisStatus")).to_have_text("READY")
            imported_id=page.locator("#ticketId").inner_text()
            unplanned.click()
            expect(page.locator("#tickets")).to_contain_text(imported_id)
            page.get_by_role("button",name="Get a",exact=False).click()
            expect(page.locator("#tickets")).not_to_contain_text(imported_id)
            expect(page.locator("#draft")).to_have_value("Imported reply")
            expect(page.get_by_role("button",name="Copy reply",include_hidden=True)).to_be_disabled()
            expect(page.locator("#copyReply")).to_be_hidden()
            imported_id=page.locator("#ticketId").inner_text()
            page.locator("#removeTicket").click()
            expect(page.locator("#cancelRemove")).to_be_focused()
            page.keyboard.press("Escape")
            expect(page.locator("#draft")).to_have_value("Imported reply")
            page.locator("#removeTicket").click()
            page.locator("#confirmRemove").click()
            expect(page.locator("#ticketHeading")).to_be_focused()
            expect(page.locator("#removeDialog")).to_be_hidden()
            expect(page.locator("#tickets")).not_to_contain_text(imported_id)
            expect(page.locator("#removeTicket")).to_have_text("Reset sample")
            expect(page.locator("#ticketId")).to_have_text("HD-2401")
            page.get_by_role("button",name="All",exact=True).click()

            page.get_by_role("button",name="New custom ticket").click()
            expect(page.locator("#description")).to_have_value("")
            page.get_by_role("button",name="Get a",exact=False).click()
            expect(page.get_by_role("alert")).to_contain_text("Describe the problem first")
            page.locator("#title").fill("Unknown")
            page.locator("#description").fill("Something weird occurred on a Tuesday.")
            page.get_by_role("button",name="Get a",exact=False).click()
            expect(page.locator("#result")).to_contain_text("Need more info")
            page.locator("#description").fill("VPN connects but internal site will not load")
            page.locator(".engine-settings summary").click()
            page.locator("#mode").select_option("ollama")
            page.get_by_role("button",name="Get a",exact=False).click()
            expect(page.locator("#result")).to_contain_text("Local model unavailable",timeout=60000)
            # The local API fallback warning must survive in the handoff note.
            warning = page.locator("#result .warning").filter(has_text="Local model unavailable").inner_text()
            assert "Watch out:\n- " + warning in page.locator("#handoffText").input_value()
            expect(page.locator(".result-top")).not_to_contain_text("Local AI")
            page.locator("#mode").select_option("offline")
            page.set_viewport_size({"width":390,"height":844})
            page.emulate_media(reduced_motion="reduce")
            mark=page.locator(".brand .mark")
            expect(mark).to_be_visible()
            bounds=mark.bounding_box()
            assert bounds and bounds["width"]>=30 and bounds["height"]>=30
            assert bounds["x"]>=0 and bounds["x"]+bounds["width"]<=390

            expect(page.get_by_role("button",name="Tools",exact=True)).to_be_visible()
            expect(page.get_by_role("button",name="Save / open",exact=True)).not_to_be_visible()
            page.get_by_role("button",name="Tools",exact=True).click()
            expect(page.get_by_role("button",name="Save / open",exact=True)).to_be_visible()
            page.get_by_role("button",name="Tools",exact=True).click()
            if page.locator("#queueToggle").get_attribute("aria-expanded")=="false":page.locator("#queueToggle").click()
            page.get_by_role("button",name="HD-2401",exact=False).click()
            expect(page.locator("#planHeading")).to_be_focused()
            expect(page.locator("#planHeading")).to_be_in_viewport()
            expect(page.locator("#result")).to_contain_text("KB-101")
            expect(page.locator("#queueToggle")).to_have_attribute("aria-expanded","false")
            page.get_by_role("button",name="Ticket details",exact=True).click()
            expect(page.locator("#ticketHeading")).to_be_focused()
            expect(page.locator("#ticketHeading")).to_be_in_viewport()
            page.locator("#queueToggle").click()
            page.get_by_role("button",name="HD-2403",exact=False).click()
            expect(page.locator("#ticketHeading")).to_be_focused()
            expect(page.locator("#analysisStatus")).to_have_text("READY")
            page.locator("#queueToggle").click()
            page.get_by_role("button",name="HD-2401",exact=False).click()
            expect(page.locator("#planHeading")).to_be_focused()
            expect(page.locator("#result")).to_contain_text("KB-101")
            if page.locator("#queueToggle").get_attribute("aria-expanded")=="false":page.locator("#queueToggle").click()
            page.locator('[data-filter="pending"]').click()
            expect(page.locator('[data-filter="pending"]')).to_have_attribute("aria-pressed","true")
            expect(page.locator("#tickets .ticket").first).to_be_visible()
            phone_step=page.get_by_role("checkbox",name="Step 1 done")
            phone_step.check();expect(page.locator("#step-instructions-1")).to_be_hidden()
            phone_toggle=page.get_by_role("button",name="Show step 1 details")
            phone_toggle.click();expect(page.locator("#step-instructions-1")).to_be_visible()
            page.locator("#nextStep").click()
            expect(page.get_by_role("checkbox",name="Step 2 done")).to_be_focused()
            expect(page.get_by_role("checkbox",name="Step 2 done")).to_be_in_viewport()
            expect(page.locator("#stepProgress")).to_have_text("1 of 4 done")
            page.locator("#analyze").click()
            expect(page.locator("#replacePlanDialog")).to_be_visible()
            expect(page.locator("#keepPlan")).to_be_focused()
            page.locator("#keepPlan").click()
            expect(page.locator("#stepProgress")).to_have_text("1 of 4 done")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),"Mobile horizontal overflow"
            page.screenshot(path=str(report/"relay-mobile.png"),full_page=True)
            # Independent browser-only entrypoint: no local API or model required.
            preview=context.new_page()
            preview.on("pageerror",lambda error:errors.append(str(error)))
            preview.goto((report/"Relay-Interactive-Demo.html").resolve().as_uri())
            embedded_icon="data:image/svg+xml;base64,"+base64.b64encode(icon_bytes).decode("ascii")
            expect(preview.locator('link[rel="icon"]')).to_have_attribute("href",embedded_icon)
            for selector in (".brand .mark",".empty-logo"):
                mark=preview.locator(selector)
                expect(mark).to_be_visible()
                assert embedded_icon in mark.evaluate("el => getComputedStyle(el).backgroundImage")

            expect(preview.locator("#queueCount")).to_have_text("20")
            preview.get_by_role("button",name="New custom ticket").click()
            preview.locator("#title").fill("Custom printer")
            preview.locator("#description").fill("Printer paper jam and print queue stuck")
            preview.get_by_role("button",name="Get a",exact=False).click()
            expect(preview.locator("#result")).to_contain_text("KB-106")
            preview.get_by_role("button",name="Step 3 fixed it").click()
            expect(preview.locator("#outcome strong")).to_have_text("Fixed in step 3")
            expect(preview.locator("#nextStep")).to_be_hidden()
            preview.get_by_role("button",name="Write the closing reply").click()
            expect(preview.locator("#draft")).to_have_value(re.compile("canceling a stuck print job"))
            draft=preview.locator("#draft")
            draft.fill("Fictional customer-specific reply")
            preview.locator("#reviewCheck").check()
            preview.locator("#markReview").click()
            closing=preview.get_by_role("button",name="Write the closing reply")
            closing.click()
            expect(preview.locator("#replaceReplyDialog")).to_be_visible()
            expect(preview.locator("#keepReply")).to_be_focused()
            preview.keyboard.press("Escape")
            expect(preview.locator("#replaceReplyDialog")).to_be_hidden()
            expect(closing).to_be_focused()
            expect(draft).to_have_value("Fictional customer-specific reply")
            expect(preview.locator("#copyReply")).to_be_enabled()
            closing.click()
            preview.locator("#confirmReplaceReply").click()
            expect(draft).to_have_value(re.compile("canceling a stuck print job"))
            expect(draft).to_be_focused()
            expect(preview.locator("#copyReply")).to_be_disabled()
            expect(preview.locator("#exportJson")).to_be_disabled()
            expect(preview.locator("#exportMd")).to_be_disabled()
            preview.get_by_role("button",name="New custom ticket").click()
            preview.locator("#description").fill("Unexpected MFA approval push I did not request")
            preview.get_by_role("button",name="Guides",exact=False).click()
            preview.locator("#kbSearch").fill("KB-106")
            preview.locator("#kbArticles summary").click()
            preview.get_by_role("button",name="Use this guide",exact=True).click()
            expect(preview.locator("#result")).to_contain_text("Possible security incident")
            expect(preview.locator("#result")).to_contain_text("KB-103")
            expect(preview.get_by_role("button",name="Copy reply",include_hidden=True)).to_be_disabled()
            expect(preview.locator("#copyReply")).to_be_hidden()
            # Everyday, explicitly unrequested sign-in approvals take priority over a chosen guide.
            preview.get_by_role("button",name="New custom ticket").click()
            preview.locator("#description").fill("Several authentication requests came through and none were mine")
            preview.get_by_role("button",name="Guides",exact=False).click()
            expect(preview.locator("#kbSearch")).to_have_value("KB-106")
            expect(preview.locator("#kbArticles .dialog-article")).to_have_attribute("open", "")
            preview.get_by_role("button",name="Use this guide",exact=True).click()
            expect(preview.locator("#result")).to_contain_text("Possible security incident")
            expect(preview.locator("#result")).to_contain_text("Security / human review")
            expect(preview.locator("#result")).to_contain_text("KB-103")
            expect(preview.locator("#draft")).to_have_value(re.compile("deny any sign-in"))
            expect(preview.locator("#copyReply")).to_be_disabled()
            expect(preview.locator("#exportJson")).to_be_disabled()
            expect(preview.locator("#guidePicker")).to_have_count(0)
            preview.get_by_role("button",name="New custom ticket").click()
            preview.locator("#description").fill("I tried to log in but the approval request did not show up")
            preview.get_by_role("button",name="Get a",exact=False).click()
            expect(preview.locator("#result")).not_to_contain_text("Possible security incident")
            expect(preview.locator("#result")).to_contain_text("KB-103")
            expect(preview.locator("#copyReply")).to_be_disabled()
            preview.get_by_role("button",name="New custom ticket").click()
            preview.locator("#description").fill("My authenticator keeps asking me to confirm a login")
            preview.get_by_role("button",name="Get a",exact=False).click()
            expect(preview.locator("#result")).to_contain_text("KB-103")
            expect(preview.locator("#result")).to_contain_text("Did you start these sign-ins yourself?")
            expect(preview.locator("#result")).not_to_contain_text("Possible security incident")
            expect(preview.locator("#draft")).to_have_value(re.compile("don't approve a sign-in you didn't start"))
            expect(preview.locator("#copyReply")).to_be_disabled()
            preview.get_by_role("button",name="Test results",exact=True).click()
            expect(preview.locator("#evalMetrics")).to_contain_text("52/52")
            preview.locator("#evalFailed").check()
            expect(preview.locator("#evalCases")).to_contain_text("No issues")
            # Review navigation on the offline preview uses urgent pending plans first.
            preview.reload()
            expect(preview.locator("#queueCount")).to_have_text("20")
            for ticket in ("HD-2403", "HD-2402", "HD-2401"):
                preview.locator(f'[data-ticket-id="{ticket}"]').click()
                preview.locator("#analyze").click()
                expect(preview.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
            preview.locator('[data-filter="pending"]').focus()
            preview.keyboard.press("Enter")
            assert preview.locator("#tickets .ticket").evaluate_all("rows => rows.map(row => row.dataset.ticketId)") == ["HD-2402","HD-2401","HD-2403"]
            expect(preview.locator("#ticketId")).to_have_text("HD-2401")
            expect(preview.locator("#nextReview")).to_be_hidden()
            preview.locator("#reviewCheck").check()
            preview.locator("#markReview").click()
            expect(preview.locator("#nextReview")).to_be_visible()
            preview.locator('[data-filter="all"]').click()
            preview.locator("#search").fill("Wi-Fi")
            preview.locator("#nextReview").focus()
            preview.keyboard.press("Enter")
            expect(preview.locator("#ticketId")).to_have_text("HD-2402")
            expect(preview.locator("#planHeading")).to_be_focused()
            expect(preview.locator("#search")).to_have_value("")
            expect(preview.locator('[data-filter="pending"]')).to_have_attribute("aria-pressed","true")
            expect(preview.locator("#copyReply")).to_be_disabled()
            expect(preview.locator("#exportJson")).to_be_disabled()
            preview.set_viewport_size({"width":390,"height":844})
            preview.emulate_media(reduced_motion="reduce")
            preview.locator("#reviewCheck").check()
            preview.locator("#markReview").click()
            preview.locator("#nextReview").click()
            expect(preview.locator("#ticketId")).to_have_text("HD-2403")
            expect(preview.locator("#planHeading")).to_be_in_viewport()
            expect(preview.locator("#planHeading")).to_be_focused()
            expect(preview.locator("#copyReply")).to_be_disabled()
            preview.locator("#reviewCheck").check()
            preview.locator("#markReview").click()
            expect(preview.locator("#nextReview")).to_be_hidden()
            expect(preview.locator("#reviewPendingCount")).to_have_text("0")
            # A plan that escalates normal input to urgent belongs in the urgent queue.
            preview.set_viewport_size({"width":1440,"height":1060})
            preview.reload()
            expect(preview.locator("#urgentCount")).to_have_text("3")
            def add_priority_case(text):
                preview.get_by_role("button",name="New custom ticket").click()
                preview.locator("#description").fill(text)
                expect(preview.locator("#urgency")).to_have_value("normal")
                preview.locator("#analyze").click()
                expect(preview.locator("#analysisStatus")).to_have_text("REVIEW NEEDED")
                return preview.locator("#ticketId").inner_text()
            risky=add_priority_case("Several authentication requests came through and none were mine")
            expect(preview.locator("#result")).to_contain_text("Possible security incident")
            expect(preview.locator("#urgentCount")).to_have_text("4")
            preview.locator('[data-filter="urgent"]').focus()
            preview.keyboard.press("Enter")
            expect(preview.locator(f'[data-ticket-id="{risky}"]')).to_contain_text("Urgent plan")
            expect(preview.locator("#urgency")).to_have_value("normal")
            ordinary=add_priority_case("Printer shows a paper jam")
            newer=add_priority_case("Laptop is slow")
            original=preview.locator("#tickets .ticket").evaluate_all("rows => rows.map(row => row.dataset.ticketId)")
            preview.locator('[data-filter="pending"]').click()
            assert preview.locator("#tickets .ticket").evaluate_all("rows => rows.map(row => row.dataset.ticketId)") == [risky,newer,ordinary]
            preview.locator("#search").fill("printer")
            expect(preview.locator("#tickets .ticket")).to_have_count(1)
            expect(preview.locator("#tickets .ticket").first).to_have_attribute("data-ticket-id",ordinary)
            preview.locator("#search").fill("")
            preview.locator('[data-filter="all"]').click()
            assert preview.locator("#tickets .ticket").evaluate_all("rows => rows.map(row => row.dataset.ticketId)") == original
            preview.locator('[data-filter="pending"]').click()
            preview.set_viewport_size({"width":390,"height":844})
            preview.emulate_media(reduced_motion="reduce")
            preview.locator("#reviewCheck").check()
            preview.locator("#markReview").click()
            preview.locator("#nextReview").click()
            expect(preview.locator("#ticketId")).to_have_text(risky)
            expect(preview.locator("#planHeading")).to_be_focused()
            expect(preview.locator("#urgency")).to_have_value("normal")
            expect(preview.locator("#copyReply")).to_be_disabled()
            expect(preview.locator("#exportJson")).to_be_disabled()
            preview.locator("#description").fill("Printer shows a paper jam")
            expect(preview.locator("#urgentCount")).to_have_text("3")
            preview.locator("#queueToggle").click()
            preview.locator('[data-filter="urgent"]').click()
            expect(preview.locator(f'[data-ticket-id="{risky}"]')).to_have_count(0)
            preview.locator('[data-filter="pending"]').click()
            expect(preview.locator(f'[data-ticket-id="{ordinary}"]')).to_have_count(1)
            assert preview.evaluate("document.documentElement.scrollWidth <= innerWidth")
            next_plan_flow(page)
            next_plan_flow(preview)
            scoped_review_flow(page)
            scoped_review_flow(preview)
            plan_reading_flow(page)
            plan_reading_flow(preview)
            from browser_report import exercise as report_flow
            for report_url, width, height in ((url,1440,1060),((ROOT.parent/"index.html").as_uri(),390,844)):
                for scenario in ('outcomes', 'exhausted', 'urgent', 'manual', 'clarify') + (('mock-model', 'mock-fallback', 'mock-safety', 'mock-ai-guide-only') if report_url.startswith('http:') else ()):
                    with browser.new_context(viewport={"width":width,"height":height},
                            reduced_motion="reduce", accept_downloads=True) as report_context:
                        report_flow(report_context.new_page(), report_url, False, scenario)
            from browser_guide_picker_resume import exercise as guide_picker_flow
            for picker_url in (url, (ROOT.parent/"index.html").as_uri()):
                for width, height, scheme in ((1440,1060,'light'),(320,720,'dark')):
                    with browser.new_context(viewport={"width":width,"height":height}, color_scheme=scheme,
                            reduced_motion="reduce", has_touch=width < 500, is_mobile=width < 500) as picker_context:
                        guide_picker_flow(picker_context.new_page(), picker_url, width < 500)
            from browser_handoff_queue import exercise as handoff_queue_flow
            for handoff_url, width, height in ((url,1440,1060),((ROOT.parent/"index.html").as_uri(),390,844)):
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500) as handoff_context:
                    handoff_queue_flow(handoff_context.new_page(), handoff_url, width < 500)
            from browser_need_info import exercise as need_info_flow
            for info_url in (url, (ROOT.parent/"index.html").as_uri()):
                for width, height, scheme in ((1440,1060,'light'),(320,720,'dark')):
                    with browser.new_context(viewport={"width":width,"height":height}, color_scheme=scheme,
                            reduced_motion="reduce", has_touch=width < 500, is_mobile=width < 500) as info_context:
                        need_info_flow(info_context.new_page(), info_url, width < 500)
            from browser_fixed_queue import exercise as fixed_queue_flow
            for fixed_url in (url, (ROOT.parent/"index.html").as_uri()):
                for width, height, scheme in ((1440,1060,'light'),(320,720,'dark')):
                    with browser.new_context(viewport={"width":width,"height":height}, color_scheme=scheme,
                            reduced_motion="reduce", has_touch=width < 500, is_mobile=width < 500) as fixed_context:
                        fixed_queue_flow(fixed_context.new_page(), fixed_url, width < 500)
            from browser_evaluation import exercise as evaluation_flow, exercise_local_model_scope, exercise_benchmark_link
            for eval_url, width, height in ((url,1440,1060),((ROOT.parent/"index.html").as_uri(),390,844)):
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500, accept_downloads=True) as eval_context:
                    evaluation_flow(eval_context.new_page(), eval_url)
                with browser.new_context(viewport={"width":width if width > 500 else 320,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500, accept_downloads=True) as link_context:
                    exercise_benchmark_link(link_context.new_page(), eval_url)
            with browser.new_context(viewport={'width':390,'height':844}, reduced_motion='reduce',
                    has_touch=True, is_mobile=True, accept_downloads=True) as scope_context:
                exercise_local_model_scope(scope_context.new_page(), url, True)
            from browser_notes_while_waiting import exercise as waiting_notes_flow
            for waiting_url, width, height in ((url,1440,1060),((ROOT.parent/"index.html").as_uri(),390,844)):
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500) as waiting_context:
                    waiting_notes_flow(waiting_context.new_page(), waiting_url, width < 500)
            from browser_queue_keyboard import exercise as queue_keyboard_flow
            for queue_url, width, height in ((url,1440,1060),((ROOT.parent/"index.html").as_uri(),390,844)):
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500) as queue_context:
                    queue_keyboard_flow(queue_context.new_page(), queue_url, width < 500)
            from browser_remove_filtered import exercise as remove_filtered_flow
            for remove_url, width, height in ((url,1440,1060),((ROOT.parent/"index.html").as_uri(),320,650)):
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500) as remove_context:
                    remove_filtered_flow(remove_context.new_page(), remove_url, width < 500)
            from browser_review_controls import exercise as review_controls_flow
            for review_url, width, height in ((url,1440,1060),((ROOT.parent/"index.html").as_uri(),390,844)):
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500, accept_downloads=True) as review_context:
                    review_controls_flow(review_context.new_page(), review_url, width < 500)
            from browser_tool_dialogs import exercise as tool_dialog_flow
            for tool_url, width, height in ((url,1440,1060),((ROOT.parent/"index.html").as_uri(),320,650)):
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500) as tool_context:
                    tool_dialog_flow(tool_context.new_page(), tool_url, width < 500)
            from browser_workspace_import import exercise as workspace_import_flow
            for workspace_url, width, height in ((url,1440,1060),((ROOT.parent/"index.html").as_uri(),320,844)):
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500) as workspace_context:
                    workspace_import_flow(workspace_context.new_page(), workspace_url, width < 500)
            from browser_certificate_guide import exercise as certificate_flow
            for cert_url, width, height in ((url,1440,1060),((ROOT.parent/"index.html").as_uri(),320,650)):
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500) as cert_context:
                    certificate_flow(cert_context.new_page(), cert_url, width < 500)
            from browser_model_refresh import exercise as model_refresh_flow
            for width, height in ((1440,1060),(390,844)):
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500) as model_context:
                    model_refresh_flow(model_context.new_page(), url, width < 500)
            from browser_multiline_safety import exercise as multiline_flow, exercise_mixed as mixed_flow
            for safety_url, width, height in ((url,1440,1060),((ROOT.parent/"index.html").as_uri(),320,650)):
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500, accept_downloads=True) as safety_context:
                    multiline_flow(safety_context.new_page(), safety_url, width < 500)
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500, accept_downloads=True) as mixed_context:
                    mixed_flow(mixed_context.new_page(), safety_url, width < 500)
            from browser_quoted_redaction import exercise as quoted_redaction_flow
            for redact_url, width, height in ((url,1440,1060),((ROOT.parent/"index.html").as_uri(),320,650)):
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500, accept_downloads=True) as redact_context:
                    quoted_redaction_flow(redact_context.new_page(), redact_url, width < 500)
            from browser_short_ticket import exercise as short_ticket_flow
            for short_url, width, height in ((url,1440,1060),((ROOT.parent/"index.html").as_uri(),320,650)):
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500, accept_downloads=True) as short_context:
                    short_ticket_flow(short_context.new_page(), short_url, width < 500)
            from browser_unsaved_work import exercise as unsaved_flow, exercise_unsaved_subset
            for work_url, width, height in ((url,1440,1060),((ROOT.parent/"index.html").as_uri(),320,650)):
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500, accept_downloads=True) as work_context:
                    unsaved_flow(work_context.new_page(), work_url, width < 500)
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500, accept_downloads=True) as work_context:
                    exercise_unsaved_subset(work_context.new_page(), work_url, width < 500)
            from browser_reviewed_reports import exercise as reviewed_reports_flow
            for reports_url, width, height in ((url,1440,1060),((ROOT.parent/"index.html").as_uri(),320,650)):
                with browser.new_context(viewport={"width":width,"height":height}, reduced_motion="reduce",
                        has_touch=width < 500, is_mobile=width < 500, accept_downloads=True) as reports_context:
                    reviewed_reports_flow(reports_context.new_page(), reports_url)
            assert not errors,errors
            browser.close()
            print("PASS UI: desktop, mobile, retrieval, citations, filtering, review gate, clipboard, export, model fallback, KB modal, no JS errors")
    finally:
        server.shutdown();server.server_close();thread.join()

if __name__=="__main__":main()
