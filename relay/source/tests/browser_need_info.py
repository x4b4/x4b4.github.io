"""Find unanswered clarification plans without treating reply approval as resolution."""
from playwright.sync_api import expect


def exercise(page, url, touch=False):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))

    def use(node, key='Enter'):
        if touch:
            node.tap()
        else:
            node.focus()
            page.keyboard.press(key)

    def expose_queue():
        toggle = page.locator('#queueToggle')
        if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
            use(toggle)

    def new(title):
        use(page.locator('#newTicket'))
        page.locator('#title').fill(title)
        use(page.locator('#analyze'))
        expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
        return page.locator('#ticketId').inner_text()

    def pick(id):
        expose_queue()
        use(page.locator(f'[data-ticket-id="{id}"]'))
        expect(page.locator('#ticketId')).to_have_text(id)

    def ids(expected):
        expose_queue()
        rows = page.locator('#tickets .ticket')
        expect(rows).to_have_count(len(expected))
        assert rows.evaluate_all('rows => rows.map(row => row.dataset.ticketId)') == expected

    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    expose_queue()
    pill = page.locator('[data-filter="info"]')
    expect(pill).to_be_hidden()
    normal = new('Help')
    expect(page.locator('.result-top')).to_contain_text('Need more info')
    other = new('Something is wrong')
    expect(page.locator('.result-top')).to_contain_text('Need more info')
    safety = new('Swollen battery')
    expect(page.locator('.result-top')).to_contain_text('Hand this off')
    expose_queue()
    expect(pill).to_have_text('Need info 2')
    use(pill)
    ids([other, normal])
    next_plan = page.locator('#nextPlanTicket')
    expect(next_plan).to_have_text('Next clarification')
    expect(next_plan).to_be_visible()
    # The selected safety plan isn't in this queue; the shortcut opens its first match.
    use(next_plan)
    expect(page.locator('#ticketId')).to_have_text(other)
    expect(page.locator('#planHeading')).to_be_focused()
    expect(page.locator('#copyReply')).to_be_disabled()
    use(next_plan)
    expect(page.locator('#ticketId')).to_have_text(normal)
    expect(next_plan).to_be_hidden()
    use(page.locator('#reviewCheck'), 'Space')
    use(page.locator('#markReview'))
    expect(page.locator('#copyReply')).to_be_enabled()
    ids([other, normal])
    expect(page.locator(f'[data-ticket-id="{normal}"]')).to_contain_text('Reviewed · Need info')
    search = page.locator('#search')
    search.fill('reviewed need info')
    ids([normal])
    # A search-filtered jump returns to the already approved plan unchanged.
    pick(normal)
    expect(next_plan).to_be_hidden()
    expose_queue()
    search.fill('')
    pick(other)
    expose_queue()
    search.fill('missing match')
    expect(next_plan).to_be_hidden()
    search.fill('reviewed need info')
    expect(next_plan).to_be_visible()
    use(next_plan)
    expect(page.locator('#ticketId')).to_have_text(normal)
    expect(page.locator('#planHeading')).to_be_focused()
    expect(page.locator('#copyReply')).to_be_enabled()
    expect(next_plan).to_be_hidden()
    expose_queue()
    search.fill('')
    # Exhaustion retains the existing handoff priority and invalidates approval.
    steps = page.locator('.step-check')
    assert steps.count() > 0
    for step in steps.all():
        use(step, 'Space')
    expect(page.locator('#copyReply')).to_be_disabled()
    ids([other])
    expect(pill).to_have_text('Need info 1')
    expect(page.locator('[data-filter="handoff"]')).to_have_text('Hand off 2')
    use(steps.last, 'Space')
    ids([other, normal])
    # Corrections require a new plan, not a reviewed stale answer.
    if page.locator('#backToTicket').is_visible():
        use(page.locator('#backToTicket'))
    page.locator('#title').fill('Printer paper jam')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    ids([other])
    pick(other)
    if page.locator('#backToTicket').is_visible():
        use(page.locator('#backToTicket'))
    page.locator('#title').fill('Printer paper jam')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    ids([])
    expect(pill).to_be_visible()
    expect(pill).to_have_text('Need info 0')
    expect(page.locator('#tickets')).to_contain_text('No tickets need more info.')
    use(page.locator('[data-filter="all"]'))
    expect(pill).to_be_hidden()
    # The safety ticket and its unapproved reply remain unchanged.
    pick(safety)
    expect(page.locator('.result-top')).to_contain_text('Hand this off')
    expect(page.locator('#copyReply')).to_be_disabled()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
