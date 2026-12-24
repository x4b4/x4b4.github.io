"""Keep intentional drafts through corrections while requiring a fresh plan and review."""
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
    errors, outgoing = [], []
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.on('request', lambda req: outgoing.append(req.url)
            if req.url.startswith(('http://', 'https://')) and not req.url.startswith(url + '/') else None)

    def use(control):
        if touch:
            control.tap()
        else:
            control.focus()
            page.keyboard.press('Enter')

    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    analyze = page.locator('#analyze')
    use(analyze)
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    draft = page.locator('#draft')
    original = 'A fictional analyst follow-up.'
    draft.fill(original)
    page.locator('#reviewCheck').check()
    use(page.locator('#markReview'))
    expect(page.locator('#copyReply')).to_be_enabled()
    # Two edits in succession invalidate the old plan and approval immediately.
    page.locator('#title').fill('Unexpected sign-in approval')
    page.locator('#description').fill('I received an MFA approval request I never initiated')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(page.locator('#result')).to_contain_text('review your kept draft')
    expect(page.locator('#copyReply')).to_have_count(0)

    # A different ticket cannot receive this draft.
    toggle = page.locator('#queueToggle')
    def choose(id):
        if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
            use(toggle)
        use(page.locator(f'[data-ticket-id="{id}"]'))
        expect(page.locator('#ticketId')).to_have_text(id)

    choose('HD-2402')
    expect(page.locator('#result')).not_to_contain_text('kept draft')
    choose('HD-2401')
    expect(page.locator('#result')).to_contain_text('review your kept draft')
    use(analyze)
    expect(page.locator('#result')).to_contain_text('Hand this off')
    expect(draft).to_have_value(original)
    expect(page.locator('#reviewStatus')).to_contain_text('still fits the new plan')
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(page.locator('#exportJson')).to_be_disabled()
    expect(page.locator('#reviewCheck')).not_to_be_checked()
    assert page.locator('#stepProgress').inner_text().startswith('0 of ')
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')

    # An untouched suggestion is discarded rather than carried into a new plan.
    choose('HD-2406')
    use(analyze)
    previous = draft.input_value()
    page.locator('#title').fill('Unexpected sign-in approval')
    page.locator('#description').fill('I received an MFA approval request I never initiated')
    expect(page.locator('#result')).not_to_contain_text('kept draft')
    use(analyze)
    expect(page.locator('#result')).to_contain_text('Hand this off')
    assert draft.input_value() != previous
    expect(page.locator('#copyReply')).to_be_disabled()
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
                        for width, height in ((1440, 1060), (390, 844)):
                            with browser.new_context(viewport={'width': width, 'height': height},
                                reduced_motion='reduce', has_touch=width < 500, is_mobile=width < 500) as context:
                                exercise(context.new_page(), url, width < 500)
                finally:
                    browser.close()
                print('PASS', engine, 'local/public phone/desktop draft correction and review isolation')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
