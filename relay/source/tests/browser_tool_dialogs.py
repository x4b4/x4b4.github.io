"""Name resource dialogs and return focus to a usable control on dismissal."""
import os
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

    def open_tool(trigger):
        toggle = page.locator('#toolsToggle')
        if toggle.is_visible():
            expect(toggle).to_have_attribute('aria-expanded', 'false')
            activate(toggle)
        activate(page.locator('#' + trigger))

    page.goto(url)
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    page.evaluate('''() => {
      const original = window.fetch;
      window.fetch = (url, options) => url === '/api/analyze' ? new Promise(resolve => {
        window.finishPlan = async () => { window.fetch = original; resolve(await original(url, options)); };
      }) : original(url, options);
    }''')
    activate(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('ANALYZING')
    open_tool('kbButton')
    page.locator('#kbSearch').fill('KB-120')
    guide = page.locator('#kbArticles details')
    summary = guide.locator('summary')
    activate(summary); summary.focus()
    expect(guide).to_have_js_property('open', True)
    expect(guide.locator('button')).to_have_count(0)
    guide.evaluate('node => { window.guideBefore = node; }')
    page.evaluate('window.finishPlan()')
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(guide.get_by_role('button', name='Use guide (new plan)')).to_be_visible()
    assert guide.evaluate('node => node === window.guideBefore')
    expect(summary).to_be_focused()
    expect(guide).to_have_js_property('open', True)
    expect(page.locator('#kbSearch')).to_have_value('KB-120')
    # Reset the fixture for the existing independent dismissal checks.
    activate(summary)
    page.locator('#kbSearch').fill('')
    activate(page.locator('#closeKb'))
    activate(page.get_by_role('checkbox', name='Step 1 done'), 'Space')
    page.locator('#draft').fill('Fictional reviewed reply')
    activate(page.locator('#reviewCheck'), 'Space')
    activate(page.locator('#markReview'))
    expect(page.locator('#copyReply')).to_be_enabled()

    for trigger, close, name in (
        ('kbButton', 'closeKb', 'Guides'),
        ('evalButton', 'closeEval', 'Test results'),
        ('workspaceButton', 'closeWorkspace', 'Save or open your work'),
    ):
        for method in ('button', 'escape'):
            open_tool(trigger)
            dialog = page.get_by_role('dialog', name=name, exact=True)
            expect(dialog).to_be_visible()
            if trigger == 'evalButton':
                expect(page.locator('#evalMetrics')).to_contain_text('52/52')
            if touch:
                expect(page.locator('#toolsToggle')).to_have_attribute('aria-expanded', 'false')
            if method == 'button':
                activate(page.locator('#' + close))
            else:
                page.keyboard.press('Escape')
            expect(dialog).to_be_hidden()
            expect(page.locator('#toolsToggle' if touch else '#' + trigger)).to_be_focused()
            expect(page.locator('#ticketId')).to_have_text('HD-2401')
            expect(page.locator('#stepProgress')).to_have_text('1 of 4 done')
            expect(page.locator('#draft')).to_have_value('Fictional reviewed reply')
            expect(page.locator('#copyReply')).to_be_enabled()

    # Navigation actions are not dismissals: they retain their own focus path.
    open_tool('kbButton')
    page.locator('#kbSearch').fill('KB-120')
    activate(page.locator('#kbArticles summary'))
    activate(page.get_by_role('button', name='Use guide (new plan)'))
    expect(page.get_by_role('dialog', name='Use a different guide?')).to_be_visible()
    expect(page.locator('#keepPlan')).to_be_focused()
    activate(page.locator('#keepPlan'))
    expect(page.locator('#analyze')).to_be_focused()
    expect(page.locator('#copyReply')).to_be_enabled()
    expect(page.locator('#draft')).to_have_value('Fictional reviewed reply')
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
                print('PASS', engine, 'desktop/mobile, local/public, named dialogs, dismissal focus, plan isolation')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
