# Relay — Local IT Support Copilot

A portfolio prototype for the intersection of AI product development, IT support and cybersecurity. Relay turns a synthetic help-desk ticket into a **source-backed triage plan**, evidence citations, escalation guidance and an editable customer reply. A reviewer must approve the proposal before exporting or copying a reply. It does not execute commands, update accounts, send emails or interact with production infrastructure.

## Try it in under a minute

**No account, API key, paid service or dependencies required for the core app.** Python 3.10+ works on Windows, macOS and Linux.

```sh
python launch.py
```

On Windows you can double-click `Start-Relay.bat` instead. A browser opens to `http://127.0.0.1:8787`. To use another port: `python launch.py --port 8788`.

For a standalone **desktop window** (optional):

```sh
python -m pip install -r requirements-desktop.txt
python launch.py
```

PyWebView opens a native window when installed; use `--browser` to use your existing browser instead. Linux may require PyWebView's platform-specific GUI dependencies. See [PyWebView installation](https://pywebview.flowrl.com/guide/installation.html). The main app and API require only Python's standard library.

For just an interactive sample-only preview, open `docs/Relay-Interactive-Demo.html`. It works offline with 12 precomputed sample outcomes and has no backend or model calls. Run the full desktop app to analyze any custom synthetic ticket.

## Optional local AI (Ollama)

1. Install [Ollama](https://ollama.com/download) locally.
2. Run `ollama pull qwen2.5:3b` (or choose another locally installed model).
3. Start Ollama, then launch Relay and choose **Ollama · local model** in the engine selector. Relay discovers installed local models and lets you choose one without editing configuration.

Use `RELAY_MODEL` to choose a different installed model. macOS/Linux example: `RELAY_MODEL=qwen2.5:3b python launch.py`. Windows PowerShell: `$env:RELAY_MODEL="qwen2.5:3b"; python launch.py`.

The optional local LLM ranks **existing runbook step IDs** with an Ollama JSON schema. The app validates every ID against the retrieved article's approved steps and preserves the runbook's sequence, including safety prerequisites. The model cannot author new commands or change escalations. A local-model failure is visible and falls back to the deterministic plan. Security/outage, ambiguous, and prompt-injection-like requests are routed for human action without calling the model.

Reference: [Ollama API quickstart](https://docs.ollama.com/quickstart), [structured outputs](https://docs.ollama.com/capabilities/structured-outputs). No remote model endpoint or API key is configured. Explicit cloud-tagged model names and remote-tagged model listings are excluded; choose a model actually installed on your own machine. For defense in depth, [disable Ollama cloud features](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features) using `OLLAMA_NO_CLOUD=1` when starting Ollama.

> **Verification boundary:** the real Ollama model and native PyWebView window require a computer with those dependencies. The project tests the HTTP/schema contract with a mock, malformed model outputs and deterministic fallback. No claim is made that the real model was executed in this environment.

## Demo flow

1. Open a sample ticket or create a fictional request.
2. Click **Analyze ticket**.
3. Inspect recommended steps, clickable knowledge base citations, routing and escalation.
4. Review the editable reply and check the human-review attestation.
5. Copy the approved draft or download a review JSON. Nothing is sent.
6. Open the **Evaluation lab** to inspect the reproducible offline benchmark.

## Architecture

```text
   Desktop shell / browser        Python HTTP API (loopback only)
  ┌─────────────────┐    JSON    ┌───────────────────────────────┐
  │ Queue + request ├───────────►│ Redact common sensitive data    │
  │ Evidence & plan │            │ Safety / insufficiency routing │
  │ Human review    │◄───────────┤ Keyword + IDF retrieval        │
  └─────────────────┘            │ Approved runbook planner       │
                                 │ Optional local Ollama ranker  │──► localhost only
                                 │ Validate IDs; preserve order   │
                                 └─────────────────┬─────────────┘
                                                   ▼
                                       12 synthetic KB runbooks
```

- **Retrieval:** token frequency weighting, exact multiword tag matches, deterministic ranking and low-evidence fallback. This is lexical retrieval, not embedding/vector search.
- **Grounding:** each proposed action is a verbatim approved synthetic runbook step with its article ID. Retrieved evidence displays match terms and scores; scores are relevance heuristics, not confidence probabilities.
- **Safety:** conservative escalation, fixed action order, no execution or outbound messages, model output allowlist, input size validation and loopback-only API with origin/host checks. The model sees ticket text after pattern-based redaction, never logs.
- **Privacy:** demo data is synthetic. No persistent history, credentials, analytics or third-party API endpoints. Ticket and review state exist in memory; the user can export an analysis after review. Pattern redaction is **not** comprehensive PII or secrets detection; do not paste actual company tickets.
- **Testing:** automated unit tests cover retrieval, safety, model contract, malformed outputs, HTTP routes, review provenance and adversarial inputs. The offline evaluation is a distinct handcrafted synthetic suite, not a production benchmark or independent held-out validation.

## Evaluation & development

```sh
python -m unittest discover -s tests -v
python -m relay.evaluate
python build_preview.py
node --check web/app.js
node tests/ui_logic.cjs
```

Optional browser smoke test:
```sh
python -m pip install playwright
python -m playwright install chromium
python tests/browser_smoke.py
```

Set `CHROMIUM_EXECUTABLE` if using a system browser. The smoke test exercises queue selection, sources, review gating and export, model failure and mobile sizing. The browser executable was unavailable in the build environment, and its download was denied; this optional browser test is supplied but was not executed to completion here. Core API and model-contract tests and a separate in-memory JavaScript UI-workflow harness are verified. The harness checks interaction logic, not visual layout.

The current synthetic suite is 24 cases across network, identity, security, workstation, applications, incident routing, ambiguity and injection-like text. See [docs/evaluation.json](docs/evaluation.json) for the measured offline results and [docs/PROJECT-NOTES.md](docs/PROJECT-NOTES.md) for tradeoffs and a short interview walkthrough.

## Scope / next iteration

Relay is a prototype, not a production service desk. Before using real tickets: replace synthetic policies with approved internal runbooks; add access control and audit logs; evaluate on independently annotated redacted tickets; improve robust privacy and adversarial handling; test model quality and latency on the target machine. The project deliberately never claims to fix or send anything automatically.
