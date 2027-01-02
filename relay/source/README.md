# Relay: fix IT problems one step at a time

**[Try Relay online](https://x4b4.github.io/relay/)** · [Test results](https://x4b4.github.io/relay/#test-results) · [Full guide](docs/USER-GUIDE.md) · [Project notes](docs/PROJECT-NOTES.md)

I wanted to explore how AI could help with everyday IT tickets, so I used AI to build and iterate on Relay. It finds a troubleshooting guide, walks you through the steps and drafts a reply for review.

## Try it

1. Choose a sample ticket or write your own fictional one.
2. Follow the cited steps, ask for missing information or hand off the issue.
3. Record what fixed it, review the reply and export a report.

Relay only gives advice. It never changes your device or sends replies.

## How it works

- **21 runbooks:** search and retrieve existing Windows and Mac troubleshooting guidance; every step can be traced to its source.
- **Safety first:** deterministic escalation rules run before guide selection or AI. The planner preserves the runbook order and requires human review before report export.
- **Optional local AI:** the Python app can use Ollama to select a guide, rank existing step IDs and choose a curated question. It validates the result and falls back to the built-in planner if needed.
- **Two implementations:** the public JavaScript demo runs without an LLM. The Python app uses a loopback API and the same runbooks.
- **Ticket workflow:** filter and resume work, record fixes, review replies, and save or reopen ticket text, notes and drafts. Imported files do not restore approved plans or step progress.

## Run and test

Use Python 3.10+. On Windows, open `Start-Relay.bat`; on Mac, open `Start-Relay.command`. Or run:

```sh
python launch.py
```

For local AI, desktop window setup, troubleshooting and full workflow instructions, see the [user guide](docs/USER-GUIDE.md).

```sh
python -m unittest discover -s tests
python -m relay.evaluate
node tests/browser_parity.cjs
```

The tests cover 71 Python cases and 447 matching plans across Python and JavaScript. The [52 fictional benchmark tickets](docs/evaluation.json) check expected guide selection and next moves; the public Test results screen shows the individual cases and scope. See the [full test commands](docs/USER-GUIDE.md#tests) and [historical local-model evaluation](docs/USER-GUIDE.md#use-a-local-ai-model-optional).

## Limits

This is a portfolio project, not production help-desk software. Use fictional data only: pattern-based redaction is limited, and original ticket text, notes and drafts are not scrubbed. No benchmark here establishes real-ticket accuracy. The browser demo works offline; nothing is saved automatically. The optional PyWebView desktop window has not been tested with this build.
