"""Check expanded synthetic evaluation results in local and public builds."""
import json
import os
import re
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import Handler
from relay.evaluate import evaluate


def exercise_benchmark_link(page, url):
    """A direct benchmark link is read-only and leaves normal Tools navigation intact."""
    errors, requests = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: requests.append(request.url))
    page.goto(url + '#test-results')
    dialog = page.locator('#evalDialog')
    expect(dialog).to_be_visible()
    expect(page.locator('#queueCount')).to_have_text('20')
    expect(page.locator('#evalCases .source')).to_have_count(52)
    expect(page.locator('#evalScope')).to_have_text('I wrote 52 fictional tickets with expected answers. These test built-in matching only, not local AI or real-world accuracy.')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(page.locator('#copyReply')).to_have_count(0)
    expected = evaluate()
    if url.startswith('file:') or url.rstrip('/').endswith('/relay'):
        expected['scope'] = expected['scope'].replace('offline deterministic', 'browser deterministic')
    assert page.evaluate('state.evaluationData') == expected
    assert dialog.evaluate('e => e.scrollWidth <= e.clientWidth + 1')

    def use(control):
        if page.evaluate('navigator.maxTouchPoints > 0'):
            control.tap()
        else:
            control.focus()
            page.keyboard.press('Enter')

    page.keyboard.press('Escape')
    expect(dialog).to_be_hidden()
    expect(page).to_have_url(re.compile(r"^[^#]+$"))
    expect(page.locator('#toolsToggle' if page.locator('#toolsToggle').is_visible() else '#evalButton')).to_be_focused()
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    # Same-document links are navigable; Back closes and Forward reopens.
    page.evaluate("location.hash = 'test-results'")
    expect(page.locator('#evalCases .source')).to_have_count(52)
    expect(dialog).to_be_visible()
    page.go_back()
    expect(dialog).to_be_hidden()
    expect(page).to_have_url(re.compile(r"^[^#]+$"))
    page.go_forward()
    expect(dialog).to_be_visible()
    expect(page.locator('#evalCases .source')).to_have_count(52)
    use(page.locator('#closeEval'))
    expect(dialog).to_be_hidden()
    expect(page).to_have_url(re.compile(r"^[^#]+$"))
    # Unknown fragments do not open a tool or import anything.
    page.goto(url + '#not-a-ticket')
    expect(dialog).to_be_hidden()
    expect(page.locator('#queueCount')).to_have_text('20')
    page.evaluate("location.hash = 'test-results'")
    expect(dialog).to_be_visible()
    expect(page.locator('#evalCases .source')).to_have_count(52)
    item = page.locator('[data-case-id="EV-06"]')
    use(item.locator('summary'))
    use(item.get_by_role('button', name='Try ticket'))
    expect(dialog).to_be_hidden()
    expect(page).to_have_url(re.compile(r"^[^#]+$"))
    expect(page.locator('#queueCount')).to_have_text('21')
    expect(page.locator('#ticketHeading')).to_be_focused()
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(page.locator('#copyReply')).to_have_count(0)
    # A normal Tools visit still returns to the same practice result.
    if page.locator('#toolsToggle').is_visible():
        use(page.locator('#toolsToggle'))
    use(page.locator('#evalButton'))
    expect(dialog).to_be_visible()
    expect(item.locator('summary')).to_be_focused()
    assert page.evaluate("location.hash === ''")
    use(page.locator('#closeEval'))
    expect(dialog).to_be_hidden()
    assert not any('/api/analyze' in request for request in requests)
    assert not [r for r in requests if r.startswith(('http:', 'https:')) and not r.startswith(url.rstrip('/')+'/')]
    assert not errors, errors
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')



def exercise_case_link(page, url, touch=False):
    """A public case link opens exactly the authored example, without importing work."""
    errors, requests = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: requests.append(request.url))
    # Check the actual UI copy path and its explicit denied-clipboard fallback
    # even on engines that do not expose a clipboard permission to Playwright.
    page.add_init_script("""Object.defineProperty(navigator, 'clipboard', {value: {
      writeText: async value => { if (window.__denyShare) throw Error('Denied'); window.__copiedCase = value; }
    }, configurable: true})""")
    def use(control):
        if touch:
            control.tap()
        else:
            control.focus()
            page.keyboard.press('Enter')
    page.goto(url + '#test-results/EV-06')
    dialog = page.locator('#evalDialog')
    expect(dialog).to_be_visible()
    expect(page.locator('#evalCases .source')).to_have_count(52)
    row = page.locator('[data-case-id="EV-06"]')
    expect(row).to_have_attribute('open', '')
    expect(row.locator('summary')).to_be_focused()
    expect(page.locator('#evalCases .source[open]')).to_have_count(1)
    expect(page.locator('#queueCount')).to_have_text('20')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(page.locator('#copyReply')).to_have_count(0)
    share = row.get_by_role('button', name='Copy link')
    use(share)
    expect(row.get_by_role('status')).to_have_text('Link copied.')
    public_link = 'https://x4b4.github.io/relay/#test-results/EV-06'
    assert page.evaluate('window.__copiedCase') == public_link
    page.evaluate('window.__denyShare = true')
    use(share)
    fallback = row.get_by_label('Public test case link')
    expect(fallback).to_be_visible()
    expect(fallback).to_have_value(public_link)
    expect(fallback).to_be_focused()
    assert fallback.evaluate('n => n.readOnly && n.value.slice(n.selectionStart, n.selectionEnd) === n.value')
    expect(row.get_by_role('status')).to_have_text('Copy this link.')

    # A new case URL within the open dialog must reveal that case, even when
    # the existing search or issue filter would hide it. No new run is needed.
    search = page.get_by_role('searchbox', name='Search test tickets')
    breakdown = page.locator('#evalBreakdown')
    use(breakdown.locator('summary'))
    use(breakdown.locator('[data-move="triage"]'))
    expect(page.locator('#evalClearMove')).to_have_text('Try these steps ×')
    search.fill('EV-01')
    page.locator('#evalFailed').check()
    expect(page.locator('#evalCases .source')).to_have_count(0)
    page.evaluate("location.hash = 'test-results/EV-52'")
    other = page.locator('[data-case-id="EV-52"]')
    expect(other).to_have_attribute('open', '')
    expect(other.locator('summary')).to_be_focused()
    expect(search).to_have_value('')
    expect(page.locator('#evalFailed')).not_to_be_checked()
    expect(page.locator('#evalClearMove')).to_be_hidden()
    expect(breakdown.locator('[aria-pressed="true"]')).to_have_count(0)
    expect(page.locator('#evalCases .source')).to_have_count(52)
    page.go_back()
    expect(row.locator('summary')).to_be_focused()
    page.go_forward()
    expect(other.locator('summary')).to_be_focused()
    page.evaluate("location.hash = 'test-results/EV-99'")
    expect(page.locator('#evalCount')).to_contain_text('Test case not found')
    expect(search).to_be_focused()
    expect(page.locator('#evalCases .source')).to_have_count(52)
    page.evaluate("location.hash = 'test-results/not-a-case'")
    expect(dialog).to_be_hidden()
    expect(page.locator('#queueCount')).to_have_text('20')
    assert page.evaluate("location.hash === '#test-results/not-a-case'")
    page.evaluate("location.hash = 'test-results/EV-06'")
    expect(dialog).to_be_visible()
    expect(row).to_have_attribute('open', '')
    use(row.get_by_role('button', name='Try ticket'))
    expect(dialog).to_be_hidden()
    expect(page).to_have_url(re.compile(r"^[^#]+$"))
    expect(page.locator('#queueCount')).to_have_text('21')
    expect(page.locator('#ticketHeading')).to_be_focused()
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(page.locator('#copyReply')).to_have_count(0)
    # Opening the normal tool after Try still resumes its source case.
    if page.locator('#toolsToggle').is_visible():
        use(page.locator('#toolsToggle'))
    use(page.locator('#evalButton'))
    expect(row.locator('summary')).to_be_focused()
    expect(row).to_have_attribute('open', '')
    assert page.evaluate("location.hash === ''")
    use(page.locator('#closeEval'))
    expect(dialog).to_be_hidden()
    assert not any('/api/analyze' in request for request in requests)
    assert not [r for r in requests if r.startswith(('http:', 'https:')) and not r.startswith(url.rstrip('/')+'/')]
    assert not errors, errors
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')

def exercise(page, url):
    errors, outgoing = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: outgoing.append(request.url)
            if request.url.startswith(('http://', 'https://')) and not request.url.startswith(url + '/') else None)
    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    # Preserve an existing reviewed draft while trying a new fictional case.
    page.locator('#analyze').click()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    draft = 'Keep this fictional reply.'
    page.locator('#draft').fill(draft)
    page.locator('#reviewCheck').check()
    page.locator('#markReview').click()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEWED')
    if page.locator('#toolsToggle').is_visible():
        page.locator('#toolsToggle').click()
    page.locator('#evalButton').click()
    expect(page.locator('#evalCases .source')).to_have_count(52)
    expect(page.locator('#evalScope')).to_have_text('I wrote 52 fictional tickets with expected answers. These test built-in matching only, not local AI or real-world accuracy.')
    # A compact disclosure shows exact expected-decision denominators for the
    # whole fictional benchmark, not just the current filtered result list.
    breakdown = page.locator('#evalBreakdown')
    move_rows = page.locator('#evalBreakdownRows li')
    def moves():
        return [(row.locator('span').inner_text(), row.locator('strong').inner_text()) for row in move_rows.all()]
    full_moves = [('Hand it off', '11/11'), ('Ask for more info', '2/2'), ('Try these steps', '39/39')]
    expect(breakdown).to_be_visible()
    expect(breakdown.locator('.info')).to_be_hidden()
    disclosure = breakdown.locator('summary')
    assert disclosure.bounding_box()['height'] >= 44
    if page.evaluate('navigator.maxTouchPoints > 0'):
        disclosure.tap()
    else:
        disclosure.focus()
        page.keyboard.press('Enter')
    expect(breakdown.locator('.info')).to_be_visible()
    expect(breakdown.locator('.info p')).to_have_text('Expected next move · matched / tested (fictional cases)')
    assert moves() == full_moves
    assert sum(int(result.split('/')[1]) for _, result in moves()) == evaluate()['total']
    assert page.locator('#evalDialog').evaluate('e => e.scrollWidth <= e.clientWidth + 1')

    # Rows are 44px native toggle buttons. Their counts remain global and
    # filtering uses the expected (never actual) decision.
    def use_move(control):
        if page.evaluate('navigator.maxTouchPoints > 0'):
            control.tap()
        else:
            control.focus()
            page.keyboard.press('Enter')
    def move(key):
        return breakdown.locator(f'button[data-move="{key}"]')
    def ids():
        return page.locator('#evalCases .source').evaluate_all('rows => rows.map(row => row.dataset.caseId)')
    clear = page.locator('#evalClearMove')
    expect(clear).to_be_hidden()
    assert all(button.bounding_box()['height'] >= 44 for button in breakdown.locator('button').all())
    for key, label, amount in (('escalate','Hand it off',11),('clarify','Ask for more info',2),('triage','Try these steps',39)):
        use_move(move(key))
        expect(move(key)).to_have_attribute('aria-pressed','true')
        expect(move(key)).to_be_focused()
        expect(clear).to_have_text(label + ' ×')
        expect(page.locator('#evalCount')).to_have_text(f'{amount} of 52 tickets')
        assert ids() == [row['id'] for row in evaluate()['cases'] if row['decision_expected']==key]
        assert moves() == full_moves
        expect(breakdown.locator('button[aria-pressed="true"]')).to_have_count(1)
    # Toggle the active move off; no hidden filter remains.
    use_move(move('triage'))
    expect(clear).to_be_hidden()
    expect(breakdown.locator('button[aria-pressed="true"]')).to_have_count(0)
    expect(page.locator('#evalCases .source')).to_have_count(52)
    use_move(move('clarify'))
    use_move(disclosure)
    expect(breakdown.locator('.info')).to_be_hidden()
    expect(clear).to_be_visible()  # clearable even with the disclosure collapsed
    use_move(clear)
    expect(clear).to_be_hidden()
    expect(page.locator('#evalSearch')).to_be_focused()
    expect(page.locator('#evalCases .source')).to_have_count(52)
    use_move(disclosure)
    use_move(move('triage'))
    page.locator('#evalSearch').fill('EV-06')
    expect(page.locator('#evalCases .source')).to_have_count(0)
    expect(page.locator('#evalCases')).to_contain_text('No test tickets match')
    use_move(clear)
    expect(page.locator('#evalSearch')).to_have_value('EV-06')
    expect(page.locator('#evalCases .source')).to_have_count(1)
    page.locator('#evalSearch').fill('')
    expect(page.locator('#evalCases .source')).to_have_count(52)
    assert page.locator('#evalDialog').evaluate('e => e.scrollWidth <= e.clientWidth + 1')

    first = page.locator('#evalCases .source').first
    summary = first.locator('summary')
    expect(first.locator('.info')).to_be_hidden()
    if page.evaluate('navigator.maxTouchPoints > 0'):
        summary.tap()
    else:
        summary.focus()
        page.keyboard.press('Enter')
    expect(first.locator('.info')).to_be_visible()
    expect(first.locator('.info')).to_contain_text('Guide:')
    expect(first.locator('.info')).to_contain_text('Next move:')
    expect(first.locator('.info')).to_contain_text('Step sources: All found among retrieved guides')
    expect(first.locator('.info')).to_contain_text('· matched')

    # Search exact case IDs with multiple terms across fictional text, guide names
    # and expected/actual decisions, without changing the benchmark totals.
    search = page.get_by_role('searchbox', name='Search test tickets')
    search.focus()
    if page.evaluate('navigator.maxTouchPoints > 0'):
        search.fill('EV-06 KB-103')
    else:
        page.keyboard.insert_text('EV-06 KB-103')
    expect(page.locator('#evalCount')).to_have_text('1 of 52 tickets')
    expect(page.locator('#evalCases .source summary')).to_contain_text('EV-06')
    search.fill('EV-06 authentication escalate')
    expect(page.locator('#evalCount')).to_have_text('1 of 52 tickets')
    search.fill('not-a-test-ticket-123')
    expect(page.locator('#evalCount')).to_have_text('0 of 52 tickets')
    expect(page.locator('#evalCases')).to_contain_text('No test tickets match')
    assert moves() == full_moves  # filtering cannot change any denominator
    # Download the complete benchmark despite a zero-match filter. The report
    # must not contain the independent reviewed draft or any workspace data.
    save = page.locator('#evalSave')
    expect(save).to_be_enabled()
    with page.expect_download() as event:
        if page.evaluate('navigator.maxTouchPoints > 0'):
            save.tap()
        else:
            save.focus()
            page.keyboard.press('Enter')
    result = event.value
    assert result.suggested_filename == 'relay-test-results.json'
    raw = result.path().read_text(encoding='utf-8')
    actual = json.loads(raw)
    expected = evaluate()
    if url.startswith('file:'):
        expected['scope'] = expected['scope'].replace('offline deterministic', 'browser deterministic')
    assert actual == expected, 'Export must match the complete benchmark, including scope'
    assert draft not in raw
    expect(page.locator('#evalCount')).to_have_text('0 of 52 tickets')
    search.fill('')
    expect(page.locator('#evalCases .source')).to_have_count(52)
    expect(page.locator('[data-case-id="EV-01"]')).to_have_attribute('open', '')
    expect(page.locator('#evalMetrics .eval-stat')).to_have_count(4)
    # The dialog itself must fit both viewports, even though the test list scrolls.
    assert page.locator('#evalDialog').evaluate('e => e.scrollWidth <= e.clientWidth + 1')

    # Inject an intentionally mismatched fictional result into the view only.
    # The actual planner and 52-case benchmark above were untouched.
    page.evaluate("""() => {
        const row = state.evaluationData.cases[0];
        state.evaluationData = {...state.evaluationData, cases: [
            {...row, expected:'KB-101', retrieved:['KB-102','KB-101'],
                top1:false, top3:true, decision_expected:'escalate', decision_actual:'triage',
                decision_pass:false, citations_valid:false},
            state.evaluationData.cases[1]
        ]};
        renderEvaluation();
    }""")
    page.locator('#evalFailed').check()
    assert moves() == [('Hand it off', '0/1'), ('Ask for more info', 'Not tested'), ('Try these steps', '1/1')]
    expect(move('clarify')).to_be_disabled()
    cards = page.locator('#evalCases .source')
    # The synthetic wrong handoff is found under expected escalate, not under
    # actual triage. Missing groups are disabled; denominators stay unchanged.
    use_move(move('triage'))
    expect(cards).to_have_count(0)
    expect(page.locator('#evalCases')).to_contain_text('No issues for this expected move')
    use_move(move('escalate'))
    expect(cards).to_have_count(1)
    first = cards.first
    expect(first.locator('summary')).to_contain_text('Wrong')
    expect(first.locator('.info')).to_be_visible()  # preserved through filtering
    for line in (
        'Guide: expected KB-101, picked KB-102 (expected in the top three)',
        'Next move: expected Hand it off, got Try these steps',
        'Step sources: Missing from retrieved guides',
    ):
        expect(first.locator('.info')).to_contain_text(line)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
    assert not outgoing, outgoing
    search.fill('EV-01 KB-102')
    expect(cards).to_have_count(1)  # picked guide also searchable
    search.fill('EV-02')
    expect(cards).to_have_count(0)  # search intersects issues-only
    expect(page.locator('#evalCases')).to_contain_text('No test tickets match')
    page.locator('#evalRerun').click()
    expect(search).to_have_value('EV-02')
    expect(page.locator('#evalCount')).to_have_text('0 of 52 tickets')
    assert moves() == full_moves  # new run replaces the mismatch without changing filters
    expect(breakdown.locator('.info')).to_be_visible()
    expect(move('escalate')).to_have_attribute('aria-pressed','true')
    expect(clear).to_have_text('Hand it off ×')
    search.fill('')
    expect(page.locator('#evalCases')).to_contain_text('No issues')
    # Find the urgent safety case among 52 real synthetic rows.
    page.locator('#evalFailed').uncheck()
    search.fill('EV-06')
    expect(page.locator('#evalCount')).to_have_text('1 of 52 tickets')
    safety = page.locator('#evalCases .source').filter(has_text='EV-06')
    safety.locator('summary').click()
    exact_text = safety.locator('.info p').first.inner_text()
    button = safety.get_by_role('button', name='Try ticket')
    if page.evaluate('navigator.maxTouchPoints > 0'):
        button.tap()
    else:
        button.focus()
        page.keyboard.press('Enter')
    expect(page.locator('#evalDialog')).to_be_hidden()
    expect(page.locator('#ticketHeading')).to_be_focused()
    expect(page.locator('#ticketHeading')).to_be_in_viewport()
    expect(page.locator('#ticketId')).to_have_text('HD-C01')
    expect(page.locator('#title')).to_have_value('')
    expect(page.locator('#description')).to_have_value(exact_text)
    expect(page.locator('#urgency')).to_have_value('normal')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(page.locator('#queueCount')).to_have_text('21')
    expect(page.locator('#copyReply')).to_have_count(0)
    page.locator('#analyze').click()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(page.locator('#result')).to_contain_text('Hand this off')
    expect(page.locator('#practiceComparison')).to_have_text('Practice check: guide and next move match.')
    expect(page.locator('#copyReply')).to_be_disabled()
    # The former approved draft is still available exactly as it was.
    if page.locator('#backToQueue').is_visible():
        page.locator('#backToQueue').click()
    page.locator('[data-ticket-id="HD-2401"]').click()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEWED')
    expect(page.locator('#draft')).to_have_value(draft)
    expect(page.locator('#copyReply')).to_be_enabled()
    expect(page.locator('#practiceComparison')).to_have_count(0)

    def use(control):
        if page.evaluate('navigator.maxTouchPoints > 0'):
            control.tap()
        else:
            control.focus()
            page.keyboard.press('Enter')

    # Inject a deliberately different authored expectation into the fictional
    # evaluation view only, not the planner, and try the exact normal case.
    if page.locator('#toolsToggle').is_visible():
        use(page.locator('#toolsToggle'))
    use(page.locator('#evalButton'))
    expect(page.locator('#evalCases .source')).to_have_count(1)
    expect(search).to_have_value('EV-06')
    expect(page.locator('[data-case-id="EV-06"]')).to_have_attribute('open', '')
    expect(page.locator('[data-case-id="EV-06"] summary')).to_be_focused()
    expect(clear).to_have_text('Hand it off ×')
    expect(move('escalate')).to_have_attribute('aria-pressed','true')
    search.fill('')
    expect(page.locator('#evalCases .source')).to_have_count(11)
    use_move(clear)
    expect(page.locator('#evalCases .source')).to_have_count(52)
    page.evaluate("""() => {
        state.evaluationData = {...state.evaluationData, cases: state.evaluationData.cases.map(row =>
            row.id === 'EV-01' ? {...row, expected:'KB-120',decision_expected:'escalate'} : row)};
        renderEvaluation();
    }""")
    search.fill('EV-01')
    case = page.locator('#evalCases .source').first
    if not case.locator('.info').is_visible():
        use(case.locator('summary'))
    use(case.get_by_role('button', name='Try ticket'))
    expect(page.locator('#practiceComparison')).to_have_count(0)
    use(page.locator('#analyze'))
    expect(page.locator('.plan-title')).to_have_text("Can't reach the network")
    expect(page.locator('#practiceComparison')).to_have_text('Practice check: expected KB-120 · Hand it off.')
    expect(page.locator('#copyReply')).to_be_disabled()
    # Picking the expected guide manually cannot count as a matching result.
    use(page.locator('#guidePicker summary'))
    page.locator('#guideChoice').select_option('KB-120')
    use(page.locator('#useGuide'))
    expect(page.locator('.plan-title')).to_have_text('No sound from speakers or headphones')
    expect(page.locator('#practiceComparison')).to_have_count(0)
    expect(page.locator('#copyReply')).to_be_disabled()
    use(page.locator('#analyze'))
    expect(page.locator('#practiceComparison')).to_have_text('Practice check: expected KB-120 · Hand it off.')
    page.locator('#urgency').select_option('urgent')
    use(page.locator('#analyze'))
    expect(page.locator('#practiceComparison')).to_have_count(0)
    expect(page.locator('#copyReply')).to_be_disabled()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
    assert not outgoing, outgoing


def exercise_evaluation_keyboard(page, url, touch=False):
    """Keyboard search focuses only current results and never activates Try ticket."""
    errors, requests = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: requests.append(request.url))
    page.goto(url + '#test-results')
    dialog = page.locator('#evalDialog')
    search = page.get_by_role('searchbox', name='Search test tickets')
    rows = dialog.locator('#evalCases .source')
    summaries = rows.locator('summary')
    expect(rows).to_have_count(52)
    expect(search).to_have_attribute('aria-keyshortcuts','Enter ArrowDown ArrowUp')
    expect(summaries.first).to_have_attribute('aria-keyshortcuts','ArrowDown ArrowUp Home End')

    def closed():
        expect(dialog.locator('#evalCases .source[open]')).to_have_count(0)
        expect(page.locator('#queueCount')).to_have_text('20')
        expect(page.locator('#analysisStatus')).to_have_text('READY')

    search.focus()
    page.keyboard.press('ArrowDown')
    expect(summaries.first).to_be_focused()
    page.keyboard.press('ArrowDown')
    expect(summaries.nth(1)).to_be_focused()
    page.keyboard.press('End')
    expect(summaries.last).to_be_focused()
    page.keyboard.press('Home')
    expect(summaries.first).to_be_focused()
    page.keyboard.press('ArrowUp')
    expect(search).to_be_focused()
    page.keyboard.press('ArrowUp')
    expect(summaries.last).to_be_focused()
    closed()
    search.focus()
    page.keyboard.press('Enter')  # many matches: browse, don't open
    expect(summaries.first).to_be_focused()
    closed()
    # Native summary activation is unchanged. Enter reveals details; it
    # does not activate the contained Try ticket button.
    page.keyboard.press('Enter')
    expect(rows.first).to_have_attribute('open','')
    page.keyboard.press('Enter')
    closed()

    search.fill('EV-06 KB-103')
    expect(rows).to_have_count(1)
    search.focus()
    page.keyboard.press('Home')
    expect(search).to_be_focused()
    page.keyboard.press('End')
    expect(search).to_be_focused()
    page.keyboard.press('Shift+ArrowDown')
    expect(search).to_be_focused()
    page.keyboard.press('Shift+Enter')
    expect(search).to_be_focused()
    # Held Enter or unfinished IME composition must never open a result.
    assert search.evaluate("""el => !el.dispatchEvent(new KeyboardEvent('keydown', {
        key:'Enter', repeat:true, bubbles:true, cancelable:true
    }))""")
    assert search.evaluate("""el => el.dispatchEvent(new KeyboardEvent('keydown', {
        key:'Enter', isComposing:true, bubbles:true, cancelable:true
    }))""")
    expect(search).to_be_focused()
    closed()
    page.keyboard.press('Enter')
    expect(rows.first).to_have_attribute('open','')
    single = summaries.first
    expect(single).to_be_focused()
    expect(single).to_contain_text('EV-06')
    page.keyboard.press('Tab')
    run = rows.first.get_by_role('button', name='Try ticket')
    expect(run).to_be_focused()
    page.keyboard.press('ArrowDown')
    expect(run).to_be_focused()  # inner controls aren't part of row navigation
    page.keyboard.press('Shift+Tab')
    expect(single).to_be_focused()
    page.keyboard.press('ArrowUp')
    expect(search).to_be_focused()
    expect(page.locator('#queueCount')).to_have_text('20')
    expect(page.locator('#analysisStatus')).to_have_text('READY')

    search.fill('no-authored-case-123')
    expect(rows).to_have_count(0)
    search.focus()
    page.keyboard.press('ArrowDown')
    page.keyboard.press('Enter')
    expect(search).to_be_focused()
    search.fill('')
    # Existing expected-move filters change the keyboard navigation list,
    # while the full benchmark denominator remains 52.
    breakdown = dialog.locator('#evalBreakdown')
    disclosure = breakdown.locator('summary')
    move = breakdown.locator('button[data-move="escalate"]')
    if touch:
        disclosure.tap()
        move.tap()
    else:
        disclosure.focus(); page.keyboard.press('Enter')
        move.focus(); page.keyboard.press('Enter')
    expect(rows).to_have_count(11)
    expect(dialog.locator('#evalCount')).to_have_text('11 of 52 tickets')
    search.focus()
    page.keyboard.press('ArrowDown')
    expect(summaries.first).to_be_focused()
    page.keyboard.press('End')
    expect(summaries.last).to_be_focused()
    page.keyboard.press('Home')
    expect(summaries.first).to_be_focused()
    page.keyboard.press('ArrowUp')
    expect(search).to_be_focused()
    search.fill('EV-06')
    expect(rows).to_have_count(1)
    page.keyboard.press('Enter')
    expect(summaries.first).to_be_focused()
    expect(rows.first).to_have_attribute('open','')
    expect(page.locator('#queueCount')).to_have_text('20')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    assert not any('/api/analyze' in request for request in requests)
    assert not errors, errors
    assert dialog.evaluate('e => e.scrollWidth <= e.clientWidth + 1')
    page.keyboard.press('Escape')
    expect(dialog).to_be_hidden()


def exercise_local_model_scope(page, url, touch=False):
    # A selected local model is not used by the built-in test results.
    # Stub discovery only; the actual evaluation endpoint stays in use.
    errors, requests, outgoing = [], [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: requests.append(request.url))
    page.route('**/api/models', lambda route: route.fulfill(json={
        'available': True, 'models': ['fictional:1b'], 'default': 'fictional:1b'}))
    page.route('**/api/analyze', lambda route: route.abort())
    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')

    def use(control):
        if touch:
            control.tap()
        else:
            control.focus()
            page.keyboard.press('Enter')

    use(page.locator('.engine-settings summary'))
    page.locator('#mode').select_option('ollama')
    expect(page.locator('#modelStatus')).to_contain_text('1 installed')
    page.locator('#localModel').select_option('fictional:1b')
    if page.locator('#toolsToggle').is_visible():
        use(page.locator('#toolsToggle'))
    use(page.locator('#evalButton'))
    expect(page.locator('#evalCases .source')).to_have_count(52)
    expect(page.locator('#evalScope')).to_have_text('I wrote 52 fictional tickets with expected answers. These test built-in matching only, not local AI or real-world accuracy.')
    with page.expect_download() as event:
        use(page.locator('#evalSave'))
    assert json.loads(event.value.path().read_text(encoding='utf-8')) == evaluate()
    use(page.locator('#closeEval'))
    expect(page.locator('#mode')).to_have_value('ollama')
    expect(page.locator('#localModel')).to_have_value('fictional:1b')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    assert requests.count(url+'/api/evaluation') == 1
    assert not any('/api/analyze' in request for request in requests)
    outgoing = [request for request in requests if request.startswith(('http:', 'https:')) and not request.startswith(url+'/')]
    assert not outgoing, outgoing
    assert not errors, errors
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')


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
                        for width, height in ((1440, 1060), (320, 740)):
                            with browser.new_context(viewport={'width': width, 'height': height},
                                reduced_motion='reduce', has_touch=width < 500, is_mobile=width < 500,
                                accept_downloads=True, color_scheme='light' if width > 500 else 'dark') as context:
                                exercise(context.new_page(), url)
                            with browser.new_context(viewport={'width': width, 'height': height},
                                reduced_motion='reduce', has_touch=width < 500, is_mobile=width < 500,
                                accept_downloads=True) as context:
                                exercise_benchmark_link(context.new_page(), url)
                            with browser.new_context(viewport={'width': width, 'height': height},
                                reduced_motion='reduce', has_touch=width < 500, is_mobile=width < 500,
                                accept_downloads=True) as context:
                                exercise_case_link(context.new_page(), url, width < 500)
                            with browser.new_context(viewport={'width': width, 'height': height},
                                reduced_motion='reduce', has_touch=width < 500, is_mobile=width < 500,
                                accept_downloads=True) as context:
                                exercise_evaluation_keyboard(context.new_page(), url, width < 500)
                            if url.startswith('http:'):
                                with browser.new_context(viewport={'width': width, 'height': height},
                                        reduced_motion='reduce', has_touch=width < 500, is_mobile=width < 500,
                                        accept_downloads=True, color_scheme='light' if width > 500 else 'dark') as context:
                                    exercise_local_model_scope(context.new_page(), url, width < 500)
                finally:
                    browser.close()
                print('PASS', engine, 'desktop/mobile, local/public evaluation details, filtering and isolated practice tickets')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
