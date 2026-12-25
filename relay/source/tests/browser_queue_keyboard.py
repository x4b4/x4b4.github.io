"""Navigate the current queue with keyboard without changing work or approval."""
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

    def expose_queue():
        toggle = page.locator('#queueToggle')
        if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
            use(toggle)

    page.goto(url)
    expose_queue()
    search = page.locator('#search')
    rows = page.locator('#tickets .ticket')
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    search.fill('Operations')
    assert rows.count() > 1
    search.focus()
    page.keyboard.press('Enter')
    expect(rows.first).to_be_focused()
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    page.keyboard.press('ArrowDown')
    expect(rows.nth(1)).to_be_focused()
    page.keyboard.press('End')
    expect(rows.last).to_be_focused()
    page.keyboard.press('ArrowDown')
    expect(rows.last).to_be_focused()
    page.keyboard.press('Home')
    expect(rows.first).to_be_focused()
    page.keyboard.press('ArrowUp')
    expect(search).to_be_focused()
    page.keyboard.press('ArrowUp')
    expect(rows.last).to_be_focused()
    page.keyboard.press('Home')
    page.keyboard.press('ArrowUp')
    expect(search).to_be_focused()
    search.fill('impossibleword')
    expect(rows).to_have_count(0)
    page.keyboard.press('Enter')
    expect(search).to_be_focused()
    expect(page.locator('#ticketId')).to_have_text('HD-2401')

    # Enter acts on the intersection of the current search and filter only.
    search.fill('Operations printer')
    expect(rows).to_have_count(1)
    expect(rows.first).to_have_attribute('data-ticket-id','HD-2406')
    search.focus()
    page.keyboard.press('Shift+Enter')
    expect(search).to_be_focused()
    expect(page.locator('#ticketId')).to_have_text('HD-2401')
    page.keyboard.press('Enter')
    expect(page.locator('#ticketId')).to_have_text('HD-2406')
    expect(page.locator('#ticketHeading')).to_be_focused()
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(page.locator('#copyReply')).to_have_count(0)
    use(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    use(page.get_by_role('checkbox',name='Step 1 done'),'Space')
    draft = 'Fictional reply approved on the printer ticket'
    page.locator('#draft').fill(draft)
    use(page.locator('#reviewCheck'),'Space')
    use(page.locator('#markReview'))
    expect(page.locator('#copyReply')).to_be_enabled()

    expose_queue()
    search.fill('')
    use(page.locator('[data-filter="urgent"]'))
    expect(rows).to_have_count(3)
    search.focus()
    page.keyboard.press('ArrowDown')
    expect(rows.first).to_have_attribute('data-ticket-id','HD-2402')
    expect(rows.first).to_be_focused()
    page.keyboard.press('Enter')  # regular ticket button activation
    expect(page.locator('#ticketId')).to_have_text('HD-2402')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expose_queue()
    use(page.locator('[data-filter="reviewed"]'))
    expect(rows).to_have_count(1)
    search.fill('printer')
    page.keyboard.press('Enter')
    expect(page.locator('#ticketId')).to_have_text('HD-2406')
    expect(page.locator('#planHeading')).to_be_focused()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEWED')
    expect(page.locator('#draft')).to_have_value(draft)
    expect(page.get_by_role('checkbox',name='Step 1 done')).to_be_checked()
    expect(page.locator('#copyReply')).to_be_enabled()
    expect(page.locator('#search')).to_have_value('printer')
    expect(page.locator('[data-filter="reviewed"]')).to_have_attribute('aria-pressed','true')
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
    assert not outgoing, outgoing


def main():
    server = ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread = threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    urls = (f'http://127.0.0.1:{server.server_port}',(ROOT.parent/'index.html').as_uri())
    try:
        with sync_playwright() as p:
            for engine in sys.argv[1:] or ['chromium','webkit']:
                opts={'headless':True}
                if engine == 'chromium':
                    if os.getenv('CHROMIUM_EXECUTABLE'):
                        opts['executable_path']=os.environ['CHROMIUM_EXECUTABLE']
                    opts['args']=['--no-sandbox']
                browser=getattr(p,engine).launch(**opts)
                try:
                    for url in urls:
                        for width,height in ((1440,1060),(390,844)):
                            with browser.new_context(viewport={'width':width,'height':height},
                                reduced_motion='reduce',has_touch=width<500,is_mobile=width<500) as context:
                                exercise(context.new_page(),url,width<500)
                finally:
                    browser.close()
                print('PASS',engine,'local/public phone/desktop queue keyboard navigation and isolated review')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
