# Relay — evidence-backed IT support copilot

**[Try Relay online](https://x4b4.github.io/relay/)** · [Desktop source](https://github.com/x4b4/x4b4.github.io/tree/main/relay/source)

Relay is a local-first support workspace for triaging fictional IT requests. It retrieves approved synthetic runbooks, explains its routing decision, proposes a plan with source citations, and prepares an editable reply. It deliberately keeps the analyst in control.

## What you can do

- **Try the browser demo:** choose a sample or create your own fictional ticket. Retrieval and evaluation run in JavaScript entirely in your browser. No AI API, login, or installation needed.
- **Run the desktop app:** use the same workflow with a local Python service and optional Ollama AI. No paid API or external requests from Relay.
- **Review evidence:** see why the plan was selected, open each runbook citation, check off steps, record notes and edit the reply.
- **Keep working across tickets:** switch cases without losing your plan or draft. Edits invalidate approval; each case retains its own state until you reload.
- **Export reviewed work:** copy the response or save JSON and Markdown reports. Nothing is sent automatically.
- **Inspect quality:** the Evaluation lab reruns 24 authored synthetic cases, displays retrieval and routing results, and lets you filter unexpected results.

## Run locally

Python 3.10+ is enough for the core app. The browser demo also works as a single HTML file offline: open `docs/Relay-Interactive-Demo.html`.

```sh
python launch.py
```

On Windows, double-click `Start-Relay.bat`. The app opens at `http://127.0.0.1:8787`. On Mac, use `python3 launch.py` or the included `Start-Relay.command`.

For a native desktop window, optionally install PyWebView:

```sh
python -m pip install -r requirements-desktop.txt
python launch.py
```

Use `--browser` to use the default browser instead. See [PyWebView's installation guide](https://pywebview.flowrl.com/guide/installation.html) for platform dependencies. No GUI package is required for the core browser-based local app.

## Add the local AI model

1. Install [Ollama](https://ollama.com/download) locally.
2. Pull a local model, for example `ollama pull qwen2.5:3b`.
3. Start Ollama, launch Relay, open **Engine settings**, choose **Ollama · local model**, and select an installed model.

Relay discovers models at loopback only and filters explicit cloud or remote listings. For defense in depth, [disable Ollama cloud features](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features) when starting Ollama. The default model can be selected through `RELAY_MODEL` (e.g. `RELAY_MODEL=qwen2.5:3b python launch.py` on macOS/Linux; PowerShell: `$env:RELAY_MODEL="qwen2.5:3b"; python launch.py`).

The local LLM ranks existing runbook step IDs using a [JSON schema](https://docs.ollama.com/capabilities/structured-outputs). Relay validates every ID against approved steps and preserves the authoritative runbook order. The model cannot invent executable actions or change security escalations. If a model is unavailable or invalid, Relay visibly falls back to the offline planner. The public browser demo does **not** run an LLM.

Real Ollama inference and PyWebView GUI must be verified on a computer with those components installed; this build validates the HTTP/schema contract with mocks, rejection of unsafe model outputs, and offline fallback.

## Design and engineering

```text
   Browser demo (JavaScript)          Desktop app (Python, loopback API)
           │                                  │
           ├──── shared runbooks, patterns ───┤
           ▼                                  ▼
   redact → classify → retrieve       redact → classify → retrieve
           │                                  │
           │                    optional local LLM: rank approved step IDs
           │                                  │  validate IDs, preserve order
           └─────────── source-backed plan ────┘
                                  │
                     checklist · notes · review
                                  │
                        copy or export locally
```

- **Retrieval:** lexical search with document-frequency weighting and exact phrase matches, tested against two runtime implementations. Relevance scores are not calibrated confidence.
- **Grounding:** each step maps to a runbook ID; compare it against the source. The model can highlight relevant steps, not invent commands.
- **Safety:** deterministic security/outage escalation and prompt-injection-like text handling; bounded input, pattern-based redaction, fixed action order, local host/origin protections, and an explicit human review gate.
- **Privacy:** no persistent ticket history or analytics. Use **fictional data only**. Regex redaction is a limited demonstration, not a comprehensive privacy control or authorization boundary.
- **UX:** responsive, keyboard-friendly workflow, search and filters, progressive disclosure, per-case session state, review invalidation after edits, and downloadable reports.

## Validation

```sh
python -m unittest discover -s tests -v
python -m relay.evaluate
python build_preview.py
node --check web/app.js
node tests/browser_parity.cjs
node tests/ui_logic.cjs
```

The test suite records 39 Python tests, 56 complete-output browser/Python parity scenarios (12 sample cases, 24 authored benchmark cases, 20 additional awkward/adversarial cases), and an in-memory UI interaction harness. The 24-case synthetic benchmark passes top-one retrieval, top-three retrieval, routing, and citation validation. These are authored regression cases, **not** independent or production accuracy measurements.

The optional full browser smoke test is under `tests/browser_smoke.py`. Install Playwright and Chromium to run it:

```sh
python -m pip install playwright
python -m playwright install chromium
python tests/browser_smoke.py
```

The build environment had no local Chromium executable; its download was unavailable. Browser/Python parity, API tests, and in-memory UI tests run independently. The deployed GitHub Pages preview can be tested directly.

## Five-pass improvement log

1. **Simpler UI:** compact ticket list, larger type, clearer sections, responsive mobile queue and progressive engine settings.
2. **Smoother workflow:** per-case draft and review state; async results belong to the initiating case and cannot overwrite edits.
3. **Useful support workflow:** checkable steps, case notes, tailored reply templates, routing explanation, human-reviewed JSON/Markdown reports.
4. **Interactive public demo:** client-side custom-ticket analysis, shared rule/runbook inputs, live browser evaluation, 56 complete-output runtime parity cases.
5. **Quality and usability:** searchable runbooks, filterable and rerunnable evaluation, mobile plan focus, keyboard shortcut, model refresh safety, improved asynchronous and review-invalidation tests.

See [project notes](docs/PROJECT-NOTES.md) for design tradeoffs and the interview walkthrough; [evaluation results](docs/evaluation.json) are reproducible offline.

## Scope

Relay is a prototype, not a production service desk or safety guarantee. Before using real tickets, replace synthetic policies with approved internal knowledge, add access control and audit logs, test on independently annotated redacted tickets, strengthen privacy controls, and evaluate the installed model and native window on the actual deployment machine. Relay never claims to fix or send anything automatically.
