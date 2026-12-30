"""Delayed file reads stay within their Save / open dialog visit."""
import json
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
    page.on('console', lambda message: errors.append(message.text) if message.type == 'error' else None)
    page.on('request', lambda request: outgoing.append(request.url)
            if request.url.startswith(('http://', 'https://')) and not request.url.startswith(url + '/') else None)
    page.add_init_script("""(() => {
        const read = File.prototype.text;
        window.pendingReads = new Map();
        File.prototype.text = function() {
            const file = this;
            return new Promise((resolve, reject) => {
                pendingReads.set(file.name, async failure => {
                    try {
                        if (failure) throw Error('Fictional file read failed');
                        resolve(await read.call(file));
                    } catch (error) { reject(error); }
                    pendingReads.delete(file.name);
                    // Allow the awaiting import handler to finish.
                    await new Promise(done => setTimeout(done, 0));
                });
            });
        };
    })()""")
    page.goto(url)
    expect(page.locator('#ticketId')).to_have_text('HD-2401')

    def use(control):
        if touch:
            control.tap()
        else:
            control.focus()
            page.keyboard.press('Enter')

    def open_workspace():
        toggle = page.locator('#toolsToggle')
        if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
            use(toggle)
        use(page.locator('#workspaceButton'))
        expect(page.locator('#workspaceDialog')).to_be_visible()

    def close_workspace():
        if touch:
            use(page.locator('#closeWorkspace'))
        else:
            page.keyboard.press('Escape')
        expect(page.locator('#workspaceDialog')).to_be_hidden()

    def open_queue():
        toggle = page.locator('#queueToggle')
        if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
            use(toggle)

    def start(name, title):
        payload = json.dumps({'format': 'relay-workspace', 'version': 1, 'cases': [{
            'original_id': 'HD-C22', 'title': title, 'description': 'Fictional printer jam',
            'urgency': 'normal', 'notes': 'Fictional note', 'draft': 'Fictional draft',
            'reviewed': True, 'analysis': {'fake': True},
        }]}).encode()
        page.locator('#workspaceFile').set_input_files({
            'name': name, 'mimeType': 'application/json', 'buffer': payload,
        })
        page.wait_for_function('name => pendingReads.has(name)', arg=name)
        expect(page.locator('#workspaceStatus')).to_have_text('Opening your file…')
        expect(page.locator('#importWorkspaceButton')).to_be_disabled()

    def release(name, failure=False):
        page.evaluate('([name, failure]) => pendingReads.get(name)(failure)', [name, failure])

    # Keep a real, previously approved fictional ticket throughout the test.
    use(page.locator('#analyze'))
    expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
    page.locator('#draft').fill('Keep this approved fictional reply')
    page.locator('#reviewCheck').check()
    use(page.locator('#markReview'))
    expect(page.locator('#copyReply')).to_be_enabled()

    open_workspace()
    start('discarded.json', 'Discarded fictional ticket')
    close_workspace()
    open_queue()
    use(page.locator('[data-ticket-id="HD-2402"]'))
    expect(page.locator('#ticketId')).to_have_text('HD-2402')
    open_queue()
    use(page.locator('[data-filter="urgent"]'))
    page.locator('#search').fill('Operations')
    prior_count = page.locator('#queueCount').inner_text()
    release('discarded.json')
    expect(page.locator('#ticketId')).to_have_text('HD-2402')
    expect(page.locator('button[data-filter="urgent"]')).to_have_attribute('aria-pressed', 'true')
    expect(page.locator('#search')).to_have_value('Operations')
    expect(page.locator('#queueCount')).to_have_text(prior_count)

    # A stale failure must not change the status, input, or button of a
    # new import which is in progress after reopening the same dialog.
    open_workspace()
    start('stale.json', 'Stale fictional ticket')
    close_workspace()
    open_workspace()
    start('fresh.json', 'Fresh fictional ticket')
    release('stale.json', True)
    expect(page.locator('#workspaceStatus')).to_have_text('Opening your file…')
    expect(page.locator('#importWorkspaceButton')).to_be_disabled()
    assert page.locator('#workspaceFile').evaluate('e => e.files[0].name') == 'fresh.json'
    expect(page.locator('#ticketId')).to_have_text('HD-2402')
    release('fresh.json')
    expect(page.locator('#workspaceStatus')).to_have_text('1 ticket added. Get a new plan for each one.')
    expect(page.locator('#importWorkspaceButton')).to_be_enabled()
    expect(page.locator('#workspaceFile')).to_have_value('')
    expect(page.locator('#ticketId')).to_have_text('HD-C01')
    expect(page.locator('#title')).to_have_value('Fresh fictional ticket')
    expect(page.locator('#analysisStatus')).to_have_text('READY')
    expect(page.locator('#tickets .ticket')).to_have_count(1)
    close_workspace()
    use(page.locator('#analyze'))
    expect(page.locator('#draft')).to_have_value('Fictional draft')
    expect(page.locator('#copyReply')).to_be_disabled()
    open_queue()
    use(page.locator('[data-filter="all"]'))
    use(page.locator('[data-ticket-id="HD-2401"]'))
    expect(page.locator('#copyReply')).to_be_enabled()
    expect(page.locator('#draft')).to_have_value('Keep this approved fictional reply')
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
    assert not outgoing, outgoing


def main():
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    urls = (f'http://127.0.0.1:{server.server_port}', (ROOT.parent / 'index.html').as_uri())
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
                        for width, height in ((1440, 1060), (320, 844)):
                            with browser.new_context(viewport={'width': width, 'height': height},
                                                     reduced_motion='reduce', has_touch=width < 500,
                                                     is_mobile=width < 500,
                                                     color_scheme='light' if width < 500 else 'dark') as context:
                                exercise(context.new_page(), url, width < 500)
                finally:
                    browser.close()
                print('PASS', engine, 'desktop/320px touch, local/public, canceled file reads and fresh review')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
