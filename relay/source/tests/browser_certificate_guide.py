"""Exercise the new certificate runbook from both actual Relay entrypoints."""
import os
import re
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import Handler


def exercise(page, url, touch=False):
    errors, outgoing = [], []
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.on('request', lambda req: outgoing.append(req.url)
            if req.url.startswith(('http://', 'https://')) and not req.url.startswith(url + '/') else None)

    def activate(node, key='Enter'):
        if touch:
            node.tap()
        else:
            node.focus()
            page.keyboard.press(key)

    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    activate(page.locator('#newTicket'))
    page.locator('#title').fill('Browser warning')
    page.locator('#description').fill('Chrome says your connection is not private on our fictional reports site')
    activate(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(page.locator('.plan-title')).to_have_text('Browser certificate warning')
    expect(page.locator('#result')).to_contain_text("Don't click through the warning")
    expect(page.locator('#result')).to_contain_text("don't change the clock to bypass a warning")
    expect(page.locator('#draft')).to_have_value("Thanks for reporting this. Please don't continue past the browser warning or enter a password. I'll check the known site address, date and time, and the error with you.")
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(page.get_by_role('button', name='Step 1 fixed it')).to_have_count(0)
    expect(page.get_by_role('button', name='Step 3 fixed it')).to_have_count(0)
    expect(page.get_by_role('button', name='Step 4 fixed it')).to_have_count(0)
    steps = page.locator('.steps > li')
    expect(steps).to_have_count(4)
    for i,title in enumerate(('Stop at the warning','Check the site address','Check the date and time','Record the error and pass it on')):
        expect(steps.nth(i).locator('.step-title')).to_contain_text(title)
        expect(steps.nth(i).get_by_role('button',name='Open guide KB-121')).to_be_visible()
    cite = page.get_by_role('button', name='Open guide KB-121').first
    activate(cite)
    back = page.get_by_role('button', name='Back to step 1')
    expect(back).to_be_visible()
    activate(back)
    expect(cite).to_be_focused()

    activate(page.get_by_role('checkbox', name='Step 1 done'), 'Space')
    activate(page.get_by_role('button', name='Step 2 fixed it'))
    expect(page.locator('#outcome strong')).to_have_text('Fixed in step 2')
    activate(page.get_by_role('button', name='Write the closing reply'))
    expect(page.locator('#draft')).to_have_value(re.compile('opening the intended site from its approved bookmark without a warning'))
    expect(page.locator('#copyReply')).to_be_disabled()
    activate(page.locator('#reviewCheck'), 'Space')
    activate(page.locator('#markReview'))
    expect(page.locator('#copyReply')).to_be_enabled()

    # A manually chosen certificate guide cannot bypass the existing
    # security routing when the warning followed a suspicious link.
    activate(page.locator('#newTicket'))
    page.locator('#description').fill('I clicked a suspicious email link and got a certificate warning')
    toggle = page.locator('#toolsToggle')
    if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
        activate(toggle)
    activate(page.locator('#kbButton'))
    expect(page.locator('#kbCount')).to_have_text('21')
    page.locator('#kbSearch').fill('KB-121 certificate')
    expect(page.locator('#kbArticles .dialog-article')).to_have_count(1)
    activate(page.locator('#kbArticles summary'))
    activate(page.get_by_role('button', name='Use this guide'))
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(page.locator('#result')).to_contain_text('Possible security incident')
    expect(page.locator('.plan-title')).to_have_text('Email or attachment suspected phishing')
    expect(page.locator('#copyReply')).to_be_disabled()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
    assert not outgoing, outgoing


def main():
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    urls = (f'http://127.0.0.1:{server.server_port}', (ROOT.parent/'index.html').as_uri())
    try:
        with sync_playwright() as p:
            for engine in sys.argv[1:] or ['chromium', 'webkit']:
                options = {'headless': True}
                if engine == 'chromium':
                    executable = os.getenv('CHROMIUM_EXECUTABLE')
                    if executable:
                        options['executable_path'] = executable
                    options['args'] = ['--no-sandbox']
                browser = getattr(p, engine).launch(**options)
                try:
                    for url in urls:
                        for width, height in ((1440, 1060), (320, 650)):
                            with browser.new_context(viewport={'width': width, 'height': height},
                                    reduced_motion='reduce', has_touch=width < 500,
                                    is_mobile=width < 500) as context:
                                exercise(context.new_page(), url, width < 500)
                finally:
                    browser.close()
                print('PASS', engine, 'desktop/mobile, local/public, certificate guide, review and safety routing')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
