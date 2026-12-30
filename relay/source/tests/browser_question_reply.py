"""Verify question-to-reply navigation and review isolation in real browsers."""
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
    page.on('request', lambda request: outgoing.append(request.url)
            if request.url.startswith(('http://', 'https://')) and not request.url.startswith(url + '/') else None)

    def activate(button):
        if touch:
            button.tap()
        else:
            button.focus()
            page.keyboard.press('Enter')

    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    page.locator('#analyze').click()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    button = page.locator('#addQuestion')
    draft = page.locator('#draft')
    reply = page.locator('#replyHeading')
    # Adding a question to Relay's own suggestion is an intentional edit too.
    suggestion = draft.input_value()
    activate(button)
    appended = draft.input_value()
    assert appended.startswith(suggestion + '\n\n')
    expect(page.locator('#copyReply')).to_be_disabled()
    page.locator('#reviewCheck').check()
    activate(page.locator('#markReview'))
    activate(button)
    expect(reply).to_be_focused()
    expect(draft).to_have_value(appended)
    expect(page.locator('#copyReply')).to_be_enabled()
    activate(page.locator('#analyze'))
    keep = page.locator('#keepEditedPlanReply')
    expect(page.locator('#replacePlanDialog')).to_be_visible()
    expect(page.locator('#keepEditedPlanReplyRow')).to_be_visible()
    expect(keep).not_to_be_checked()
    activate(page.locator('#keepPlan'))
    expect(draft).to_have_value(appended)
    expect(page.locator('#copyReply')).to_be_enabled()
    activate(page.locator('#analyze'))
    keep.check()
    activate(page.locator('#confirmReplacePlan'))
    expect(draft).to_have_value(appended)
    expect(page.locator('#reviewStatus')).to_contain_text('still fits the new plan')
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(page.locator('#exportJson')).to_be_disabled()
    expect(page.locator('#reviewCheck')).not_to_be_checked()
    activate(page.locator('#analyze'))
    expect(keep).not_to_be_checked()
    activate(page.locator('#confirmReplacePlan'))
    expect(draft).to_have_value(suggestion)
    activate(button)
    expect(draft).to_have_value(appended)
    title = page.locator('#title')
    title.fill(title.input_value() + ' (fictional correction)')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(page.locator('#result')).to_contain_text('review your kept draft')
    expect(page.locator('#copyReply')).to_have_count(0)
    activate(page.locator('#analyze'))
    expect(draft).to_have_value(appended)
    expect(page.locator('#copyReply')).to_be_disabled()
    expect(page.locator('#reviewCheck')).not_to_be_checked()
    original = 'A fictional reply for a practice ticket.'
    draft.fill(original)
    expect(button).to_have_text('Add to reply')
    activate(button)
    expect(button).to_have_text('View reply')
    added = draft.input_value()
    assert added.startswith(original + '\n\n') and len(added) > len(original)
    expect(page.locator('#copyReply')).to_be_disabled()
    activate(button)
    expect(reply).to_be_focused()
    expect(reply).to_be_in_viewport()
    expect(draft).to_have_value(added)
    page.locator('#reviewCheck').check()
    page.locator('#markReview').click()
    expect(page.locator('#copyReply')).to_be_enabled()
    activate(button)
    expect(reply).to_be_focused()
    expect(draft).to_have_value(added)
    expect(page.locator('#copyReply')).to_be_enabled()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEWED')
    # Removing the question changes the action and invalidates the old approval.
    draft.fill(original)
    expect(button).to_have_text('Add to reply')
    expect(page.locator('#copyReply')).to_be_disabled()
    activate(button)
    expect(draft).to_have_value(added)
    expect(button).to_have_text('View reply')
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
                print('PASS', engine, 'desktop/mobile, local/public question-to-reply shortcut and approval isolation')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
