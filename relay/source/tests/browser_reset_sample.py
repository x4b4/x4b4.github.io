"""Exercise isolated practice-ticket reset in local and public browser builds."""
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
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: outgoing.append(request.url)
            if request.url.startswith(('http://', 'https://')) and not request.url.startswith(url + '/') else None)

    def activate(locator):
        if touch:
            locator.tap()
        else:
            locator.focus()
            page.keyboard.press('Enter')

    def choose(ticket):
        if page.locator('#backToQueue').is_visible():
            page.locator('#backToQueue').click()
        elif page.locator('#queueToggle').is_visible():
            if page.locator('#queueBody').get_attribute('data-collapsed') == 'true':
                page.locator('#queueToggle').click()
        activate(page.locator(f'[data-ticket-id="{ticket}"]'))

    def approve():
        page.locator('#reviewCheck').check()
        activate(page.locator('#markReview'))
        expect(page.locator('#analysisStatus')).to_have_text('REVIEWED')

    def fill_notes(text):
        panel = page.locator('.notes-details')
        if not panel.evaluate('e => e.open'):
            activate(panel.locator('summary'))
        page.locator('#analystNotes').fill(text)

    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    reset = page.locator('#removeTicket')
    expect(reset).to_be_hidden()
    original = {field: page.locator('#'+field).input_value() for field in ('title','description','urgency')}
    fill_notes('First fictional observation')
    expect(reset).to_have_text('Reset sample')
    expect(reset).to_be_visible()
    page.locator('#title').fill('Changed Wi-Fi title')
    page.locator('#description').fill('Laptop connects to Wi-Fi but no internet')
    page.locator('#urgency').select_option('urgent')
    activate(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    page.get_by_role('checkbox', name='Step 1 done').check()
    page.locator('#draft').fill('Changed fictional sample reply')
    approve()

    choose('HD-2402')
    expect(reset).to_be_hidden()
    activate(page.locator('#analyze'))
    expect(page.locator('#result')).to_contain_text('Hand this off')
    page.locator('#draft').fill('Keep this fictional response')
    fill_notes('Keep this other observation')
    approve()
    expect(page.locator('#reviewCount')).to_have_text('2')

    choose('HD-2401')
    activate(reset)
    expect(page.locator('#removeHeading')).to_have_text('Reset HD-2401?')
    expect(page.locator('#removeWarning')).to_contain_text('Other tickets and saved files stay unchanged')
    expect(page.locator('#cancelRemove')).to_be_focused()
    if touch:
        page.locator('#cancelRemove').tap()
    else:
        page.keyboard.press('Escape')
    expect(page.locator('#removeDialog')).to_be_hidden()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEWED')
    expect(page.locator('#draft')).to_have_value('Changed fictional sample reply')
    expect(page.get_by_role('checkbox', name='Step 1 done')).to_be_checked()
    activate(reset)
    activate(page.locator('#confirmRemove'))
    expect(page.locator('#removeDialog')).to_be_hidden()
    expect(page.locator('#ticketHeading')).to_be_focused()
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    expect(page.locator('#queueCount')).to_have_text('20')
    expect(page.locator('#reviewCount')).to_have_text('1')
    for field, value in original.items():
        expect(page.locator('#'+field)).to_have_value(value)
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(page.locator('#draft')).to_have_count(0)
    expect(page.locator('#copyReply')).to_have_count(0)
    expect(page.locator('#analystNotes')).to_have_value('')
    expect(reset).to_be_hidden()

    choose('HD-2402')
    expect(page.locator('#analysisStatus')).to_have_text('REVIEWED')
    expect(page.locator('#draft')).to_have_value('Keep this fictional response')
    expect(page.locator('#analystNotes')).to_have_value('Keep this other observation')
    expect(page.locator('#copyReply')).to_be_enabled()
    choose('HD-2401')
    activate(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(page.locator('#stepProgress')).to_contain_text('0 of ')
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
    assert not outgoing, outgoing


def main():
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    urls = (f'http://127.0.0.1:{server.server_port}', (ROOT.parent / 'index.html').as_uri())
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
                print('PASS', engine, 'desktop/mobile local/public, confirm/reset sample, isolate other work and fresh review')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
