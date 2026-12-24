"""Check expanded synthetic evaluation results in local and public builds."""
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
    errors, outgoing = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: outgoing.append(request.url)
            if request.url.startswith(('http://', 'https://')) and not request.url.startswith(url + '/') else None)
    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    if page.locator('#toolsToggle').is_visible():
        page.locator('#toolsToggle').click()
    page.locator('#evalButton').click()
    expect(page.locator('#evalCases .source')).to_have_count(52)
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
    cards = page.locator('#evalCases .source')
    expect(cards).to_have_count(1)
    first = cards.first
    expect(first.locator('summary')).to_contain_text('Wrong')
    first.locator('summary').click()
    for line in (
        'Guide: expected KB-101, picked KB-102 (expected in the top three)',
        'Next move: expected Hand it off, got Try these steps',
        'Step sources: Missing from retrieved guides',
    ):
        expect(first.locator('.info')).to_contain_text(line)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
    assert not outgoing, outgoing
    page.locator('#evalRerun').click()
    expect(page.locator('#evalCases')).to_contain_text('No issues')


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
                                exercise(context.new_page(), url)
                finally:
                    browser.close()
                print('PASS', engine, 'desktop/mobile, local/public evaluation details and mismatch filtering')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
