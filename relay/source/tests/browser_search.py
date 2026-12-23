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
    search.fill('Alex internet')
    expect(matches).to_have_count(1)
    expect(matches.first).to_contain_text('HD-2401')
    page.locator('[data-filter="urgent"]').click()
    expect(matches).to_have_count(0)
    page.locator('[data-filter="all"]').click()
    expect(matches).to_have_count(1)
    search.fill('Alex impossibleword')
    expect(page.locator('#tickets')).to_contain_text('No tickets match')
    search.fill('  ')
    expect(matches).to_have_count(20)
    search.fill('operations printer')
    matches.first.focus()
    page.keyboard.press('Enter')
    expect(page.locator('#ticketId')).to_have_text('HD-2406')
    if page.locator('#toolsToggle').is_visible():
        page.locator('#toolsToggle').click()
    page.locator('#kbButton').click()
    guides = page.locator('#kbArticles .dialog-article')
    expect(guides).to_have_count(20)
    page.locator('#kbSearch').fill('  spooler  KB-106 ')
    expect(guides).to_have_count(1)
    expect(guides.first).to_contain_text('KB-106')
    page.locator('#kbSearch').fill('KB-106 impossibleword')
    expect(page.locator('#kbArticles')).to_contain_text('No guides match')
    page.locator('#kbSearch').fill('KB-106 spooler')
    guides.first.locator('summary').focus()
    page.keyboard.press('Enter')
    expect(guides.first).to_have_attribute('open', '')
    page.get_by_role('button', name='Use this guide').click()
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    expect(page.locator('#result')).to_contain_text('KB-106')
    expect(page.locator('#copyReply')).to_be_disabled()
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
                            with browser.new_context(viewport={'width': width, 'height': height}, reduced_motion='reduce') as context:
                                exercise(context.new_page(), url)
                finally:
                    browser.close()
                print('PASS', engine, 'desktop/mobile, local/public, word search, filter, citation return, keyboard, review gate')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
