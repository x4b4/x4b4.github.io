"""Keep generated replies in sync with undone outcomes without replacing analyst edits."""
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

    def checkbox(number):
        return page.get_by_role('checkbox', name=f'Step {number} done')

    def fix(number):
        use(page.get_by_role('button', name=f'Step {number} fixed it'))

    def closing():
        use(page.get_by_role('button', name='Write the closing reply'))

    draft = page.locator('#draft')
    review = page.locator('#reviewCheck')

    def approve():
        use(review, 'Space')
        use(page.locator('#markReview'))
        expect(page.locator('#copyReply')).to_be_enabled()
        expect(page.locator('#exportJson')).to_be_enabled()

    def reset_review():
        expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
        expect(review).not_to_be_checked()
        for button in ('markReview', 'copyReply', 'exportJson', 'exportMd'):
            expect(page.locator('#' + button)).to_be_disabled()

    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    use(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    original = draft.input_value()

    fix(2)
    closing()
    first = draft.input_value()
    assert first.startswith("I'm glad it's working again.")
    approve()
    use(checkbox(2), 'Space')
    expect(draft).to_have_value(original)
    expect(page.locator('#reviewStatus')).to_have_text('Outcome changed. Plan reply restored.')
    reset_review()

    # A different successful step generates a different reply. Checking a
    # separate step doesn't change that outcome, but still requires a review.
    fix(3)
    closing()
    second = draft.input_value()
    assert second != first and second.startswith("I'm glad it's working again.")
    approve()
    use(checkbox(1), 'Space')
    expect(draft).to_have_value(second)
    reset_review()
    # An analyst's edited outcome must remain exact.
    edited = second + ' Fictional detail from my test.'
    draft.fill(edited)
    approve()
    fix(3)
    expect(draft).to_have_value(edited)
    expect(page.locator('#reviewStatus')).to_have_text('Outcome changed. Check your reply.')
    reset_review()

    # Finish the remaining steps and explicitly replace the personal draft.
    for number in range(1, 5):
        item = checkbox(number)
        if not item.is_checked():
            use(item, 'Space')
    use(page.get_by_role('button', name="Tell the person it's being passed on"))
    expect(page.locator('#replaceReplyDialog')).to_be_visible()
    use(page.locator('#confirmReplaceReply'))
    assert "passing this to someone" in draft.input_value()
    approve()
    use(checkbox(4), 'Space')
    expect(draft).to_have_value(original)
    expect(page.locator('#reviewStatus')).to_have_text('Outcome changed. Plan reply restored.')
    reset_review()

    # The exact generated handoff was removed; no more confirmation is needed.
    use(checkbox(4), 'Space')
    use(page.get_by_role('button', name="Tell the person it's being passed on"))
    expect(page.locator('#replaceReplyDialog')).not_to_be_visible()
    assert "passing this to someone" in draft.input_value()
    approve()
    edited = draft.input_value() + ' Fictional contact details.'
    draft.fill(edited)
    use(checkbox(4), 'Space')
    expect(draft).to_have_value(edited)
    expect(page.locator('#reviewStatus')).to_have_text('Outcome changed. Check your reply.')
    reset_review()

    # Adding a cited question to a generated reply is also intentional.
    use(checkbox(4), 'Space')
    use(page.get_by_role('button', name="Tell the person it's being passed on"))
    use(page.locator('#confirmReplaceReply'))
    use(page.locator('#addQuestion'))
    with_question = draft.input_value()
    assert "passing this to someone" in with_question
    expect(page.locator('#addQuestion')).to_have_text('View reply')
    use(checkbox(4), 'Space')
    expect(draft).to_have_value(with_question)
    expect(page.locator('#reviewStatus')).to_have_text('Outcome changed. Check your reply.')
    reset_review()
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
                print('PASS', engine, 'local/public phone/desktop outcome reply and review isolation')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
