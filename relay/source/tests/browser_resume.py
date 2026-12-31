"""Find unfinished troubleshooting independently from reply approval."""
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

    def filter(name):
        expose_queue()
        use(page.locator(f'[data-filter="{name}"]'))

    def row(id):
        return page.locator(f'[data-ticket-id="{id}"]')

    def choose(id):
        expose_queue()
        use(row(id))
        expect(page.locator('#ticketId')).to_have_text(id)

    def ids(expected):
        expect(queue).to_have_count(len(expected))
        assert queue.evaluate_all('(rows) => rows.map(r => r.dataset.ticketId)') == expected

    def analyze():
        use(page.locator('#analyze'))
        expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')

    def check(n):
        box = page.get_by_role('checkbox', name=f'Step {n} done')
        if not box.is_checked():
            use(box, 'Space')

    def approve():
        use(page.locator('#reviewCheck'), 'Space')
        use(page.locator('#markReview'))
        expect(page.locator('#copyReply')).to_be_enabled()

    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    count = page.locator('#resumeCount')
    expect(count).to_have_text('0')
    expose_queue()
    fixed = page.locator('[data-filter="fixed"]')
    expect(fixed).to_be_hidden()
    expect(page.get_by_role('button', name='Resume unfinished plans')).to_have_accessible_description('0')
    filter('resume')
    expect(page.get_by_role('button', name='Resume unfinished plans')).to_have_attribute('aria-pressed', 'true')
    ids([])
    expect(page.locator('#tickets')).to_contain_text('No started plans to resume.')
    analyze()
    ids([])  # A plan with no completed steps is not started.
    expect(count).to_have_text('0')
    check(1)
    ids(['HD-2401'])
    expect(count).to_have_text('1')
    expect(row('HD-2401')).to_contain_text('To review · 1/4')
    expose_queue()
    search.fill('Alex 1/4')
    ids(['HD-2401'])
    search.fill('Alex fixed')
    ids([])
    expect(count).to_have_text('1')  # The filter count is workspace-wide.
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    search.fill('')
    approve()
    ids(['HD-2401'])  # Approval is not resolution.
    expect(row('HD-2401')).to_contain_text('Reviewed · 1/4')
    expect(page.locator('#nextStep')).to_be_visible()

    # A safety plan can be worked on while following its urgent handoff.
    filter('all')
    choose('HD-2402')
    analyze()
    expect(page.locator('#result')).to_contain_text('Possible security incident')
    check(1)
    filter('resume')
    ids(['HD-2402', 'HD-2401'])
    expect(count).to_have_text('2')
    expect(page.get_by_role('button', name='Resume unfinished plans')).to_have_accessible_description('2')
    search.fill('Alex')
    ids(['HD-2401'])
    search.fill('KB-103')
    ids(['HD-2402'])
    search.fill('')
    ids(['HD-2402', 'HD-2401'])

    choose('HD-2401')
    expect(page.locator('#copyReply')).to_be_enabled()
    expect(page.locator('#stepProgress')).to_have_text('1 of 4 done')
    use(page.get_by_role('button', name='Step 2 fixed it'))
    ids(['HD-2402'])
    expect(count).to_have_text('1')
    expect(page.locator('#copyReply')).to_be_disabled()
    next_unfinished = page.locator('#nextPlanTicket')
    expect(next_unfinished).to_have_text('Next unfinished')
    expect(next_unfinished).to_be_visible()
    expose_queue()
    search.fill('impossibleword')
    expect(next_unfinished).to_be_hidden()
    search.fill('KB-103')
    expect(next_unfinished).to_be_visible()
    use(next_unfinished)
    expect(page.locator('#ticketId')).to_have_text('HD-2402')
    expect(page.locator('#search')).to_have_value('KB-103')
    expect(page.locator('#planHeading')).to_be_focused()
    expect(page.locator('#stepProgress')).to_have_text('1 of 4 done')
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(next_unfinished).to_be_hidden()
    expose_queue()
    search.fill('')
    filter('all')
    choose('HD-2401')
    expect(row('HD-2401')).to_contain_text('To review · Fixed')
    filter('fixed')
    ids(['HD-2401'])
    expect(fixed).to_have_text('Fixed 1')
    expect(page.locator('#copyReply')).to_be_disabled()
    expose_queue()
    search.fill('FIXED Alex')
    ids(['HD-2401'])
    search.fill('Reviewed fixed Alex')
    ids([])
    use(page.get_by_role('button', name='Write the closing reply'))
    approve()
    expect(row('HD-2401')).to_contain_text('Reviewed · Fixed')
    ids(['HD-2401'])
    filter('resume')
    ids([])
    search.fill('')
    ids(['HD-2402'])

    # Undoing the fix removes it from the exact fixed queue and locks review.
    filter('fixed')
    search.fill('')
    ids(['HD-2401'])
    use(page.get_by_role('button', name='Step 2 fixed it'))
    ids([])
    expect(fixed).to_have_text('Fixed 0')
    expect(page.locator('#tickets')).to_contain_text('No tickets marked fixed.')
    expect(fixed).to_be_visible()
    filter('all')
    expect(fixed).to_be_hidden()
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    expect(page.locator('#copyReply')).to_be_disabled()
    search.fill('2/4 Alex')
    ids(['HD-2401'])
    filter('resume')
    ids(['HD-2401'])
    search.fill('')
    ids(['HD-2402','HD-2401'])
    expect(count).to_have_text('2')
    expect(row('HD-2401')).to_contain_text('To review · 2/4')
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(page.locator('#nextStep')).to_have_attribute('aria-label', 'Next step: step 3, See if it got an address')

    # Exhausted steps require a handoff, not a claim that one was sent.
    check(3);check(4)
    ids(['HD-2402'])
    expect(count).to_have_text('1')
    filter('all')
    expect(row('HD-2401')).to_contain_text('To review · Pass on')
    search.fill('pass on')
    ids(['HD-2401','HD-2402'])
    filter('urgent')
    ids(['HD-2402'])
    filter('all')
    search.fill('reviewed pass on Alex')
    ids([])
    use(page.get_by_role('button', name="Write handoff reply"))
    approve()
    expect(row('HD-2401')).to_contain_text('Reviewed · Pass on')
    ids(['HD-2401'])
    search.fill('')
    filter('resume')
    ids(['HD-2402'])
    expect(next_unfinished).to_be_visible()
    use(next_unfinished)
    expect(page.locator('#ticketId')).to_have_text('HD-2402')
    expect(page.locator('#stepProgress')).to_have_text('1 of 4 done')
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(next_unfinished).to_be_hidden()
    filter('all')
    choose('HD-2401')
    expect(page.locator('#copyReply')).to_be_enabled()
    expect(page.locator('#stepProgress')).to_have_text('4 of 4 done')
    filter('resume')

    # Reset and correction clear only the selected case's progress.
    use(page.locator('#removeTicket'))
    use(page.locator('#confirmRemove'))
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    ids(['HD-2402'])
    choose('HD-2402')
    expect(page.locator('#stepProgress')).to_have_text('1 of 4 done')
    page.locator('#title').fill('Updated fictional safety ticket')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expose_queue()
    ids([])
    expect(count).to_have_text('0')
    expect(page.locator('#tickets')).to_contain_text('No started plans to resume.')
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
                        for width, height in ((1440, 1060), (390, 844), (320, 720)):
                            with browser.new_context(viewport={'width': width, 'height': height}, color_scheme='dark' if width == 320 else 'light',
                                reduced_motion='reduce', has_touch=width < 500, is_mobile=width < 500) as context:
                                exercise(context.new_page(), url, width < 500)
                finally:
                    browser.close()
                print('PASS', engine, 'local/public phone/desktop unfinished progress filter, search, outcome and review isolation')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
