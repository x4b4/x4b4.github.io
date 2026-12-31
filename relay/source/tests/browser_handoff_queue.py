"""Find handoff work without treating an approved draft as sent."""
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
        queue = page.locator('#tickets .ticket')
        expect(queue).to_have_count(len(expected))
        assert queue.evaluate_all('(rows) => rows.map(r => r.dataset.ticketId)') == expected

    def analyze():
        use(page.locator('#analyze'))
        expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')

    def check(n):
        use(page.get_by_role('checkbox', name=f'Step {n} done'), 'Space')

    def approve():
        use(page.locator('#reviewCheck'), 'Space')
        use(page.locator('#markReview'))
        expect(page.locator('#copyReply')).to_be_enabled()

    page.goto(url)
    expose_queue()
    pill = page.locator('[data-filter="handoff"]')
    expect(pill).to_be_hidden()
    search = page.locator('#search')
    search.fill('urgent accounting')
    ids(['HD-2402'])
    search.fill('urgent')
    ids(['HD-2402','HD-2404','HD-2411'])
    search.fill('')
    analyze()
    for n in range(1, 4):
        check(n)
        assert pill.get_attribute('hidden') is not None
    check(4)
    expose_queue()
    expect(pill).to_be_visible()
    expect(pill).to_have_text('Hand off 1')
    filter('handoff')
    ids(['HD-2401'])
    expect(row('HD-2401')).to_contain_text('To review · Pass on')
    expect(page.locator('#nextPlanTicket')).to_be_hidden()  # only one match
    approve()
    ids(['HD-2401'])
    expect(row('HD-2401')).to_contain_text('Reviewed · Pass on')
    filter('all')
    choose('HD-2402')
    analyze()
    expect(page.locator('#result')).to_contain_text('Possible security incident')
    expect(page.locator('#stepProgress')).to_have_text('0 of 4 done')
    filter('handoff')
    expect(pill).to_have_text('Hand off 2')
    ids(['HD-2402','HD-2401'])
    expect(row('HD-2402')).to_contain_text('To review · Pass on')
    check(1)
    ids(['HD-2402','HD-2401'])
    # Partial work and reply approval must not hide the immediate handoff.
    expect(row('HD-2402')).to_contain_text('To review · Pass on')
    expect(row('HD-2402').locator('.ticket-dot')).to_have_class('ticket-dot urgent')
    approve()
    expect(row('HD-2402')).to_contain_text('Reviewed · Pass on')
    expect(row('HD-2402').locator('.ticket-dot')).to_have_class('ticket-dot urgent')
    next_handoff = page.locator('#nextPlanTicket')
    expect(next_handoff).to_have_text('Next handoff')
    expect(next_handoff).to_have_attribute('aria-label', 'Next matching handoff plan')
    expect(next_handoff).to_be_visible()
    urgent_reply = page.locator('#draft').input_value()
    use(next_handoff)
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    expect(page.locator('#planHeading')).to_be_focused()
    expect(page.locator('#copyReply')).to_be_enabled()
    expect(page.locator('#stepProgress')).to_have_text('4 of 4 done')
    expect(next_handoff).to_be_hidden()  # last item; no automatic wrap
    choose('HD-2402')
    expect(page.locator('#draft')).to_have_value(urgent_reply)
    expect(page.locator('#copyReply')).to_be_enabled()
    expect(page.locator('#stepProgress')).to_have_text('1 of 4 done')
    use(page.locator('#reviewCheck'), 'Space')
    expect(page.locator('#copyReply')).to_be_disabled()
    expose_queue()
    page.locator('#search').fill('no-match')
    ids([])
    expect(next_handoff).to_be_hidden()
    page.locator('#search').fill('KB-103')
    ids(['HD-2402'])
    expect(next_handoff).to_be_hidden()
    page.locator('#search').fill('Alex')
    ids(['HD-2401'])
    expect(next_handoff).to_be_visible()  # current ticket outside filter
    use(next_handoff)
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    expect(page.locator('#planHeading')).to_be_focused()
    expect(page.locator('#search')).to_have_value('Alex')
    expect(next_handoff).to_be_hidden()
    expose_queue()
    page.locator('#search').fill('')
    ids(['HD-2402','HD-2401'])
    expect(next_handoff).to_be_hidden()
    expect(page.locator('#copyReply')).to_be_enabled()
    check(4)
    ids(['HD-2402'])
    expect(next_handoff).to_be_visible()  # selected plan left this queue
    expect(page.locator('#copyReply')).to_be_disabled()
    use(page.get_by_role('button', name='Step 2 fixed it'))
    ids(['HD-2402'])
    choose('HD-2402')
    expect(page.locator('#stepProgress')).to_have_text('1 of 4 done')
    expect(page.locator('#copyReply')).to_be_disabled()
    # All recorded safety checks still mean hand off immediately. Do not
    # replace the specific security directions with a generic late reply.
    draft = page.locator('#draft')
    assert "don't share any codes" in urgent_reply
    for n in range(2, 5):
        check(n)
    expect(page.locator('#stepProgress')).to_have_text('4 of 4 done')
    expect(page.locator('#outcome')).to_contain_text('Hand off right away')
    expect(page.get_by_role('button', name='Write handoff reply')).to_have_count(0)
    expect(draft).to_have_value(urgent_reply)
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(page.locator('#handoff')).to_have_attribute('open', '')
    ids(['HD-2402'])
    approve()
    expect(draft).to_have_value(urgent_reply)
    check(4)
    expect(draft).to_have_value(urgent_reply)
    expect(page.locator('#copyReply')).to_be_disabled()
    use(page.locator('#removeTicket'))
    use(page.locator('#confirmRemove'))
    expose_queue()
    expect(pill).to_have_text('Hand off 0')
    expect(pill).to_have_attribute('aria-pressed','true')
    ids([])
    expect(page.locator('#tickets')).to_contain_text('No plans to hand off.')
    filter('all')
    expect(pill).to_be_hidden()
    choose('HD-2401')
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(page.locator('#outcome strong')).to_have_text('Fixed in step 2')

    # A normal-urgency title-only hazard still keeps its immediate safety
    # reply, including any analyst edit, through completion and review.
    use(page.locator('#newTicket'))
    page.locator('#title').fill('Swollen battery')
    expose_queue()
    search.fill('urgent swollen')
    ids([])
    search.fill('')
    analyze()
    expose_queue()
    search.fill('urgent plan swollen')
    ids(['HD-C01'])
    expect(row('HD-C01')).to_contain_text('Urgent plan')
    search.fill('')
    safe_reply = draft.input_value()
    assert 'Please stop using the computer.' in safe_reply
    expect(page.locator('#result')).to_contain_text('Possible safety hazard')
    edited = safe_reply + ' Fictional observation.'
    draft.fill(edited)
    for n in range(1, page.locator('.step-check').count() + 1):
        check(n)
    expect(page.locator('#outcome')).to_contain_text('Hand off right away')
    expect(page.get_by_role('button', name='Write handoff reply')).to_have_count(0)
    expect(draft).to_have_value(edited)
    expect(page.locator('#copyReply')).to_be_disabled()
    approve()
    expect(draft).to_have_value(edited)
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
                print('PASS', engine, 'local/public phone/desktop handoff queue, safety, search and review isolation')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
