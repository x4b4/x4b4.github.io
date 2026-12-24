"""Find tickets by their current primary guide and route, not stale or related guides."""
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
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.on('request', lambda req: outgoing.append(req.url)
            if req.url.startswith(('http://', 'https://')) and not req.url.startswith(url + '/') else None)

    def use(control, key='Enter'):
        if touch:
            control.tap()
        else:
            control.focus()
            page.keyboard.press(key)

    search = page.locator('#search')
    queue = page.locator('#tickets .ticket')

    def expose_queue():
        toggle = page.locator('#queueToggle')
        if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
            use(toggle)

    def query(text, ids):
        expose_queue()
        search.fill(text)
        expect(queue).to_have_count(len(ids))
        assert set(queue.evaluate_all('(rows) => rows.map(r => r.dataset.ticketId)')) == set(ids)

    def analyze():
        use(page.locator('#analyze'))
        expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
        expect(page.locator('#copyReply')).to_be_disabled()

    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    query('KB-101', [])  # Unplanned cases have no guide yet.
    analyze()
    query('KB-101 Alex', ['HD-2401'])
    query('Reach Network Alex', ['HD-2401'])
    query('Networking Alex', ['HD-2401'])
    query('KB-106', [])

    # The planner retrieves a second related guide, but only the primary
    # guide should determine matching on guide ID.
    use(page.locator('#newTicket'))
    expect(page.locator('#ticketId')).to_have_text('HD-C01')
    page.locator('#title').fill('Desk A')
    page.locator('#description').fill('Wi-Fi no internet and printer offline')
    analyze()
    expect(page.locator('#source-KB-101')).to_have_count(1)
    expect(page.locator('#source-KB-106')).to_have_count(1)
    query('KB-101', ['HD-2401', 'HD-C01'])
    query('KB-106', [])
    query('Networking', ['HD-2401', 'HD-C01'])
    query('Desk A KB-101', ['HD-C01'])

    # Review navigation remains scoped to the guide query.
    query('KB-101', ['HD-2401', 'HD-C01'])
    use(page.locator('[data-filter="pending"]'))
    expect(queue).to_have_count(2)
    use(page.locator('#reviewCheck'), 'Space')
    use(page.locator('#markReview'))
    expect(queue).to_have_count(1)
    expect(queue.first).to_contain_text('HD-2401')
    use(page.locator('#nextReview'))
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    expect(search).to_have_value('KB-101')
    expect(page.locator('[data-filter="pending"]')).to_have_attribute('aria-pressed', 'true')
    expect(page.locator('#copyReply')).to_be_disabled()

    # Change the open plan's guide intentionally. The old guide no longer
    # matches, while the new guide and route match the very same ticket.
    picker = page.locator('#guidePicker summary')
    use(picker)
    page.locator('#guideChoice').select_option('KB-120')
    use(page.locator('#useGuide'))
    expect(page.locator('.plan-title')).to_have_text('No sound from speakers or headphones')
    query('KB-101', [])
    query('KB-120', ['HD-2401'])
    query('Workstation Alex', ['HD-2401'])
    query('Networking Alex', [])
    # An edited ticket has no current plan, so previous guide/route vanish.
    page.locator('#title').fill('Updated fictional ticket')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expose_queue()
    use(page.locator('[data-filter="all"]'))
    query('KB-120', [])
    query('Workstation Alex', [])
    query('KB-101', ['HD-C01'])
    query('Updated fictional ticket', ['HD-2401'])

    # Safety routing is searchable too; the original team is not changed.
    query('HD-2402', ['HD-2402'])
    use(queue.first)
    analyze()
    expect(page.locator('#result')).to_contain_text('Security / human review')
    query('Security human review Morgan', ['HD-2402'])
    use(page.locator('[data-filter="urgent"]'))
    expect(queue).to_have_count(1)
    expect(queue.first).to_contain_text('Accounting')
    expect(page.locator('#copyReply')).to_be_disabled()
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
                            with browser.new_context(viewport={'width': width, 'height': height},
                                reduced_motion='reduce', has_touch=width < 500, is_mobile=width < 500) as context:
                                exercise(context.new_page(), url, width < 500)
                finally:
                    browser.close()
                print('PASS', engine, 'local/public phone/desktop primary-guide/route search, filters and review isolation')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
