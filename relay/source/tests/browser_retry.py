"""Exercise plan replacement recovery in both real browsers and app entry points."""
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
    page.on('request', lambda req: outgoing.append(req.url)
            if req.url.startswith(('http://', 'https://')) and not req.url.startswith(url + '/') else None)
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(url)
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    page.locator('#analyze').click()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    page.get_by_role('checkbox', name='Step 1 done').check()
    page.locator('#draft').fill('Fictional edited draft')
    page.locator('.notes-details summary').click()
    page.locator('#analystNotes').fill('Fictional note')
    page.locator('#reviewCheck').check()
    page.locator('#markReview').click()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEWED')

    # A harmless test double represents a connection failure, then a stalled
    # request that can return late even after an attempted abort.
    page.evaluate('''() => {
        const original = window.fetch;
        window.retryMode = 'fail';
        window.fetch = (url, options) => {
            if (url !== '/api/analyze') return original(url, options);
            if (window.retryMode === 'fail') return Promise.reject(Error('Fictional connection lost'));
            if (window.retryMode !== 'delay') return original(url, options);
            return new Promise(resolve => {
                window.releaseRetry = async () => {
                    const response = await original(url, {...options, signal: undefined});
                    resolve(response);
                };
            });
        };
    }''')

    def replace(keep=False, edited=True):
        page.locator('#analyze').focus()
        page.keyboard.press('Enter')
        expect(page.locator('#replacePlanDialog')).to_be_visible()
        expect(page.locator('#keepPlan')).to_be_focused()
        option = page.locator('#keepEditedPlanReply')
        expect(page.locator('#keepEditedPlanReplyRow')).to_be_visible() if edited else expect(page.locator('#keepEditedPlanReplyRow')).to_be_hidden()
        expect(option).not_to_be_checked()
        if keep:
            if touch:
                page.locator('#keepEditedPlanReplyRow').tap()
            else:
                option.focus()
                page.keyboard.press('Space')
            expect(option).to_be_checked()
        page.locator('#confirmReplacePlan').click()

    def previous_plan():
        expect(page.locator('#error')).to_contain_text('Previous plan kept.')
        expect(page.locator('#error')).to_be_focused()
        expect(page.locator('#error')).to_be_in_viewport()
        expect(page.locator('#analysisStatus')).to_have_text('REVIEWED')
        expect(page.locator('#draft')).to_have_value('Fictional edited draft')
        expect(page.locator('#analystNotes')).to_have_value('Fictional note')
        expect(page.locator('#stepProgress')).to_have_text('1 of 4 done')
        expect(page.locator('#copyReply')).to_be_enabled()

    replace(keep=True)
    previous_plan()
    page.evaluate("window.retryMode = 'delay'")
    replace(keep=True)
    expect(page.locator('#analysisStatus')).to_have_text('ANALYZING')
    expect(page.locator('#copyReply')).to_have_count(0)
    page.locator('#cancelAnalysis').click()
    page.evaluate('window.releaseRetry()')
    previous_plan()

    page.evaluate("window.retryMode = 'success'")
    replace(keep=True)
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(page.locator('#stepProgress')).to_have_text('0 of 4 done')
    expect(page.locator('#analystNotes')).to_have_value('Fictional note')
    expect(page.locator('#error')).to_be_hidden()
    expect(page.locator('#draft')).to_have_value('Fictional edited draft')
    expect(page.locator('#reviewStatus')).to_contain_text('still fits the new plan')
    expect(page.locator('#reviewCheck')).not_to_be_checked()
    expect(page.locator('#exportJson')).to_be_disabled()
    expect(page.locator('#exportMd')).to_be_disabled()

    # A second replacement defaults to discarding, even after a prior opt-in.
    replace()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(page.locator('#draft')).not_to_have_value('Fictional edited draft')
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(page.locator('#reviewCheck')).not_to_be_checked()

    # Changing the input aborts the retry and invalidates even the old plan.
    page.evaluate("window.retryMode = 'delay'")
    page.get_by_role('checkbox', name='Step 1 done').check()
    replace(edited=False)
    expect(page.locator('#analysisStatus')).to_have_text('ANALYZING')
    page.locator('#description').fill('Printer has a paper jam')
    page.evaluate('window.releaseRetry()')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(page.locator('#copyReply')).to_have_count(0)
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
                        for width, height in ((1440, 1060), (390, 844)):
                            context = browser.new_context(viewport={'width': width, 'height': height}, reduced_motion='reduce', has_touch=width < 500, is_mobile=width < 500)
                            try:
                                exercise(context.new_page(), url, width < 500)
                            finally:
                                context.close()
                finally:
                    browser.close()
                print('PASS', engine, 'desktop/mobile, local and public page, failure/cancellation/retry/edit recovery')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
