"""Notes are available before a plan, remain local and cannot enable review."""
import json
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


def exercise(page, url, touch):
    errors, outgoing, plans = [], [], []
    page.on('pageerror', lambda err: errors.append(str(err)))
    def request(req):
        if req.url.startswith(('http://', 'https://')) and not req.url.startswith(url + '/'):
            outgoing.append(req.url)
        if req.url.endswith('/api/analyze'):
            plans.append(req.post_data or '')
    page.on('request', request)

    def use(control):
        if touch:
            control.tap()
        else:
            control.focus()
            page.keyboard.press('Enter')

    page.goto(url)
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    notes = page.locator('#analystNotes')
    summary = page.locator('.notes-details summary')
    expect(summary).to_be_visible()
    expect(notes).to_be_hidden()
    use(summary)
    text = 'Fictional observation before a plan.'
    notes.fill(text)
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(page.locator('#copyReply')).to_have_count(0)
    assert not plans

    def open_queue():
        toggle = page.locator('#queueToggle')
        if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
            use(toggle)

    def choose(id):
        open_queue()
        use(page.locator(f'[data-ticket-id="{id}"]'))
        expect(page.locator('#ticketId')).to_have_text(id)

    # Notes can be found privately via the queue, never shown in queue rows.
    open_queue()
    page.locator('#search').fill('observation before')
    expect(page.locator('#tickets .ticket')).to_have_count(1)
    expect(page.locator('#tickets .ticket').first).to_have_attribute('data-ticket-id', 'HD-2401')
    expect(page.locator('#tickets')).not_to_contain_text(text)
    page.locator('#search').fill('')
    choose('HD-2402')
    expect(notes).to_have_value('')
    expect(notes).to_be_hidden()
    choose('HD-2401')
    expect(notes).to_have_value(text)
    expect(notes).to_be_visible()
    page.locator('#description').fill('My fictional laptop cannot connect to Wi-Fi.')
    expect(notes).to_have_value(text)
    expect(notes).to_be_visible()

    # The exact note can be saved before a plan, without report/approval fields.
    tools = page.locator('#toolsToggle')
    if tools.is_visible() and tools.get_attribute('aria-expanded') == 'false':
        use(tools)
    use(page.locator('#workspaceButton'))
    with page.expect_download() as result:
        use(page.locator('#saveWorkspace'))
    payload = Path(result.value.path()).read_bytes()
    entries = json.loads(payload)['cases']
    assert len(entries) == 1 and entries[0]['notes'] == text
    assert 'analysis' not in entries[0] and 'reviewed' not in entries[0]
    page.locator('#workspaceFile').set_input_files({'name':'notes.json','mimeType':'application/json','buffer':payload})
    expect(page.locator('#workspaceStatus')).to_contain_text('1 ticket added')
    use(page.locator('#closeWorkspace'))
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(notes).to_have_value(text)
    expect(page.locator('#copyReply')).to_have_count(0)
    use(summary)
    imported = 'Edited fictional observation before planning.'
    notes.fill(imported)
    use(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(notes).to_have_value(imported)
    expect(notes).to_be_visible()
    expect(page.locator('#handoffText')).to_have_value(re.compile(imported))
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(page.locator('#reviewCheck')).not_to_be_checked()
    # Browser demo handles plans in JS; local server may receive a plan request,
    # but notes are neither sent to the planner nor to an outside service.
    assert all(text not in p and imported not in p for p in plans)
    page.locator('#reviewCheck').check()
    use(page.locator('#markReview'))
    expect(page.locator('#analysisStatus')).to_have_text('REVIEWED')
    page.locator('#title').fill('Fictional corrected ticket')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(notes).to_have_value(imported)
    expect(notes).to_be_visible()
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
                print('PASS', engine, 'local/public phone/desktop notes before plan')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
