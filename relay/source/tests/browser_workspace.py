"""Check workspace exports cannot be written in an unreadable format."""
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
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('download', lambda download: downloads.append(download))
    page.on('request', lambda request: outgoing.append(request.url)
            if request.url.startswith(('http://', 'https://')) and not request.url.startswith(url + '/') else None)
    page.goto(url)
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    page.locator('#analyze').click()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    page.locator('.notes-details summary').click()
    notes, draft = page.locator('#analystNotes'), page.locator('#draft')
    long_text = 'x' * 8001
    note_limit, draft_limit = page.locator('#notesWorkspaceLimit'), page.locator('#draftWorkspaceLimit')
    expect(note_limit).to_be_hidden()
    expect(draft_limit).to_be_hidden()
    expect(notes).to_have_attribute('aria-describedby', 'notesWorkspaceLimit')
    expect(draft).to_have_attribute('aria-describedby', 'draftWorkspaceLimit')
    notes.fill('x' * 8000)
    expect(note_limit).to_be_hidden()
    notes.fill(long_text)
    expect(note_limit).to_be_visible()
    expect(note_limit).to_contain_text('8,000 characters for a workspace file')

    def open_workspace():
        if page.locator('#toolsToggle').is_visible():
            page.locator('#toolsToggle').click()
        page.locator('#workspaceButton').focus()
        page.keyboard.press('Enter')
        expect(page.locator('#workspaceDialog')).to_be_visible()

    def reject(field):
        open_workspace()
        page.locator('#saveWorkspace').focus()
        page.keyboard.press('Enter')
        expect(page.locator('#workspaceStatus')).to_contain_text(f'HD-2401: {field}')
        expect(page.locator('#workspaceStatus')).to_contain_text('8000 characters or fewer')
        assert not downloads
        page.locator('#closeWorkspace').click()

    reject('notes')
    expect(notes).to_have_value(long_text)
    expect(note_limit).to_be_visible()
    notes.fill('Fictional findings')
    expect(note_limit).to_be_hidden()
    draft.fill('x' * 8000)
    expect(draft_limit).to_be_hidden()
    page.locator('#addQuestion').click()
    expect(draft_limit).to_be_visible()
    assert len(draft.input_value()) > 8000
    draft.fill(long_text)
    page.locator('#reviewCheck').check()
    page.locator('#markReview').click()
    expect(page.locator('#copyReply')).to_be_enabled()
    reject('draft')
    expect(draft).to_have_value(long_text)
    expect(draft_limit).to_be_visible()
    expect(page.locator('#copyReply')).to_be_enabled()
    draft.fill('Fictional edited reply')
    expect(draft_limit).to_be_hidden()
    expect(page.locator('#copyReply')).to_be_disabled()
    page.locator('#reviewCheck').check()
    page.locator('#markReview').click()
    open_workspace()
    # The single-ticket option is redundant until more than one case is touched.
    expect(page.locator('#saveTicketWorkspace')).to_be_hidden()
    with page.expect_download() as downloaded:
        page.locator('#saveWorkspace').focus()
        page.keyboard.press('Enter')
    payload = Path(downloaded.value.path()).read_bytes()
    entry = json.loads(payload)['cases'][0]
    assert entry['notes'] == 'Fictional findings' and entry['draft'] == 'Fictional edited reply'
    assert 'reviewed' not in entry and 'analysis' not in entry
    page.locator('#workspaceFile').set_input_files({'name': 'workspace.json', 'mimeType': 'application/json', 'buffer': payload})
    expect(page.locator('#workspaceStatus')).to_contain_text('1 ticket added')
    # While the dialog stays open, the selected case is the newly imported one.
    expect(page.get_by_role('button', name='Download this ticket (HD-C01)')).to_be_visible()
    page.locator('#closeWorkspace').click()
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    page.locator('#analyze').click()
    expect(page.locator('#draft')).to_have_value('Fictional edited reply')
    expect(page.locator('#analystNotes')).to_have_value('Fictional findings')
    expect(page.locator('#copyReply')).to_be_disabled()

    def select_ticket(ticket, mine=False):
        if page.locator('#queueToggle').is_visible() and page.locator('#queueBody').get_attribute('data-collapsed') == 'true':
            page.locator('#queueToggle').click()
        page.locator('[data-filter="custom"]' if mine else '[data-filter="all"]').click()
        page.locator(f'[data-ticket-id="{ticket}"]').click()

    # Another touched case can exceed the whole-workspace limit. Keep that
    # unrelated draft out of the selected-only file, without losing either case.
    select_ticket('HD-2401')
    if not page.locator('.notes-details').evaluate('e => e.open'):
        page.locator('.notes-details summary').click()
    page.locator('#analystNotes').fill('UNRELATED-CASE-' + 'x' * 8001)
    expect(note_limit).to_be_visible()
    page.locator('#draft').fill('UNRELATED-DRAFT')
    select_ticket('HD-C01', mine=True)
    expect(note_limit).to_be_hidden()
    expect(draft_limit).to_be_hidden()
    expect(page.locator('#draft')).to_have_value('Fictional edited reply')
    page.locator('#reviewCheck').check()
    page.locator('#markReview').click()
    expect(page.locator('#copyReply')).to_be_enabled()
    open_workspace()
    before = len(downloads)
    page.locator('#saveWorkspace').click()
    expect(page.locator('#workspaceStatus')).to_contain_text('HD-2401: notes')
    assert len(downloads) == before
    single = page.get_by_role('button', name='Download this ticket (HD-C01)')
    with page.expect_download() as downloaded:
        if page.evaluate('innerWidth < 500'):
            single.tap()
        else:
            single.focus()
            page.keyboard.press('Enter')
    assert downloaded.value.suggested_filename == 'relay-HD-C01.json'
    single_payload = Path(downloaded.value.path()).read_bytes()
    selected = json.loads(single_payload)['cases']
    assert selected == [{**entry, 'original_id': 'HD-C01'}], selected
    assert b'UNRELATED' not in single_payload
    expect(page.locator('#workspaceStatus')).to_have_text('HD-C01 was downloaded. Open that file here next time.')
    page.locator('#closeWorkspace').click()
    expect(page.locator('#copyReply')).to_be_enabled()
    expect(page.locator('#draft')).to_have_value('Fictional edited reply')
    select_ticket('HD-2401')
    expect(page.locator('#analystNotes')).to_have_value('UNRELATED-CASE-' + 'x' * 8001)
    expect(note_limit).to_be_visible()
    expect(page.locator('#draft')).to_have_value('UNRELATED-DRAFT')
    open_workspace()
    before = len(downloads)
    page.get_by_role('button', name='Download this ticket (HD-2401)').click()
    expect(page.locator('#workspaceStatus')).to_contain_text('HD-2401: notes')
    assert len(downloads) == before
    page.locator('#closeWorkspace').click()
    select_ticket('HD-2402')
    open_workspace()
    expect(page.locator('#saveTicketWorkspace')).to_be_hidden()
    # The single-ticket file follows exactly the ordinary import path.
    page.locator('#workspaceFile').set_input_files({'name': 'relay-HD-C01.json', 'mimeType': 'application/json', 'buffer': single_payload})
    expect(page.locator('#workspaceStatus')).to_contain_text('1 ticket added')
    expect(page.locator('#ticketId')).to_have_text('HD-C02')
    page.locator('#closeWorkspace').click()
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    page.locator('#analyze').click()
    expect(page.locator('#analystNotes')).to_have_value('Fictional findings')
    expect(page.locator('#draft')).to_have_value('Fictional edited reply')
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
                print('PASS', engine, 'desktop/mobile, local/public, invalid export blocked, selected-only exact round-trip, fresh review')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
