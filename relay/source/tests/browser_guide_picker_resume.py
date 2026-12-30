"""Keep an unapplied alternate guide with the exact existing plan."""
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
    page.on('request', lambda req: outgoing.append(req.url)
            if req.url.startswith(('http://', 'https://')) and not req.url.startswith(url + '/') else None)

    def activate(node, key='Enter'):
        if touch:
            node.tap()
        else:
            node.focus()
            page.keyboard.press(key)

    def choose(id):
        toggle = page.locator('#queueToggle')
        if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
            activate(toggle)
        activate(page.locator(f'[data-ticket-id="{id}"]'))
        expect(page.locator('#ticketId')).to_have_text(id)

    def analyze():
        activate(page.locator('#analyze'))
        expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')

    page.goto(url)
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    page.evaluate("""() => {
        const original = window.fetch;
        window.planCalls = 0;
        window.pickerMode = 'normal';
        window.fetch = (url, options) => {
            if (url !== '/api/analyze') return original(url, options);
            window.planCalls++;
            if (window.pickerMode === 'fail')
                return Promise.reject(Error('Fictional connection lost'));
            if (window.pickerMode === 'delay')
                return new Promise(resolve => {
                    window.finishPlan = async () => resolve(await original(url, {...options, signal:undefined}));
                });
            return original(url, options);
        };
    }""")
    analyze()
    expect(page.locator('.plan-title')).to_have_text("Can't reach the network")
    step = page.get_by_role('checkbox', name='Step 1 done')
    activate(step, 'Space')
    draft = page.locator('#draft')
    reply = draft.input_value()
    activate(page.locator('#reviewCheck'), 'Space')
    activate(page.locator('#markReview'))
    expect(page.locator('#copyReply')).to_be_enabled()

    picker = page.locator('#guidePicker')
    summary = picker.locator('summary')
    select = page.locator('#guideChoice')
    use = page.locator('#useGuide')
    activate(summary)
    select.select_option('KB-120')

    def original_plan(open=True):
        expect(picker).to_have_js_property('open', open)
        expect(select).to_have_value('KB-120')
        expect(use).to_be_enabled()
        expect(page.locator('.plan-title')).to_have_text("Can't reach the network")
        expect(page.locator('#stepProgress')).to_have_text('1 of 4 done')
        expect(draft).to_have_value(reply)
        expect(page.locator('#copyReply')).to_be_enabled()

    # Opening another ticket never applies the selected guide. A safety
    # plan on that ticket still has no guide picker.
    choose('HD-2402')
    analyze()
    expect(page.locator('#guidePicker')).to_have_count(0)
    choose('HD-2401')
    original_plan()
    assert page.evaluate('window.planCalls') == 2

    # A collapsed picker also keeps its unsubmitted choice on that plan.
    activate(summary)
    choose('HD-2402')
    choose('HD-2401')
    original_plan(False)
    activate(summary)

    # Canceling the confirmation keeps the existing plan and its state.
    activate(use)
    expect(page.locator('#replacePlanDialog')).to_be_visible()
    activate(page.locator('#keepPlan'))
    original_plan()
    assert page.evaluate('window.planCalls') == 2

    # A failed or canceled request restores the same plan, not a new one.
    page.evaluate("window.pickerMode = 'fail'")
    activate(use)
    activate(page.locator('#confirmReplacePlan'))
    expect(page.locator('#error')).to_contain_text('Previous plan kept.')
    original_plan()
    page.evaluate("window.pickerMode = 'delay'")
    activate(use)
    activate(page.locator('#confirmReplacePlan'))
    expect(page.locator('#analysisStatus')).to_have_text('ANALYZING')
    activate(page.locator('#cancelAnalysis'))
    expect(page.locator('#error')).to_contain_text('Previous plan kept.')
    original_plan()
    page.evaluate('window.finishPlan()')
    original_plan()

    # Only applying the selected guide creates a new plan. Its picker is
    # new, and the old plan's steps/review are not carried forward.
    page.evaluate("window.pickerMode = 'normal'")
    activate(use)
    activate(page.locator('#confirmReplacePlan'))
    expect(page.locator('.plan-title')).to_have_text('No sound from speakers or headphones')
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(page.locator('#reviewCheck')).not_to_be_checked()
    expect(page.locator('#stepProgress')).to_contain_text('0 of ')
    expect(picker).to_have_js_property('open', False)
    expect(select).to_have_value('')
    expect(use).to_be_disabled()

    # Input correction discards the previous plan and its pending choice.
    activate(summary)
    select.select_option('KB-101')
    page.locator('#title').fill('Fictional printer paper jam')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(picker).to_have_count(0)
    analyze()
    expect(picker).to_have_js_property('open', False)
    expect(select).to_have_value('')
    expect(use).to_be_disabled()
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
            for engine in sys.argv[1:] or ['chromium']:
                options = {'headless': True}
                executable = os.getenv(engine.upper() + '_EXECUTABLE')
                if executable:
                    options['executable_path'] = executable
                if engine == 'chromium':
                    options['args'] = ['--no-sandbox']
                browser = getattr(p, engine).launch(**options)
                try:
                    for url in urls:
                        for width, height, scheme in ((1440, 1060, 'light'), (320, 720, 'dark')):
                            with browser.new_context(viewport={'width': width, 'height': height},
                                    color_scheme=scheme, reduced_motion='reduce',
                                    has_touch=width < 500, is_mobile=width < 500) as context:
                                exercise(context.new_page(), url, width < 500)
                finally:
                    browser.close()
                print('PASS', engine, 'local and standalone guide picker state; desktop keyboard and mobile touch')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
