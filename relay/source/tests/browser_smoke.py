"""Optional Chromium/Playwright UI smoke test, no external network; python tests/browser_smoke.py."""
import base64, json, os, re, sys, threading
from pathlib import Path
from http.server import ThreadingHTTPServer
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from server import Handler
from playwright.sync_api import sync_playwright,expect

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
            assert page.url.endswith("#workspace")

            expect(page.locator("#queueCount")).to_have_text("20")
            page.get_by_role("button",name="Get a",exact=False).click()
            expect(page.get_by_text("Do these in order",exact=True)).to_be_visible()
            expect(page.locator("#result")).to_contain_text("KB-101")
            expect(page.get_by_role("button",name="Copy reply")).to_be_disabled()
            page.get_by_role("button",name="Open guide KB-101").first.click()
            expect(page.locator("#source-KB-101")).to_have_attribute("open","")
            page.locator("#source-KB-101 summary").click()
            page.get_by_role("checkbox",name="I read this reply",exact=False).check()
            page.get_by_role("button",name="Approve it").click()
            expect(page.locator("#analysisStatus")).to_have_text("REVIEWED")
            expect(page.locator("#reviewCount")).to_have_text("1")
            page.get_by_role("button",name="Copy reply").click()
            expect(page.locator("#reviewStatus")).to_contain_text("copied")
            with page.expect_download() as download:
                page.get_by_role("button",name="Save as JSON").click()
            file=download.value.path()
            exported=json.loads(Path(file).read_text())
            assert exported["ticket_id"]=="HD-2401" and exported["external_action_taken"] is False
            page.locator("#draft").fill("Edited after review")
            expect(page.get_by_role("button",name="Copy reply")).to_be_disabled()
            expect(page.locator("#reviewCount")).to_have_text("0")
            page.get_by_role("button",name="Urgent",exact=True).click()
            expect(page.locator("#tickets .ticket")).to_have_count(3)
            page.get_by_role("button",name="HD-2402",exact=False).click()
            page.get_by_role("button",name="Get a",exact=False).click()
            expect(page.locator("#result")).to_contain_text("Possible security incident")
            expect(page.locator("#result")).to_contain_text("KB-103")
            page.get_by_role("button",name="All",exact=True).click()
            page.get_by_role("button",name="HD-2401",exact=False).click()
            page.get_by_role("button",name="Get a",exact=False).click()
            expect(page.locator("#result")).to_contain_text("KB-101")
            page.screenshot(path=str(report/"relay-desktop.png"),full_page=True)
            page.get_by_role("button",name="Guides",exact=False).click()
            expect(page.get_by_role("dialog")).to_be_visible()
            expect(page.locator("#kbArticles .dialog-article")).to_have_count(20)
            page.get_by_role("button",name="Close knowledge base").click()
            page.get_by_role("button",name="Save / open",exact=True).click()
            snapshot={"format":"relay-workspace","version":1,"cases":[{"original_id":"HD-C90","title":"Imported VPN request","description":"VPN connected but internal site fails","urgency":"normal","notes":"Fictional note","draft":"Imported reply","reviewed":True,"analysis":{"fake":True}}]}
            page.locator("#workspaceFile").set_input_files({"name":"workspace.json","mimeType":"application/json","buffer":json.dumps(snapshot).encode()})
            expect(page.locator("#workspaceStatus")).to_contain_text("1 ticket added")
            page.get_by_role("button",name="Close workspace").click()
            expect(page.locator("#analysisStatus")).to_have_text("READY")
            page.get_by_role("button",name="Get a",exact=False).click()
            expect(page.locator("#draft")).to_have_value("Imported reply")
            expect(page.get_by_role("button",name="Copy reply")).to_be_disabled()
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
            page.get_by_role("button",name="Get a",exact=False).click()
            expect(page.locator("#result")).to_contain_text("KB-101")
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
            expect(preview.locator("#outcome")).to_contain_text("you fixed it")
            preview.get_by_role("button",name="Write the closing reply").click()
            expect(preview.locator("#draft")).to_have_value(re.compile("canceling a stuck print job"))
            preview.get_by_role("button",name="Test results",exact=True).click()
            expect(preview.locator("#evalMetrics")).to_contain_text("52/52")
            preview.locator("#evalFailed").check()
            expect(preview.locator("#evalCases")).to_contain_text("No issues")
            assert not errors,errors
            browser.close()
            print("PASS UI: desktop, mobile, retrieval, citations, filtering, review gate, clipboard, export, model fallback, KB modal, no JS errors")
    finally:
        server.shutdown();server.server_close();thread.join()

if __name__=="__main__":main()
