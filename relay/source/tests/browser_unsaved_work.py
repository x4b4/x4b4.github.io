"""Warn only for portable ticket work not yet downloaded or opened from a file."""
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


def exercise(page, url, touch=False):
    errors, outgoing = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: outgoing.append(request.url)
            if request.url.startswith(('http://', 'https://')) and not request.url.startswith(url + '/') else None)

    def activate(control):
        if touch:
            control.tap()
        else:
            control.focus()
            page.keyboard.press('Enter')

    def dirty():
        # Dispatch a cancelable event to check the actual installed handler.
        # A separate native reload below tests the browser's actual dialog.
        return page.evaluate("() => !dispatchEvent(new Event('beforeunload', {cancelable:true}))")

    def workspace():
        if page.locator('#toolsToggle').is_visible() and page.locator('#toolsToggle').get_attribute('aria-expanded') == 'false':
            activate(page.locator('#toolsToggle'))
        activate(page.locator('#workspaceButton'))
        expect(page.locator('#workspaceDialog')).to_be_visible()

    def close_workspace():
        activate(page.locator('#closeWorkspace'))

    def queue():
        if page.locator('#queueToggle').is_visible() and page.locator('#queueToggle').get_attribute('aria-expanded') == 'false':
            activate(page.locator('#queueToggle'))

    def choose(id):
        queue()
        activate(page.locator('[data-filter="all"]'))
        page.locator('#search').fill('')
        activate(page.locator(f'[data-ticket-id="{id}"]'))
        expect(page.locator('#ticketId')).to_have_text(id)

    def download(selector):
        with page.expect_download() as info:
            activate(page.locator(selector))
        return Path(info.value.path()).read_bytes()

    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    assert not dirty()
    choose('HD-2406')
    choose('HD-2401')
    assert not dirty(), 'Reading untouched samples is not unsaved work'
    title = page.locator('#title')
    original_title = title.input_value()
    title.fill('A fictional edited title')
    assert dirty()
    title.fill(original_title)
    assert not dirty(), 'Restoring an untouched sample is not an edit'

    activate(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    assert dirty(), 'A generated reply is portable work'
    activate(page.locator('.notes-details summary'))
    notes = page.locator('#analystNotes')
    notes.fill('Fictional finding A')

    # A real user activation above gives the browser permission to show its
    # native leave warning. Dismiss it and ensure no work was lost.
    with page.expect_event('dialog', timeout=5000) as prompt:
        page.evaluate("() => setTimeout(() => location.reload(), 0)")
    assert prompt.value.type == 'beforeunload'
    prompt.value.dismiss()
    expect(notes).to_have_value('Fictional finding A')
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')

    # Reviewed reports are not portable workspaces, so exporting one does
    # not mark the ticket's transferable fields as covered.
    page.locator('#reviewCheck').check()
    activate(page.locator('#markReview'))
    download('#exportJson')
    assert dirty()

    workspace()
    payload = download('#saveWorkspace')
    data = json.loads(payload)
    assert [c['original_id'] for c in data['cases']] == ['HD-2401']
    assert data['cases'][0]['notes'] == 'Fictional finding A'
    assert not dirty()
    close_workspace()
    expect(page.locator('#copyReply')).to_be_enabled()

    # Reverting exactly to the exported text clears the warning without
    # changing the separate requirement to reapprove an edited reply.
    notes.fill('Fictional changed finding')
    assert dirty()
    notes.fill('Fictional finding A')
    assert not dirty()
    expect(page.locator('#copyReply')).to_be_disabled()

    # Two independently changed tickets. A single-ticket download only
    # covers its own content; a matching search covers just its own rows.
    notes.fill('Fictional revised A')
    activate(page.locator('#newTicket'))
    page.locator('#title').fill('Fictional ticket B')
    page.locator('#description').fill('Printer jam in made-up office')
    assert dirty()
    workspace()
    single = download('#saveTicketWorkspace')
    assert [c['original_id'] for c in json.loads(single)['cases']] == ['HD-C01']
    assert dirty(), 'The other dirty ticket was not in the selected download'
    close_workspace()
    # Leave the second ticket dirty, too, so matching download cannot clear it.
    page.locator('#description').fill('Changed fictional printer problem')
    # Keep the other ticket selected so the matching-download option
    # is distinct from the selected-ticket download.
    queue()
    page.locator('#search').fill('HD-2401')
    workspace()
    match = download('#saveMatchingWorkspace')
    assert [c['original_id'] for c in json.loads(match)['cases']] == ['HD-2401']
    assert dirty(), 'The filtered export must not clear the other ticket'
    close_workspace()

    # An invalid workspace download does not clear the guard.
    activate(page.locator('.notes-details summary'))
    page.locator('#analystNotes').fill('x' * 8001)
    workspace()
    activate(page.locator('#saveWorkspace'))
    expect(page.locator('#workspaceStatus')).to_contain_text('8000 characters or fewer')
    assert dirty()
    close_workspace()

    # Explicit remove discards the dirty ticket and does not warn for the
    # remaining exported ticket. Importing an existing file is likewise clean.
    activate(page.locator('#removeTicket'))
    activate(page.locator('#confirmRemove'))
    assert not dirty()
    workspace()
    page.locator('#workspaceFile').set_input_files({'name': 'relay-workspace.json', 'mimeType': 'application/json', 'buffer': payload})
    expect(page.locator('#workspaceStatus')).to_contain_text('1 ticket added')
    assert not dirty()
    close_workspace()
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(page.locator('#copyReply')).to_have_count(0)
    activate(page.locator('#analyze'))
    expect(page.locator('#draft')).to_have_value(data['cases'][0]['draft'])
    assert not dirty(), 'Recreating a plan around an imported draft does not change portable content'
    expect(page.locator('#copyReply')).to_be_disabled()
    page.locator('#draft').fill('A fictional revised imported draft')
    assert dirty()
    workspace()
    download('#saveWorkspace')
    assert not dirty()
    close_workspace()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    # Real reload of clean content must not prompt, either.
    dialogs = []
    def leave(dialog):
        dialogs.append(dialog.type)
        dialog.accept()
    page.on('dialog', leave)
    page.reload()
    expect(page.locator('#queueCount')).to_have_text('20')
    assert not dialogs, dialogs
    assert not dirty()
    page.locator('#title').fill('Fictional reset test')
    assert dirty()
    activate(page.locator('#removeTicket'))
    activate(page.locator('#confirmRemove'))
    assert not dirty(), 'An explicit sample reset discards its edits'

    assert not errors, errors
    assert not outgoing, outgoing



def exercise_unsaved_subset(page, url, touch=False):
    """Download only remaining portable work, without redundant actions."""
    errors, outgoing, downloads = [], [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda req: outgoing.append(req.url)
            if req.url.startswith(('http://', 'https://')) and not req.url.startswith(url + '/') else None)
    page.on('download', lambda item: downloads.append(item.suggested_filename))

    def act(control, key='Enter'):
        if touch:
            control.tap()
        else:
            control.focus()
            page.keyboard.press(key)

    def dirty():
        return page.evaluate("() => !dispatchEvent(new Event('beforeunload', {cancelable:true}))")

    def workspace():
        if page.locator('#toolsToggle').is_visible() and page.locator('#toolsToggle').get_attribute('aria-expanded') == 'false':
            act(page.locator('#toolsToggle'))
        act(page.locator('#workspaceButton'))
        expect(page.locator('#workspaceDialog')).to_be_visible()

    def close():
        act(page.locator('#closeWorkspace'))

    def show_queue():
        if page.locator('#queueToggle').is_visible() and page.locator('#queueToggle').get_attribute('aria-expanded') == 'false':
            act(page.locator('#queueToggle'))

    def select(id):
        show_queue()
        page.locator('#search').fill('')
        act(page.locator('[data-filter="all"]'))
        act(page.locator(f'[data-ticket-id="{id}"]'))
        expect(page.locator('#ticketId')).to_have_text(id)

    def note(value):
        summary = page.locator('.notes-details summary')
        if not page.locator('.notes-details').evaluate('el => el.open'):
            act(summary)
        page.locator('#analystNotes').fill(value)

    def download(control, filename):
        with page.expect_download() as info:
            act(control)
        assert info.value.suggested_filename == filename
        return json.loads(info.value.path().read_text())

    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    remaining = page.locator('#saveUnsavedWorkspace')
    count = page.locator('#workspaceCount')
    matches = page.locator('#saveMatchingWorkspace')
    single = page.locator('#saveTicketWorkspace')
    workspace()
    expect(count).to_have_text('0 tickets · 0 unsaved')
    expect(remaining).to_be_hidden()
    expect(page.locator('#saveWorkspace')).to_be_disabled()
    close()

    select('HD-2401')
    act(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    reply = page.locator('#draft').input_value()
    act(page.locator('#reviewCheck'), 'Space')
    act(page.locator('#markReview'))
    workspace()
    expect(count).to_have_text('1 ticket · 1 unsaved')
    expect(remaining).to_be_hidden()  # Full download already covers exactly this.
    saved = download(page.locator('#saveWorkspace'), 'relay-workspace.json')
    assert [entry['original_id'] for entry in saved['cases']] == ['HD-2401']
    expect(count).to_have_text('1 ticket · 0 unsaved')
    assert not dirty()
    close()

    select('HD-2402')
    note('Fictional pending subset B')
    select('HD-2406')
    note('Fictional pending subset C')
    select('HD-2401')
    expect(page.locator('#copyReply')).to_be_enabled()
    show_queue()
    page.locator('#search').fill('pending subset')
    workspace()
    expect(count).to_have_text('3 tickets · 2 unsaved')
    expect(matches).to_have_text('Download matches (2)')
    expect(remaining).to_be_hidden()  # The matching export is exactly both unsaved tickets.
    close()

    show_queue()
    page.locator('#search').fill('HD-2402')
    workspace()
    expect(remaining).to_have_text('Download unsaved (2)')
    partial = download(matches, 'relay-matching-tickets.json')
    assert [entry['original_id'] for entry in partial['cases']] == ['HD-2402']
    expect(count).to_have_text('3 tickets · 1 unsaved')
    expect(remaining).to_have_text('Download unsaved (1)')
    assert dirty(), 'Partial download must not cover the remaining ticket'
    close()

    select('HD-2406')
    workspace()
    expect(single).to_be_visible()
    expect(remaining).to_be_hidden()  # The selected-ticket export is identical.
    close()
    note('x' * 8001)
    select('HD-2401')
    workspace()
    expect(remaining).to_be_visible()
    before = len(downloads)
    act(remaining)
    expect(page.locator('#workspaceStatus')).to_contain_text('HD-2406: notes')
    expect(count).to_have_text('3 tickets · 1 unsaved')
    assert dirty() and len(downloads) == before
    close()

    select('HD-2406')
    note('Fictional valid remaining note C')
    select('HD-2404')
    note('Fictional valid remaining note D')
    select('HD-2401')
    workspace()
    expect(count).to_have_text('4 tickets · 2 unsaved')
    expect(remaining).to_have_text('Download unsaved (2)')
    # A failure creating the actual download must not clear the guard or
    # the count even if encoding itself succeeded.
    page.evaluate("""() => {
        window.testCreateObjectURL = URL.createObjectURL;
        URL.createObjectURL = () => { throw Error('Fictional download failure'); };
    }""")
    act(remaining)
    expect(page.locator('#workspaceStatus')).to_have_text('Fictional download failure')
    expect(count).to_have_text('4 tickets · 2 unsaved')
    assert dirty() and len(downloads) == before
    page.evaluate('() => { URL.createObjectURL = window.testCreateObjectURL; delete window.testCreateObjectURL; }')
    payload = download(remaining, 'relay-unsaved-tickets.json')
    assert {e['original_id']: e['notes'] for e in payload['cases']} == {
        'HD-2406': 'Fictional valid remaining note C',
        'HD-2404': 'Fictional valid remaining note D',
    }
    expect(page.locator('#workspaceStatus')).to_contain_text('Unsaved work was downloaded')
    expect(count).to_have_text('4 tickets · 0 unsaved')
    expect(remaining).to_be_hidden()
    if not touch:
        expect(page.locator('#saveWorkspace')).to_be_focused()
    assert not dirty()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    close()
    expect(page.locator('#copyReply')).to_be_enabled()
    expect(page.locator('#draft')).to_have_value(reply)
    # Reopened portable files are clean and carry no analysis or approval.
    workspace()
    page.locator('#workspaceFile').set_input_files({
        'name': 'relay-unsaved-tickets.json', 'mimeType': 'application/json',
        'buffer': json.dumps(payload).encode(),
    })
    expect(count).to_have_text('6 tickets · 0 unsaved')
    expect(remaining).to_be_hidden()
    assert not dirty()
    close()
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(page.locator('#copyReply')).to_have_count(0)
    assert not errors, errors
    assert not outgoing, outgoing


def main():
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    urls = (f'http://127.0.0.1:{server.server_port}', (ROOT.parent/'index.html').as_uri())
    try:
        with sync_playwright() as p:
            for engine in sys.argv[1:] or ['chromium']:
                options = {'headless': True}
                executable = os.getenv(engine.upper() + '_EXECUTABLE')
                if executable:
                    options['executable_path'] = executable
                if engine == 'chromium':
                    options['args'] = ['--no-sandbox']
                browser = getattr(p, engine).launch(**options)
                try:
                    for url in urls:
                        for width, height in ((1440, 1060), (390, 844), (320, 650)):
                            with browser.new_context(viewport={'width': width, 'height': height},
                                reduced_motion='reduce', has_touch=width < 500, is_mobile=width < 500,
                                accept_downloads=True) as context:
                                exercise(context.new_page(), url, width < 500)
                            with browser.new_context(viewport={'width': width, 'height': height},
                                reduced_motion='reduce', has_touch=width < 500, is_mobile=width < 500,
                                accept_downloads=True) as context:
                                exercise_unsaved_subset(context.new_page(), url, width < 500)
                finally:
                    browser.close()
                print('PASS', engine, 'native leave warning, exact portable workspace exports/imports, desktop and phone')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
