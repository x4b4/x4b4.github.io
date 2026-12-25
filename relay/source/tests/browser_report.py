"""Review-only Markdown downloads retain the exact plan's warnings and outcome."""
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


def exercise(page, url, touch, scenario='outcomes'):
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

    def exports():
        expect(page.locator('#exportMd')).to_be_disabled()
        expect(page.locator('#exportJson')).to_be_disabled()
        use(page.locator('#reviewCheck'), 'Space')
        use(page.locator('#markReview'))
        expect(page.locator('#exportMd')).to_be_enabled()
        with page.expect_download() as result:
            use(page.locator('#exportJson'))
        report = json.loads(result.value.path().read_text())
        with page.expect_download() as result:
            use(page.locator('#exportMd'))
        md = result.value.path().read_text()
        assert result.value.suggested_filename.endswith('-relay-review.md')
        assert report['external_action_taken'] is False
        assert report['review_status'] == 'human-reviewed'
        plan = report['analysis']
        warnings = plan['flags'] + ([plan['warning']] if plan['warning'] else [])
        if warnings:
            assert '## Watch out\n' + '\n'.join('- ' + w for w in warnings) in md
            assert 'Watch out:\n' + '\n'.join('- ' + w for w in warnings) in report['handoff_note']
            assert report['handoff_note'] == page.locator('#handoffText').input_value()
        else:
            assert '## Watch out' not in md
            assert 'Watch out:' not in report['handoff_note']
        for step in plan['steps']:
            mark = 'x' if step['id'] in report['checked_step_ids'] else ' '
            assert f"- [{mark}] {step['title']} ({step['source']})" in md
        assert 'Relay did not send or change anything.' in md
        return md, report

    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    if scenario == 'urgent':
        # Urgent sample: an approval does not mean an incident was resolved.
        if page.locator('#queueBody').get_attribute('data-collapsed') == 'true':
            use(page.locator('#queueToggle'))
        use(page.locator('[data-ticket-id="HD-2402"]'))
        use(page.locator('#analyze'))
        md, report = exports()
        assert 'Possible security incident' in report['analysis']['flags']
        assert '## Watch out\n- Possible security incident' in md
        assert 'No fix recorded.' in md
    else:
        use(page.locator('#analyze'))
        expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
        if scenario == 'exhausted':
            count = page.locator('.step-check').count()
            assert count > 0
            for number in range(1, count + 1):
                control = page.get_by_role('checkbox', name=f'Step {number} done')
                use(control, 'Space')
            use(page.get_by_role('button', name='Write handoff reply'))
            assert page.locator('#draft').input_value() == (
                "Thanks for your patience. I've tried what I can from here. The next step is to pass this to someone who can take a closer look. I'll share what we've tried so far.")
            md, report = exports()
            assert report['reviewed_reply'] in md
            assert f'Recorded outcome: {count} of {count} steps marked done. No fix recorded.' in md
        else:
            md, report = exports()
            count = len(report['analysis']['steps'])
            assert f'Recorded outcome: 0 of {count} steps marked done. No fix recorded.' in md
            use(page.get_by_role('checkbox', name='Step 1 done'), 'Space')
            md, _ = exports()
            assert f'Recorded outcome: 1 of {count} steps marked done. No fix recorded.' in md
            use(page.get_by_role('button', name='Step 2 fixed it'))
            md, report = exports()
            step = report['analysis']['steps'][1]
            assert f"Recorded outcome: 2 of {count} steps marked done. Marked fixed: {step['title']}." in md
            # Undoing the recorded fix invalidates approval and cannot export a stale report.
            use(page.get_by_role('checkbox', name='Step 2 done'), 'Space')
            md, _ = exports()
            assert 'No fix recorded.' in md and 'Marked fixed:' not in md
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
                    binary = os.getenv('CHROMIUM_EXECUTABLE')
                    if binary:
                        options['executable_path'] = binary
                    options['args'] = ['--no-sandbox']
                browser = getattr(p, engine).launch(**options)
                try:
                    for url in urls:
                        for width, height in ((1440, 1060), (390, 844)):
                            # Separate sessions avoid Chromium's multiple-download
                            # limiter, without relaxing or bypassing the download test.
                            for scenario in ('outcomes', 'exhausted', 'urgent'):
                                with browser.new_context(viewport={'width': width, 'height': height},
                                        reduced_motion='reduce', has_touch=width < 500,
                                        is_mobile=width < 500, accept_downloads=True) as context:
                                    exercise(context.new_page(), url, width < 500, scenario)
                finally:
                    browser.close()
                print('PASS', engine, 'desktop/mobile local/public reviewed Markdown reports')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == '__main__':
    main()
