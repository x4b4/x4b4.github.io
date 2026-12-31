"""Find recorded fixes and browse them without changing reply approval."""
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

    def ids(expected):
        expose_queue()
        rows = page.locator('#tickets .ticket')
        expect(rows).to_have_count(len(expected))
        assert rows.evaluate_all('rows => rows.map(row => row.dataset.ticketId)') == expected

    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    expect(page.locator('[data-filter="fixed"]')).to_be_hidden()
    use(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    use(page.get_by_role('button', name='Step 2 fixed it', exact=True))
    expect(page.locator('#copyReply')).to_be_disabled()
    use(page.locator('#reviewCheck'), 'Space')
    use(page.locator('#markReview'))
    expect(page.locator('#copyReply')).to_be_enabled()

    expose_queue()
    use(page.locator('#newTicket'))
    page.locator('#title').fill('Fictional internet connection not working')
    use(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    custom = page.locator('#ticketId').inner_text()
    use(page.get_by_role('button', name='Step 3 fixed it', exact=True))
    expect(page.locator('#copyReply')).to_be_disabled()

    expose_queue()
    fixed = page.locator('[data-filter="fixed"]')
    expect(fixed).to_have_text('Fixed 2')
    use(fixed)
    ids([custom, 'HD-2401'])
    next_plan = page.locator('#nextPlanTicket')
    expect(next_plan).to_have_text('Next fixed')
    search = page.locator('#search')
    search.fill('missing match')
    ids([])
    expect(next_plan).to_be_hidden()
    search.fill('reconnecting')
    ids(['HD-2401'])
    expect(next_plan).to_be_visible()
    use(next_plan)
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    expect(page.locator('#planHeading')).to_be_focused()
    expect(page.locator('#copyReply')).to_be_enabled()
    expect(next_plan).to_be_hidden()

    expose_queue()
    expect(search).to_have_value('reconnecting')
    search.fill('new address')
    ids([custom])
    use(next_plan)
    expect(page.locator('#ticketId')).to_have_text(custom)
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(next_plan).to_be_hidden()
    use(page.get_by_role('button', name='Step 3 fixed it — undo', exact=True))
    ids([])
    expect(fixed).to_have_text('Fixed 1')
    expect(page.locator('#copyReply')).to_be_disabled()
    search.fill('')
    ids(['HD-2401'])
    use(next_plan)
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    expect(page.locator('#copyReply')).to_be_enabled()
    expect(next_plan).to_be_hidden()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
