"""Removing one fictional ticket keeps neighboring matches and their work."""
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

    def expose_queue():
        toggle = page.locator('#queueToggle')
        if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
            activate(toggle)

    def create(title, approved=False):
        activate(page.locator('#newTicket'))
        page.locator('#title').fill(title)
        if approved:
            activate(page.locator('#analyze'))
            expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
            page.get_by_role('checkbox', name='Step 1 done').check()
            page.locator('#draft').fill('Reviewed fictional ' + title)
            activate(page.locator('.notes-details summary'))
            page.locator('#analystNotes').fill('Observation for ' + title)
            page.locator('#reviewCheck').check()
            activate(page.locator('#markReview'))
            expect(page.locator('#copyReply')).to_be_enabled()
        return page.locator('#ticketId').inner_text()

    def ids(expected):
        rows = page.locator('#tickets .ticket')
        expect(rows).to_have_count(len(expected))
        assert rows.evaluate_all('(rows) => rows.map(row => row.dataset.ticketId)') == expected

    def remove(confirmed=True):
        activate(page.locator('#removeTicket'))
        expect(page.locator('#cancelRemove')).to_be_focused()
        if confirmed:
            activate(page.locator('#confirmRemove'))
        elif touch:
            page.locator('#cancelRemove').tap()
        else:
            page.keyboard.press('Escape')
        expect(page.locator('#removeDialog')).to_be_hidden()

    def assert_reviewed(ticket, title):
        expect(page.locator('#ticketId')).to_have_text(ticket)
        expect(page.locator('#analysisStatus')).to_have_text('REVIEWED')
        expect(page.locator('#copyReply')).to_be_enabled()
        expect(page.locator('#draft')).to_have_value('Reviewed fictional ' + title)
        expect(page.locator('#analystNotes')).to_have_value('Observation for ' + title)
        expect(page.get_by_role('checkbox', name='Step 1 done')).to_be_checked()
        expect(page.locator('#planHeading')).to_be_focused()

    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    first_title, last_title = 'Batch Wi-Fi no internet A', 'Batch Wi-Fi no internet C'
    first = create(first_title, approved=True)
    outside = create('Unrelated printer ticket')
    middle = create('Batch Wi-Fi no internet B')
    last = create(last_title, approved=True)
    expose_queue()
    activate(page.locator('[data-filter="custom"]'))
    search = page.locator('#search')
    search.fill('Batch Wi-Fi')
    ids([last, middle, first])
    activate(page.locator(f'[data-ticket-id="{middle}"]'))
    expect(page.locator('#ticketId')).to_have_text(middle)

    # Cancel leaves the selected ticket and exact queue unchanged.
    remove(confirmed=False)
    expect(search).to_have_value('Batch Wi-Fi')
    expect(page.locator('[data-filter="custom"]')).to_have_attribute('aria-pressed', 'true')
    expect(page.locator('#ticketId')).to_have_text(middle)
    ids([last, middle, first])

    # Removing a middle match opens the next one, preserving all its work and
    # approval. Removing the final row opens the previous matching row.
    remove()
    assert_reviewed(first, first_title)
    expect(page.locator('#queueCount')).to_have_text('2/23')
    expect(search).to_have_value('Batch Wi-Fi')
    expect(page.locator('[data-filter="custom"]')).to_have_attribute('aria-pressed', 'true')
    ids([last, first])
    remove()
    assert_reviewed(last, last_title)
    expect(page.locator('#queueCount')).to_have_text('1/22')
    expect(search).to_have_value('Batch Wi-Fi')
    expect(page.locator('[data-filter="custom"]')).to_have_attribute('aria-pressed', 'true')
    ids([last])

    # No neighbor remains: retain the original general fallback, not an
    # empty queue that silently selects a ticket outside its own filter.
    remove()
    expect(search).to_have_value('')
    expect(page.locator('[data-filter="all"]')).to_have_attribute('aria-pressed', 'true')
    expect(page.locator('#queueCount')).to_have_text('21')
    expect(page.locator('#ticketId')).to_have_text(outside)
    expect(page.locator('#title')).to_have_value('Unrelated printer ticket')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(page.locator('#ticketHeading')).to_be_focused()
    assert all(page.locator(f'[data-ticket-id="{ticket}"]').count() == 0 for ticket in (first, middle, last))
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
            browser = p.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE') or None,
                                        headless=True, args=['--no-sandbox'])
            try:
                for url in urls:
                    for width, height in ((1440, 1060), (390, 844), (320, 650)):
                        with browser.new_context(viewport={'width': width, 'height': height},
                                reduced_motion='reduce', has_touch=width < 500, is_mobile=width < 500) as context:
                            exercise(context.new_page(), url, width < 500)
            finally:
                browser.close()
        print('PASS Chromium desktop/390/320 local/public: filtered removal, cancel, neighboring review and general fallback')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
