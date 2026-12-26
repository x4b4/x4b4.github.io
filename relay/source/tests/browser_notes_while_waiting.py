"""Use notes during slow planning without restoring stale approval."""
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
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda req: outgoing.append(req.url)
            if req.url.startswith(('http://', 'https://')) and not req.url.startswith(url + '/') else None)

    def use(control, key='Enter'):
        if touch:
            control.tap()
        else:
            control.focus()
            page.keyboard.press(key)

    def choose(id):
        toggle = page.locator('#queueToggle')
        if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
            use(toggle)
        use(page.locator(f'[data-ticket-id="{id}"]'))
        expect(page.locator('#ticketId')).to_have_text(id)

    def approve():
        use(page.locator('#reviewCheck'), 'Space')
        use(page.locator('#markReview'))
        expect(page.locator('#analysisStatus')).to_have_text('REVIEWED')
        expect(page.locator('#copyReply')).to_be_enabled()

    def replace():
        use(page.locator('#analyze'))
        expect(page.locator('#replacePlanDialog')).to_be_visible()
        use(page.locator('#confirmReplacePlan'))
        expect(page.locator('#analysisStatus')).to_have_text('ANALYZING')
        expect(page.locator('#copyReply')).to_have_count(0)

    page.goto(url)
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    # A test double delays the real built-in result; no network/model is added.
    page.evaluate("""() => {
        const original = window.fetch;
        window.waitingPayloads = [];
        window.fetch = (url, options) => {
            if (url !== '/api/analyze') return original(url, options);
            window.waitingPayloads.push(options.body);
            return new Promise((resolve, reject) => {
                window.releaseWaiting = async (fail=false) => {
                    if (fail) reject(Error('Fictional service error'));
                    else resolve(await original(url, {...options, signal: undefined}));
                };
            });
        };
    }""")
    notes = page.locator('#analystNotes')
    summary = page.locator('.notes-details summary')
    use(summary)
    notes.fill('Fictional note before waiting')
    use(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('ANALYZING')
    expect(notes).to_be_visible()
    expect(notes).to_have_value('Fictional note before waiting')
    notes.fill('Fictional note during waiting')
    choose('HD-2402')
    expect(notes).to_have_value('')
    choose('HD-2401')
    expect(page.locator('#analysisStatus')).to_have_text('ANALYZING')
    expect(notes).to_be_visible()
    expect(notes).to_have_value('Fictional note during waiting')
    notes.focus()
    notes.evaluate('e => e.setSelectionRange(10, 14)')
    page.evaluate('window.releaseWaiting()')
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(notes).to_have_value('Fictional note during waiting')
    expect(notes).to_be_focused()
    assert notes.evaluate('e => [e.selectionStart, e.selectionEnd]') == [10,14]
    expect(page.locator('#handoffText')).to_have_value(re.compile('Fictional note during waiting'))
    expect(page.locator('#copyReply')).to_be_disabled()

    # A canceled replacement restores progress and text, but not approval for
    # a report whose note has since changed.
    use(page.get_by_role('checkbox', name='Step 1 done'), 'Space')
    page.locator('#draft').fill('Fictional prior reply')
    approve()
    replace()
    expect(notes).to_be_visible()
    notes.fill('Fictional new note on canceled replacement')
    use(page.locator('#cancelAnalysis'))
    page.evaluate('window.releaseWaiting()')
    expect(page.locator('#error')).to_contain_text('Previous plan kept.')
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(notes).to_have_value('Fictional new note on canceled replacement')
    expect(notes).to_be_visible()
    expect(page.locator('#handoffText')).to_have_value(re.compile('Fictional new note on canceled replacement'))
    expect(page.locator('#draft')).to_have_value('Fictional prior reply')
    expect(page.locator('#stepProgress')).to_have_text('1 of 4 done')
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(page.locator('#exportJson')).to_be_disabled()
    expect(page.locator('#exportMd')).to_be_disabled()
    expect(page.locator('#reviewCheck')).not_to_be_checked()

    # Failed replacement behaves the same; quiet wait with no edits is
    # separately covered by the existing browser_retry regression.
    approve()
    replace()
    notes.fill('Fictional new note on failed replacement')
    notes.focus()
    notes.evaluate('e => e.setSelectionRange(10, 13)')
    page.evaluate('window.releaseWaiting(true)')
    expect(page.locator('#error')).to_contain_text('Previous plan kept.')
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(notes).to_have_value('Fictional new note on failed replacement')
    expect(notes).to_be_focused()
    assert notes.evaluate('e => [e.selectionStart, e.selectionEnd]') == [10,13]
    page.keyboard.type('changed')
    expect(notes).to_have_value('Fictional changed note on failed replacement')
    expect(page.locator('#handoffText')).to_have_value(re.compile('Fictional changed note on failed replacement'))
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(page.locator('#exportJson')).to_be_disabled()
    expect(page.locator('#stepProgress')).to_have_text('1 of 4 done')

    # A first plan failure also leaves notes focused; the alert is still visible.
    choose('HD-2402')
    use(page.locator('.notes-details summary'))
    notes.fill('Fictional first attempt note')
    use(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('ANALYZING')
    notes.focus()
    notes.evaluate('e => e.setSelectionRange(10, 15)')
    page.evaluate('window.releaseWaiting(true)')
    expect(page.locator('#error')).to_have_text('Fictional service error')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(notes).to_have_value('Fictional first attempt note')
    expect(notes).to_be_focused()
    assert notes.evaluate('e => [e.selectionStart, e.selectionEnd]') == [10,15]
    expect(page.locator('#copyReply')).to_have_count(0)
    assert all('Fictional note' not in payload and 'Fictional new note' not in payload and 'Fictional first attempt note' not in payload
               for payload in page.evaluate('window.waitingPayloads'))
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
                opts = {'headless': True}
                if engine == 'chromium':
                    if os.getenv('CHROMIUM_EXECUTABLE'):
                        opts['executable_path'] = os.environ['CHROMIUM_EXECUTABLE']
                    opts['args'] = ['--no-sandbox']
                browser = getattr(p, engine).launch(**opts)
                try:
                    for url in urls:
                        for width, height in ((1440, 1060), (390, 844)):
                            with browser.new_context(viewport={'width':width,'height':height},
                                reduced_motion='reduce', has_touch=width < 500, is_mobile=width < 500) as context:
                                exercise(context.new_page(), url, width < 500)
                finally:
                    browser.close()
                print('PASS', engine, 'local/public phone/desktop notes while waiting, focus, privacy and review isolation')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
