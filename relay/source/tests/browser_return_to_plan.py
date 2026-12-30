"""Return from ticket details without replacing checked steps or approving a reply."""
import os
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import Handler


def exercise(page, url, width, touch):
    errors, plans = [], []
    page.on('pageerror', lambda exc: errors.append(str(exc)))
    page.on('request', lambda req: plans.append(req.url) if req.url.endswith('/api/analyze') else None)

    def use(control):
        if touch:
            control.tap()
        else:
            control.focus()
            page.keyboard.press('Enter')

    page.goto(url)
    view = page.locator('#returnToPlan')
    expect(view).to_be_hidden()
    use(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(page.locator('#copyReply')).to_be_disabled()
    page.get_by_role('checkbox', name='Step 1 done').check()
    page.locator('#draft').fill('Fictional edited reply')
    page.locator('#reviewCheck').check()
    use(page.locator('#markReview'))
    expect(page.locator('#copyReply')).to_be_enabled()
    count = len(plans)
    if width <= 1200:
        expect(view).to_be_visible()
        use(page.locator('#backToTicket'))
        expect(page.locator('#ticketHeading')).to_be_focused()
        use(view)
        expect(page.locator('#planHeading')).to_be_focused()
        expect(page.locator('#replacePlanDialog')).not_to_be_visible()
    else:
        expect(view).to_be_hidden()
    expect(page.locator('#draft')).to_have_value('Fictional edited reply')
    expect(page.get_by_role('checkbox', name='Step 1 done')).to_be_checked()
    expect(page.locator('#copyReply')).to_be_enabled()
    assert len(plans) == count
    page.locator('#title').fill('Corrected fictional title')
    expect(view).to_be_hidden()
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(page.locator('#copyReply')).to_have_count(0)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors


def main():
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as p:
            opts = {'headless': True, 'args': ['--no-sandbox']}
            if os.getenv('CHROMIUM_EXECUTABLE'):
                opts['executable_path'] = os.environ['CHROMIUM_EXECUTABLE']
            browser = p.chromium.launch(**opts)
            for url in (f'http://127.0.0.1:{server.server_port}', (ROOT.parent/'index.html').as_uri()):
                for width, touch in ((1440, False), (390, False), (320, True)):
                    with browser.new_context(viewport={'width': width, 'height': 844},
                        reduced_motion='reduce', has_touch=touch, is_mobile=touch) as ctx:
                        exercise(ctx.new_page(), url, width, touch)
            browser.close()
        print('PASS local and published desktop, keyboard and 320px touch return to plan')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
