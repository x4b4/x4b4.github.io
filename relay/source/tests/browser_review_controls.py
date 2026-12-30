"""Progressive review actions stay locked until approval and retain focus."""
import os
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import Handler


def exercise(page, url, touch=False):
    errors, outgoing = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda req: outgoing.append(req.url)
            if req.url.startswith(('http://','https://')) and not req.url.startswith(url + '/') else None)

    def use(control, key='Enter'):
        if touch:
            control.tap()
        else:
            control.focus()
            page.keyboard.press(key)

    def choose(id):
        toggle = page.locator('#queueToggle')
        if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
            use(toggle)
        use(page.locator(f'[data-ticket-id="{id}"]'))
        expect(page.locator('#ticketId')).to_have_text(id)

    page.goto(url)
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    jump = page.locator('#jumpToReply')
    expect(jump).to_have_js_property('hidden', True)
    expect(jump).to_be_hidden()
    # Prepare a second pending plan so Next review is contextual.
    choose('HD-2402')
    use(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    choose('HD-2401')
    expect(jump).to_have_js_property('hidden', True)
    use(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    check = page.locator('#reviewCheck')
    mark = page.locator('#markReview')
    copy = page.locator('#copyReply')
    exports = [page.locator('#exportJson'), page.locator('#exportMd')]
    next_review = page.locator('#nextReview')

    def locked():
        expect(mark).to_be_visible()
        expect(mark).to_be_disabled()
        expect(check).not_to_be_checked()
        for action in [copy,*exports]:
            expect(action).to_be_hidden()
            expect(action).to_be_disabled()
        expect(next_review).to_be_hidden()

    def approved():
        expect(mark).to_be_hidden()
        expect(mark).to_be_disabled()
        expect(check).to_be_checked()
        for action in [copy,*exports]:
            expect(action).to_be_visible()
            expect(action).to_be_enabled()
        expect(next_review).to_be_visible()

    def approve():
        use(check,'Space')
        expect(mark).to_be_enabled()
        for action in [copy,*exports]:
            expect(action).to_be_hidden()
            expect(action).to_be_disabled()
        # Exercise focused keyboard activation even on a phone-size screen.
        mark.focus()
        page.keyboard.press('Enter')
        expect(page.locator('#analysisStatus')).to_have_text('REVIEWED')
        approved()
        expect(copy).to_be_focused()

    # Check guards beyond visibility: intentionally dispatch events on the
    # locked controls, and measure that no export or clipboard write occurs.
    page.evaluate("""() => {
        window.reviewActionsTaken = [];
        const create = URL.createObjectURL.bind(URL);
        URL.createObjectURL = blob => { window.reviewActionsTaken.push('export'); return create(blob); };
        Object.defineProperty(navigator, 'clipboard', {configurable:true, value:{
            writeText: async () => {window.reviewActionsTaken.push('copy');}
        }});
    }""")
    locked()
    expect(jump).to_have_js_property('hidden', False)
    suggestion = page.locator('#draft').input_value()
    if page.evaluate('innerWidth <= 1200'):
        expect(jump).to_be_visible()
        jump.focus()
        page.keyboard.press('Enter')
        expect(page.locator('#replyHeading')).to_be_focused()
        expect(page.locator('#replyHeading')).to_be_in_viewport()
        expect(page.locator('#draft')).to_have_value(suggestion)
        locked()
        expect(page.locator('#stepProgress')).to_have_text('0 of 4 done')
        if page.evaluate('innerWidth <= 400'):
            panel = page.locator('.copilot .panel-head').bounding_box()
            nav = page.locator('.copilot .plan-nav').bounding_box()
            title = page.locator('#planHeading').bounding_box()
            status = page.locator('#analysisStatus').bounding_box()
            assert nav['y'] >= max(title['y'] + title['height'], status['y'] + status['height'])
            buttons = [page.locator('#'+name).bounding_box() for name in ('backToQueue','backToTicket','jumpToReply')]
            assert max(b['y'] for b in buttons) - min(b['y'] for b in buttons) <= 1
            assert all(b['x'] >= panel['x'] and b['x'] + b['width'] <= panel['x'] + panel['width'] for b in buttons)
    else:
        expect(jump).to_be_hidden()
    page.evaluate("""() => {
        for (const id of ['markReview','copyReply','exportJson','exportMd','nextReview'])
            document.getElementById(id).dispatchEvent(new MouseEvent('click',{bubbles:true}));
    }""")
    assert page.evaluate('window.reviewActionsTaken') == []
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    draft = 'Fictional review reply'
    page.locator('#draft').fill(draft)
    approve()
    assert page.evaluate('window.reviewActionsTaken') == []  # approval never copies/saves
    if page.evaluate('innerWidth <= 1200'):
        use(jump)
        expect(page.locator('#replyHeading')).to_be_focused()
        expect(page.locator('#draft')).to_have_value(draft)
        approved()
        assert page.evaluate('window.reviewActionsTaken') == []
    use(copy)
    assert page.evaluate('window.reviewActionsTaken') == ['copy']
    with page.expect_download() as result:
        use(exports[0])
    assert result.value.suggested_filename == 'HD-2401-relay-review.json'
    assert page.evaluate('window.reviewActionsTaken') == ['copy','export']

    # Navigation restores the precise approved state without redundant buttons.
    choose('HD-2402')
    locked()
    choose('HD-2401')
    approved()
    expect(page.locator('#draft')).to_have_value(draft)

    # Explicitly revoke, then approve again. Keep the checkbox available.
    check.focus()
    page.keyboard.press('Space')
    locked()
    expect(check).to_be_focused()
    approve()
    # A note update while an output has focus (simulated event) must send
    # focus to the now-necessary checkbox instead of losing it.
    exports[1].focus()
    page.evaluate("""() => {
        const notes = document.getElementById('analystNotes');
        notes.value = 'Fictional note';
        notes.dispatchEvent(new Event('input',{bubbles:true}));
    }""")
    locked()
    expect(check).to_be_focused()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    assert page.evaluate('window.reviewActionsTaken') == ['copy','export']
    approve()
    page.locator('#draft').fill('New fictional reply')
    locked()
    expect(page.locator('#draft')).to_be_focused()
    approve()
    use(page.get_by_role('checkbox',name='Step 1 done'),'Space')
    locked()
    expect(page.get_by_role('checkbox',name='Step 1 done')).to_be_checked()
    page.locator('#title').fill('Revised fictional ticket')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(jump).to_have_js_property('hidden', True)
    expect(copy).to_have_count(0)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
    assert not outgoing, outgoing


def main():
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    urls=(f'http://127.0.0.1:{server.server_port}',(ROOT.parent/'index.html').as_uri())
    try:
        with sync_playwright() as p:
            for engine in sys.argv[1:] or ['chromium','webkit']:
                opts={'headless':True}
                if engine=='chromium':
                    if os.getenv('CHROMIUM_EXECUTABLE'):
                        opts['executable_path']=os.environ['CHROMIUM_EXECUTABLE']
                    opts['args']=['--no-sandbox']
                browser=getattr(p,engine).launch(**opts)
                try:
                    for url in urls:
                        for width,height in ((1440,1060),(390,844),(320,650)):
                            with browser.new_context(viewport={'width':width,'height':height},
                                reduced_motion='reduce',has_touch=width<500,is_mobile=width<500,
                                accept_downloads=True) as context:
                                exercise(context.new_page(),url,width<500)
                finally:
                    browser.close()
                print('PASS',engine,'local/public phone/desktop review action disclosure, guard and focus')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__=='__main__':
    main()
