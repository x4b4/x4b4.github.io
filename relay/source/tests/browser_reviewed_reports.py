"""Download just the reviewed reports in the current queue, without saving workspace drafts."""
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

    batch = page.locator('#saveReviewedReports')
    search = page.locator('#search')
    rows = page.locator('#tickets .ticket')

    def approve(id, notes, reply):
        choose(id)
        analyze()
        note(notes)
        page.locator('#draft').fill(reply)
        use(page.locator('#reviewCheck'), 'Space')
        use(page.locator('#markReview'))
        expect(page.locator('#copyReply')).to_be_enabled()
        _, payload = save(page.locator('#exportMd'))
        return payload

    page.goto(url)
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    open_workspace()
    expect(batch).to_be_hidden()
    close_workspace()
    first = approve('HD-2401', 'batch-match fictional alpha', 'Approved fictional alpha')
    assert b'No fix recorded. Next unchecked step:' in first
    open_workspace()
    expect(batch).to_be_hidden()  # One reviewed report has its own export.
    close_workspace()
    second = approve('HD-2402', 'batch-match fictional beta', 'Approved fictional beta')
    assert b'No fix recorded. Hand off now.' in second
    # One unreviewed matching ticket must never be exported.
    choose('HD-2403')
    analyze()
    note('batch-match fictional unreviewed')
    page.locator('#draft').fill('DO NOT INCLUDE UNAPPROVED')
    outside = approve('HD-2406', 'outside queue fictional notes', 'DO NOT INCLUDE OUTSIDE SEARCH')
    open_workspace()
    expect(batch).to_have_text('Save reviewed reports (3)')
    before = page.locator('#workspaceCount').inner_text()
    filename, all_reports = save(batch)
    assert filename == 'relay-reviewed-reports.md'
    assert all_reports == b'\n\n---\n\n'.join((first,second,outside))
    assert page.locator('#workspaceCount').inner_text() == before
    expect(page.locator('#workspaceStatus')).to_have_text('3 reviewed reports downloaded. Workspace files are unchanged.')
    close_workspace()

    expose_queue()
    search.fill('batch-match')
    expect(rows).to_have_count(3)
    expect(page.locator('#ticketId')).to_have_text('HD-2406')  # selected review outside the filter
    open_workspace()
    expect(batch).to_have_text('Save reviewed reports (2)')
    before = page.locator('#workspaceCount').inner_text()
    filename, matching = save(batch)
    assert filename == 'relay-reviewed-reports.md'
    assert matching == b'\n\n---\n\n'.join((first,second))
    assert b'DO NOT INCLUDE' not in matching
    assert page.locator('#workspaceCount').inner_text() == before
    close_workspace()

    # Editing an approved reply revokes its report eligibility immediately.
    choose('HD-2401')
    page.locator('#draft').fill('New unreviewed draft')
    expect(page.locator('#exportMd')).to_be_disabled()
    open_workspace()
    expect(batch).to_be_hidden()  # Only one of the two matching reports remains reviewed.
    close_workspace()
    expose_queue()
    search.fill('')
    open_workspace()
    expect(batch).to_have_text('Save reviewed reports (2)')
    _, remaining = save(batch)
    assert remaining == b'\n\n---\n\n'.join((second,outside))
    assert b'New unreviewed draft' not in remaining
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
                print('PASS', engine, 'desktop/mobile, local/public, exact reviewed reports, filter, invalidation and unsaved guard')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
