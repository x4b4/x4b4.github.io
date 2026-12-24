"""Export the exact touched subset of a filtered queue without hidden cases."""
import json
import os
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import Handler


def exercise(page, url):
    errors, downloads, outgoing = [], [], []
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.on('download', lambda download: downloads.append(download))
    page.on('request', lambda req: outgoing.append(req.url)
            if req.url.startswith(('http://', 'https://')) and not req.url.startswith(url + '/') else None)

    touch = page.viewport_size['width'] < 500

    def use(control, key='Enter'):
        if touch:
            control.tap()
        else:
            control.focus()
            page.keyboard.press(key)

    def expose_queue():
        toggle = page.locator('#queueToggle')
        if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
            use(toggle)

    def filter(name):
        expose_queue()
        use(page.locator(f'[data-filter="{name}"]'))

    def choose(id):
        expose_queue()
        use(page.locator(f'[data-ticket-id="{id}"]'))
        expect(page.locator('#ticketId')).to_have_text(id)

    def open_workspace():
        toggle = page.locator('#toolsToggle')
        if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
            use(toggle)
        use(page.locator('#workspaceButton'))
        expect(page.locator('#workspaceDialog')).to_be_visible()

    def close_workspace():
        use(page.locator('#closeWorkspace'))

    def analyze():
        use(page.locator('#analyze'))
        expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')

    def note(text):
        panel = page.locator('.notes-details')
        if not panel.evaluate('e => e.open'):
            use(panel.locator('summary'))
        page.locator('#analystNotes').fill(text)

    def save(control):
        with page.expect_download() as result:
            use(control)
        file = result.value
        return file.suggested_filename, Path(file.path()).read_bytes()

    matches = page.locator('#saveMatchingWorkspace')
    search = page.locator('#search')
    rows = page.locator('#tickets .ticket')

    page.goto(url)
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    analyze()
    use(page.get_by_role('checkbox', name='Step 1 done'), 'Space')
    note('Fictional alpha findings')
    page.locator('#draft').fill('Fictional alpha reply')
    use(page.locator('#reviewCheck'), 'Space')
    use(page.locator('#markReview'))
    expect(page.locator('#copyReply')).to_be_enabled()

    choose('HD-2402')
    analyze()
    use(page.get_by_role('checkbox', name='Step 1 done'), 'Space')
    note('Fictional beta findings')
    page.locator('#draft').fill('Fictional beta reply')
    expect(page.locator('#copyReply')).to_be_disabled()

    choose('HD-2406')
    note('UNRELATED-CASE-' + 'x' * 8001)
    open_workspace()
    expect(matches).to_be_hidden()  # No filter means the normal whole-workspace action.
    close_workspace()
    filter('resume')
    expect(rows).to_have_count(2)
    assert rows.evaluate_all('(rows) => rows.map(r => r.dataset.ticketId)') == ['HD-2402','HD-2401']
    expect(page.locator('#ticketId')).to_have_text('HD-2406')  # Hidden selected case.
    open_workspace()
    expect(matches).to_be_visible()
    expect(matches).to_have_text('Download matches (2)')
    before = len(downloads)
    use(page.locator('#saveWorkspace'))
    expect(page.locator('#workspaceStatus')).to_contain_text('HD-2406: notes')
    assert len(downloads) == before
    filename, payload = save(matches)
    assert filename == 'relay-matching-tickets.json'
    cases = json.loads(payload)['cases']
    assert [item['original_id'] for item in cases] == ['HD-2402','HD-2401']
    assert [item['notes'] for item in cases] == ['Fictional beta findings','Fictional alpha findings']
    assert [item['draft'] for item in cases] == ['Fictional beta reply','Fictional alpha reply']
    assert all(set(item) == {'original_id','title','description','urgency','notes','draft'} for item in cases)
    assert b'UNRELATED' not in payload
    expect(page.locator('#workspaceStatus')).to_have_text('Filtered work was downloaded. Open that file here next time.')
    close_workspace()

    # Search intersects the current filter; the selection can remain hidden.
    expose_queue()
    search.fill('KB-101')
    expect(rows).to_have_count(1)
    open_workspace()
    expect(matches).to_have_text('Download matches (1)')
    _, one = save(matches)
    assert json.loads(one)['cases'] == [cases[1]]
    close_workspace()
    choose('HD-2401')
    expect(page.locator('#copyReply')).to_be_enabled()
    open_workspace()
    expect(matches).to_be_hidden()  # Same as Download this ticket: no duplicate button.
    expect(page.get_by_role('button', name='Download this ticket (HD-2401)')).to_be_visible()
    close_workspace()

    expose_queue()
    search.fill('impossibleword')
    expect(rows).to_have_count(0)
    open_workspace()
    expect(matches).to_be_hidden()
    close_workspace()

    # Included invalid drafts are still rejected; the unrelated oversized
    # draft stayed intact during the successful filtered export.
    search.fill('')
    filter('all')
    choose('HD-2402')
    expose_queue()
    search.fill('HD-2406')
    open_workspace()
    expect(matches).to_have_text('Download matches (1)')
    before = len(downloads)
    use(matches)
    expect(page.locator('#workspaceStatus')).to_contain_text('HD-2406: notes')
    assert len(downloads) == before

    # Matching exports use the ordinary import path and reset approval/plan.
    page.locator('#workspaceFile').set_input_files({'name':filename,'mimeType':'application/json','buffer':payload})
    expect(page.locator('#workspaceStatus')).to_contain_text('2 tickets added')
    expect(page.locator('#ticketId')).to_have_text('HD-C01')
    close_workspace()
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    analyze()
    expect(page.locator('#draft')).to_have_value('Fictional beta reply')
    expect(page.locator('#analystNotes')).to_have_value('Fictional beta findings')
    expect(page.locator('#copyReply')).to_be_disabled()
    choose('HD-C02')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    analyze()
    expect(page.locator('#draft')).to_have_value('Fictional alpha reply')
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(page.locator('#exportJson')).to_be_disabled()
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
                            with browser.new_context(viewport={'width': width, 'height': height}, reduced_motion='reduce', accept_downloads=True, has_touch=width < 500, is_mobile=width < 500) as context:
                                exercise(context.new_page(), url)
                finally:
                    browser.close()
                print('PASS', engine, 'desktop/mobile, local/public, exact filtered subset export, invalid included case blocked, safe round-trip')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
