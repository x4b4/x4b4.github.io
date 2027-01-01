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
from relay.engine import generate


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
        selected_by = {'words': 'Built-in matching', 'safety': 'Safety rule',
                       'you': 'Analyst', 'ai': 'Local AI'}[plan['picked_by']]
        engine = {'offline': 'Offline', 'ollama': 'Local AI-assisted'}[plan['mode']]
        provenance = f'Guide selected by: {selected_by} | Plan engine: {engine}'
        assert provenance in md
        handoff = report['handoff_note']
        assert handoff == page.locator('#handoffText').input_value()
        assert provenance in handoff
        tried = [step for step in plan['steps'] if step['id'] in report['checked_step_ids']]
        left = [step for step in plan['steps'] if step['id'] not in report['checked_step_ids']]
        def handoff_step(step):
            fixed = ' (this fixed it)' if step['id'] == report['solved_by_step_id'] else ''
            return f"- {step['title']} ({step['source']}){fixed}"
        assert "What I've done:\n" + '\n'.join(map(handoff_step, tried) if tried else ['- Nothing yet']) in handoff
        if left and not report['solved_by_step_id']:
            assert 'Not done yet:\n' + '\n'.join(map(handoff_step, left)) in handoff
        else:
            assert 'Not done yet:' not in handoff
        cited = {step['source'] for step in tried + ([] if report['solved_by_step_id'] else left)}
        if plan['question'] and not report['solved_by_step_id']:
            q = plan['question']
            assert f"Question (if still unanswered):\n{q['text']} ({q['source']})" in handoff
            cited.add(q['source'])
            # The note does not claim anyone answered or sent the question.
            assert report['external_action_taken'] is False
        else:
            assert 'Question (if still unanswered):' not in handoff

        expected_guides = '; '.join(f"{source['id']}: {source['title']}" for source in plan['sources'] if source['id'] in cited)
        assert handoff.splitlines()[-1] == 'Guides: ' + expected_guides
        markdown_cited = {step['source'] for step in plan['steps']}
        if plan['question']:
            question = plan['question']
            assert question['source'] in [source['id'] for source in plan['sources']]
            heading = 'Plan question' if report['solved_by_step_id'] and plan['decision'] != 'escalate' else 'Question to ask'
            assert f"## {heading}\n{question['text']} ({question['source']})" in md
            assert ('## Question to ask' in md) == (heading == 'Question to ask')
            markdown_cited.add(question['source'])
        else:
            assert '## Question to ask' not in md and '## Plan question' not in md
        expected_md_guides = '\n'.join(f"- {source['id']}: {source['title']}" for source in plan['sources'] if source['id'] in markdown_cited)
        assert '## Guides cited\n' + expected_md_guides + '\n\n## Notes' in md
        for source in plan['sources']:
            if source['id'] not in markdown_cited:
                assert f"- {source['id']}: {source['title']}" not in md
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

    # Exercise genuine planner output from deterministic test callbacks. No
    # Ollama requests, model downloads, or provider calls are made.
    callback_calls = []
    mocked = scenario.startswith('mock-')
    if mocked:
        def picker(text, guides):
            callback_calls.append('picker')
            if scenario == 'mock-fallback':
                raise ValueError('Fictional model unavailable')
            return 'KB-101'

        def ranker(text, docs, steps, questions):
            callback_calls.append('ranker')
            if scenario in ('mock-fallback', 'mock-ai-guide-only'):
                raise ValueError('Fictional model response invalid')
            return {'step_ids': [s['id'] for s in steps[:2]], 'question_id': questions[0]['id']}

        def analyze(route):
            payload = route.request.post_data_json
            assert payload['mode'] == 'ollama'
            plan = generate(payload['text'], urgency=payload['urgency'],
                            picker=picker, model=ranker, guide=payload.get('guide'))
            route.fulfill(json=plan)

        page.route('**/api/models', lambda route: route.fulfill(
            json={'available': True, 'models': ['fictional:1b'], 'default': 'fictional:1b'}))
        page.route('**/api/analyze', analyze)

    page.goto(url)
    expect(page.locator('#queueCount')).to_have_text('20')
    if mocked:
        if scenario == 'mock-safety':
            if page.locator('#queueBody').get_attribute('data-collapsed') == 'true':
                use(page.locator('#queueToggle'))
            use(page.locator('[data-ticket-id="HD-2402"]'))
        use(page.locator('.engine-settings summary'))
        page.locator('#mode').select_option('ollama')
        expect(page.locator('#modelStatus')).to_contain_text('1 installed')
        use(page.locator('#analyze'))
        expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
        md, report = exports()
        plan = report['analysis']
        if scenario == 'mock-safety':
            assert callback_calls == [] and plan['picked_by'] == 'safety' and plan['mode'] == 'offline'
            assert 'Local model skipped' in md
        elif scenario == 'mock-fallback':
            assert callback_calls == ['picker', 'ranker']
            assert plan['picked_by'] == 'words' and plan['mode'] == 'offline'
            assert 'Local model unavailable' in md
        else:
            assert callback_calls == ['picker', 'ranker']
            assert plan['picked_by'] == 'ai' and plan['mode'] == 'ollama'
            if scenario == 'mock-ai-guide-only':
                assert 'step suggestions didn' in md and not plan['focus_ids']
            else:
                assert len(plan['focus_ids']) == 2 and plan['warning'] is None
        assert 'fictional:1b' not in md and 'fictional:1b' not in report['handoff_note']
    elif scenario == 'manual':
        use(page.locator('#analyze'))
        expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
        use(page.locator('#guidePicker summary'))
        page.locator('#guideChoice').select_option('KB-106')
        use(page.locator('#useGuide'))
        expect(page.locator('.plan-title')).to_contain_text('Printer')
        md, report = exports()
        assert report['analysis']['picked_by'] == 'you' and report['analysis']['mode'] == 'offline'
    elif scenario == 'clarify':
        # A reviewed request for more information is not a diagnosis or a fix.
        page.locator('#title').fill('Help')
        page.locator('#description').fill('It is broken.')
        use(page.locator('#analyze'))
        expect(page.locator('#analysisStatus')).to_have_text('REVIEW NEEDED')
        md, report = exports()
        assert report['analysis']['decision'] == 'clarify'
        assert 'No fix recorded. Ask for more information.' in md
        assert 'Next unchecked step:' not in md and 'Marked fixed:' not in md
    elif scenario == 'urgent':
        # Urgent sample: an approval does not mean an incident was resolved.
        if page.locator('#queueBody').get_attribute('data-collapsed') == 'true':
            use(page.locator('#queueToggle'))
        use(page.locator('[data-ticket-id="HD-2402"]'))
        use(page.locator('#analyze'))
        md, report = exports()
        assert 'Possible security incident' in report['analysis']['flags']
        assert '## Watch out\n- Possible security incident' in md
        assert 'No fix recorded. Hand off now.' in md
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
            assert f'Recorded outcome: {count} of {count} steps marked done. No fix recorded. All steps tried; hand off.' in md
        else:
            md, report = exports()
            count = len(report['analysis']['steps'])
            assert f"Recorded outcome: 0 of {count} steps marked done. No fix recorded. Next unchecked step: {report['analysis']['steps'][0]['title']}." in md
            use(page.get_by_role('checkbox', name='Step 1 done'), 'Space')
            md, _ = exports()
            assert f"Recorded outcome: 1 of {count} steps marked done. No fix recorded. Next unchecked step: {report['analysis']['steps'][1]['title']}." in md
            use(page.get_by_role('button', name='Step 2 fixed it'))
            md, report = exports()
            step = report['analysis']['steps'][1]
            assert f"Recorded outcome: 2 of {count} steps marked done. Marked fixed: {step['title']}." in md
            # Undoing the recorded fix invalidates approval and cannot export a stale report.
            use(page.get_by_role('checkbox', name='Step 2 done'), 'Space')
            md, _ = exports()
            assert 'No fix recorded. Next unchecked step:' in md and 'Marked fixed:' not in md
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
                        for width, height in ((1440, 1060), (320, 740)):
                            # Separate sessions avoid Chromium's multiple-download
                            # limiter, without relaxing or bypassing the download test.
                            scenarios = ['outcomes', 'exhausted', 'urgent', 'manual', 'clarify']
                            if url.startswith('http:'):
                                scenarios += ['mock-model', 'mock-fallback', 'mock-safety', 'mock-ai-guide-only']
                            for scenario in scenarios:
                                with browser.new_context(viewport={'width': width, 'height': height},
                                        reduced_motion='reduce', has_touch=width < 500,
                                        is_mobile=width < 500, accept_downloads=True,
                                        color_scheme='light' if width > 500 else 'dark') as context:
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
