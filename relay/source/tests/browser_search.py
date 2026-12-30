"""Real-browser checks for word search, filters and keyboard use."""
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
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    if page.locator('#queueToggle').is_visible():
        page.locator('#queueToggle').click()
    search = page.locator('#search')
    search.fill('  PRINTER   operations  ')
    matches = page.locator('#tickets .ticket')
    expect(matches).to_have_count(1)
    expect(matches.first).to_contain_text('HD-2406')
    expect(page.locator('#queueCount')).to_have_text('1/20')
    expect(page.locator('#queueCountStatus')).to_have_text('1 of 20 tickets shown')
    expect(page.locator('#clearQueueFilters')).to_be_hidden()
    search.fill('Alex internet')
    expect(matches).to_have_count(1)
    expect(matches.first).to_contain_text('HD-2401')
    page.locator('[data-filter="urgent"]').click()
    expect(matches).to_have_count(0)
    expect(page.locator('#queueCount')).to_have_text('0/20')
    expect(page.locator('#queueCountStatus')).to_have_text('0 of 20 tickets shown')
    reset = page.locator('#clearQueueFilters')
    expect(reset).to_be_visible()
    reset.focus()
    page.keyboard.press('Enter')
    expect(search).to_be_focused()
    expect(search).to_have_value('')
    expect(page.locator('[data-filter="all"]')).to_have_attribute('aria-pressed','true')
    expect(matches).to_have_count(20)
    expect(page.locator('#queueCount')).to_have_text('20')
    expect(reset).to_be_hidden()
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    search.fill('Alex internet')
    expect(matches).to_have_count(1)
    search.fill('Alex impossibleword')
    expect(page.locator('#tickets')).to_contain_text('No tickets match')
    expect(reset).to_be_visible()
    reset.click()
    expect(matches).to_have_count(20)
    expect(reset).to_be_hidden()
    search.fill('  ')
    expect(matches).to_have_count(20)
    search.fill('operations printer')
    matches.first.focus()
    page.keyboard.press('Enter')
    expect(page.locator('#ticketId')).to_have_text('HD-2406')
    def open_guides():
        toggle = page.locator('#toolsToggle')
        if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
            toggle.click()
        page.locator('#kbButton').click()
    open_guides()
    guides = page.locator('#kbArticles .dialog-article')
    expect(guides).to_have_count(21)
    expect(page.locator('#kbMatchCount')).to_have_text('21 guides')
    guide_search = page.locator('#kbSearch')
    guide_rows = guides.locator('summary')
    expect(guide_search).to_be_focused()
    page.keyboard.press('Enter')
    expect(guide_rows.first).to_be_focused()
    expect(guides.first).not_to_have_attribute('open', '')
    page.keyboard.press('ArrowDown')
    expect(guide_rows.nth(1)).to_be_focused()
    page.keyboard.press('End')
    expect(guide_rows.last).to_be_focused()
    page.keyboard.press('ArrowDown')
    expect(guide_rows.last).to_be_focused()
    page.keyboard.press('Home')
    expect(guide_rows.first).to_be_focused()
    page.keyboard.press('ArrowUp')
    expect(guide_search).to_be_focused()
    page.keyboard.press('ArrowUp')
    expect(guide_rows.last).to_be_focused()
    page.keyboard.press('Home')
    page.keyboard.press('ArrowUp')
    expect(guide_search).to_be_focused()
    # Exact wording from summary, step meanings and handoff conditions is searchable.
    for query, guide_id in (('surprise prompts','KB-103'), ('catch fire','KB-119'),
                            ('169.254 means','KB-101'), ('BURNT smells','KB-119'),
                            ('fails twice','KB-116'), ('backups are failing','KB-115')):
        guide_search.fill(query)
        expect(guides).to_have_count(1)
        expect(guides.first).to_have_attribute('data-guide-id', guide_id)
        expect(page.locator('#kbMatchCount')).to_have_text('1 of 21 guides')
        expect(guide_search).to_be_focused()
        expect(page.locator('#ticketId')).to_have_text('HD-2406')
        expect(page.locator('#analysisStatus')).to_have_text('READY')
    guide_search.fill('  spooler  KB-106 ')
    expect(guides).to_have_count(1)
    expect(guides.first).to_contain_text('KB-106')
    expect(page.locator('#kbMatchCount')).to_have_text('1 of 21 guides')
    guide_search.fill('KB-106 impossibleword')
    expect(page.locator('#kbArticles')).to_contain_text('No guides match')
    expect(page.locator('#kbMatchCount')).to_have_text('0 of 21 guides')
    page.keyboard.press('Enter')
    expect(guide_search).to_be_focused()
    guide_search.fill('KB-106 spooler')
    page.keyboard.press('Shift+Enter')
    expect(guide_search).to_be_focused()
    expect(guides.first).not_to_have_attribute('open', '')
    page.keyboard.press('Enter')
    expect(guide_rows.first).to_be_focused()
    expect(guides.first).to_have_attribute('open', '')
    expect(page.locator('#ticketId')).to_have_text('HD-2406')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    # A refined search and reopening the library preserve the reading state.
    page.locator('#kbSearch').fill('KB-106 impossibleword')
    expect(guides).to_have_count(0)
    page.locator('#kbSearch').fill('KB-106 spooler')
    expect(guides.first).to_have_attribute('open', '')
    page.locator('#closeKb').focus()
    page.keyboard.press('Enter')
    expect(page.locator('#kbDialog')).to_be_hidden()
    open_guides()
    expect(page.locator('#kbSearch')).to_have_value('KB-106 spooler')
    expect(guides.first).to_have_attribute('open', '')
    page.get_by_role('button', name='Use this guide').click()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(page.locator('#result')).to_contain_text('KB-106')
    expect(page.locator('#copyReply')).to_be_disabled()
    # The library rebuilds current-ticket actions rather than remembering an old action.
    open_guides()
    expect(page.locator('#kbSearch')).to_have_value('KB-106 spooler')
    expect(guides.first).to_have_attribute('open', '')
    expect(guides.first.get_by_role('button')).to_have_count(0)
    guides.first.locator('summary').click()
    expect(guides.first).not_to_have_attribute('open', '')
    page.locator('#closeKb').click()
    open_guides()
    expect(guides.first).not_to_have_attribute('open', '')
    page.locator('#closeKb').click()
    # Browsing a different guide must not replace this plan.
    open_guides()
    guide_search.fill('KB-120')
    page.keyboard.press('Enter')
    expect(guide_rows.first).to_be_focused()
    expect(guides.first).to_have_attribute('open', '')
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(page.locator('#source-KB-106')).to_have_count(1)
    page.locator('#closeKb').click()
    # Guide citations preserve the exact step, focus and progress.
    first_step = page.get_by_role('checkbox', name='Step 1 done')
    first_step.check()
    progress = page.locator('#stepProgress').inner_text()
    cites = page.get_by_role('button', name='Open guide KB-106', exact=True)
    back = page.locator('#return-KB-106')
    expect(back).to_be_hidden()
    cites.nth(0).focus()
    page.keyboard.press('Enter')
    expect(page.locator('#source-KB-106 summary')).to_be_focused()
    expect(back).to_have_text('Back to step 1')
    back.focus()
    page.keyboard.press('Enter')
    expect(cites.nth(0)).to_be_focused()
    expect(back).to_be_hidden()
    cites.nth(1).click()
    expect(back).to_have_text('Back to step 2')
    back.click()
    expect(cites.nth(1)).to_be_focused()
    expect(back).to_be_hidden()
    expect(first_step).to_be_checked()
    expect(page.locator('#stepProgress')).to_have_text(progress)
    expect(page.locator('#copyReply')).to_be_disabled()
    # Clearing an empty queue search must not reset the open plan or lose progress.
    reply = page.locator('#draft').input_value()
    toggle = page.locator('#queueToggle')
    if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
        toggle.click()
    search.fill('impossibleword')
    expect(reset).to_be_visible()
    if page.evaluate('navigator.maxTouchPoints > 0'):
        reset.tap()
    else:
        reset.click()
    expect(search).to_have_value('')
    expect(page.locator('#ticketId')).to_have_text('HD-2406')
    expect(first_step).to_be_checked()
    expect(page.locator('#stepProgress')).to_have_text(progress)
    expect(page.locator('#draft')).to_have_value(reply)
    expect(page.locator('#copyReply')).to_be_disabled()
    # An observation in a note is searchable, without exposing it in the queue
    # or sending it anywhere. All of this happens in the existing session.
    requests = []
    page.on('request', lambda request: requests.append(request.url))
    expect(search).to_have_accessible_name('Search tickets, status, notes and guides')
    # Notes follow the checklist and precede the handoff and reply.
    assert page.evaluate("""() => {
        const notes = document.querySelector('.notes-details');
        return [document.querySelector('.steps'), notes, document.querySelector('#handoff'), document.querySelector('.review')]
            .every((node, index, nodes) => index === 0 || Boolean(nodes[index - 1].compareDocumentPosition(node) & Node.DOCUMENT_POSITION_FOLLOWING));
    }""")
    summary = page.locator('.notes-details summary')
    expect(page.locator('#analystNotes')).to_be_hidden()
    if page.evaluate('navigator.maxTouchPoints > 0'):
        summary.tap()
    else:
        summary.focus()
        page.keyboard.press('Enter')
    notes = page.locator('#analystNotes')
    expect(notes).to_be_visible()
    notes.fill('Fictional observation: spooler-failure-123')
    assert 'Fictional observation: spooler-failure-123' in page.locator('#handoffText').input_value()
    page.locator('#reviewCheck').check()
    page.locator('#markReview').click()
    expect(page.locator('#copyReply')).to_be_enabled()
    search.fill('OPERATIONS   SPOOLER-FAILURE-123')
    expect(matches).to_have_count(1)
    expect(matches.first).to_contain_text('HD-2406')
    expect(matches.first).not_to_contain_text('spooler-failure-123')
    page.locator('[data-filter="reviewed"]').click()
    expect(matches).to_have_count(1)
    # The same reset stays available for successful combined filters. It sits
    # with the filter pills, not below the scrollable ticket list.
    expect(reset).to_be_visible()
    assert reset.evaluate("node => node.parentElement.id === 'filters'")
    assert reset.get_attribute('aria-pressed') is None
    if page.evaluate('navigator.maxTouchPoints > 0'):
        reset.tap()
    else:
        reset.focus()
        page.keyboard.press('Enter')
    expect(search).to_be_focused()
    expect(search).to_have_value('')
    expect(page.locator('[data-filter="all"]')).to_have_attribute('aria-pressed','true')
    expect(matches).to_have_count(20)
    expect(reset).to_be_hidden()
    expect(page.locator('#ticketId')).to_have_text('HD-2406')
    expect(first_step).to_be_checked()
    expect(page.locator('#stepProgress')).to_have_text(progress)
    expect(page.locator('#draft')).to_have_value(reply)
    expect(page.locator('#copyReply')).to_be_enabled()
    expect(page.locator('#analystNotes')).to_have_value('Fictional observation: spooler-failure-123')
    search.fill('OPERATIONS   SPOOLER-FAILURE-123')
    page.locator('[data-filter="reviewed"]').click()
    expect(matches).to_have_count(1)
    notes.fill('Updated fictional observation')
    assert 'Updated fictional observation' in page.locator('#handoffText').input_value()
    expect(matches).to_have_count(0)
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(page.locator('#exportJson')).to_be_disabled()
    expect(page.locator('#exportMd')).to_be_disabled()
    page.locator('[data-filter="pending"]').click()
    search.fill('operations updated fictional observation')
    expect(matches).to_have_count(1)
    matches.first.focus()
    page.keyboard.press('Enter')
    expect(page.locator('#ticketId')).to_have_text('HD-2406')
    expect(page.locator('#analystNotes')).to_have_value('Updated fictional observation')
    expect(page.locator('#copyReply')).to_be_disabled()
    # The plan-to-queue shortcut preserves the filter, search, notes and steps.
    back_to_queue = page.get_by_role('button', name='Back to ticket list')
    if page.viewport_size['width'] <= 1200:
        expect(back_to_queue).to_be_visible()
        if page.evaluate('navigator.maxTouchPoints > 0'):
            back_to_queue.tap()
        else:
            back_to_queue.focus()
            page.keyboard.press('Enter')
        expect(page.locator('#queueToggle')).to_have_attribute('aria-expanded', 'true')
        expect(matches.first).to_be_focused()
        expect(matches.first).to_be_in_viewport()
        expect(search).to_have_value('operations updated fictional observation')
        expect(page.locator('[data-filter="pending"]')).to_have_attribute('aria-pressed', 'true')
        expect(page.locator('#stepProgress')).to_have_text(progress)
        expect(first_step).to_be_checked()
        expect(page.locator('#draft')).to_have_value(reply)
        expect(page.locator('#copyReply')).to_be_disabled()
        # If the open ticket is outside the filter, land at the queue heading.
        search.fill('impossibleword')
        back_to_queue.focus()
        page.keyboard.press('Enter')
        expect(page.locator('#queueHeading')).to_be_focused()
        expect(page.locator('#queueHeading')).to_be_in_viewport()
        expect(matches).to_have_count(0)
        expect(page.locator('#ticketId')).to_have_text('HD-2406')
        expect(page.locator('#analystNotes')).to_have_value('Updated fictional observation')
        expect(page.locator('#stepProgress')).to_have_text(progress)
        expect(page.locator('#copyReply')).to_be_disabled()
    else:
        expect(back_to_queue).to_be_hidden()
    assert not requests, requests
    # Returning to a ticket preserves the panels it used, without changing
    # another ticket's defaults or reopening a normal handoff you closed.
    def use(control):
        if page.evaluate('navigator.maxTouchPoints > 0'):
            control.tap()
        else:
            control.focus()
            page.keyboard.press('Enter')
    def pick(ticket_id):
        if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
            use(toggle)
        page.locator('[data-filter="all"]').click()
        search.fill(ticket_id)
        use(matches.first)
        expect(page.locator('#ticketId')).to_have_text(ticket_id)
    expect(notes).to_be_visible()
    handoff = page.locator('#handoff summary')
    expect(page.locator('#handoffText')).to_be_hidden()
    use(handoff)
    expect(page.locator('#handoffText')).to_be_visible()
    pick('HD-2402')
    page.locator('#analyze').click()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(page.locator('#result')).to_contain_text('Possible security incident')
    expect(notes).to_be_hidden()
    expect(page.locator('#handoffText')).to_be_visible()
    use(handoff)
    expect(page.locator('#handoffText')).to_be_hidden()
    requests.clear()  # The explicit analysis above may use the loopback API.
    pick('HD-2406')
    expect(notes).to_be_visible()
    expect(notes).to_have_value('Updated fictional observation')
    expect(page.locator('#handoffText')).to_be_visible()
    expect(first_step).to_be_checked()
    expect(page.locator('#draft')).to_have_value(reply)
    expect(page.locator('#copyReply')).to_be_disabled()
    use(summary)
    use(handoff)
    expect(notes).to_be_hidden()
    expect(page.locator('#handoffText')).to_be_hidden()
    pick('HD-2402')
    expect(notes).to_be_hidden()
    expect(page.locator('#handoffText')).to_be_visible()  # escalation defaults
    pick('HD-2406')
    expect(notes).to_be_hidden()
    expect(page.locator('#handoffText')).to_be_hidden()
    expect(notes).to_have_value('Updated fictional observation')
    expect(first_step).to_be_checked()
    expect(page.locator('#copyReply')).to_be_disabled()
    assert not requests, requests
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
                            with browser.new_context(viewport={'width': width, 'height': height}, reduced_motion='reduce', has_touch=width < 500, is_mobile=width < 500) as context:
                                exercise(context.new_page(), url)
                finally:
                    browser.close()
                print('PASS', engine, 'desktop/mobile, local/public, word and note search, filter, citation return, keyboard, review gate')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
