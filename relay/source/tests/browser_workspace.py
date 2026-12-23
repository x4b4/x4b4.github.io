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
    errors, downloads = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('download', lambda download: downloads.append(download))
    page.goto(url)
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    page.locator('#analyze').click()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    page.locator('.notes-details summary').click()
    notes, draft = page.locator('#analystNotes'), page.locator('#draft')
    long_text = 'x' * 8001
    notes.fill(long_text)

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
    notes.fill('Fictional findings')
    draft.fill(long_text)
    reject('draft')
    expect(draft).to_have_value(long_text)
    draft.fill('Fictional edited reply')
    page.locator('#reviewCheck').check()
    page.locator('#markReview').click()
    open_workspace()
    with page.expect_download() as downloaded:
        page.locator('#saveWorkspace').focus()
        page.keyboard.press('Enter')
    payload = Path(downloaded.value.path()).read_bytes()
    entry = json.loads(payload)['cases'][0]
    assert entry['notes'] == 'Fictional findings' and entry['draft'] == 'Fictional edited reply'
    assert 'reviewed' not in entry and 'analysis' not in entry
    page.locator('#workspaceFile').set_input_files({'name': 'workspace.json', 'mimeType': 'application/json', 'buffer': payload})
    expect(page.locator('#workspaceStatus')).to_contain_text('1 ticket added')
    page.locator('#closeWorkspace').click()
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    page.locator('#analyze').click()
    expect(page.locator('#draft')).to_have_value('Fictional edited reply')
    expect(page.locator('#analystNotes')).to_have_value('Fictional findings')
    expect(page.locator('#copyReply')).to_be_disabled()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors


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
                            with browser.new_context(viewport={'width': width, 'height': height}, reduced_motion='reduce', accept_downloads=True) as context:
                                exercise(context.new_page(), url)
                finally:
                    browser.close()
                print('PASS', engine, 'desktop/mobile, local/public, invalid export blocked, valid round-trip, fresh review')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
