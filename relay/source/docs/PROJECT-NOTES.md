# Relay build notes

## Why this belongs in a tech portfolio

A basic chat interface is easy to reproduce. Relay demonstrates a product workflow: retrieval, prioritized triage, constrained model integration, tool safety, evidence, an explicit review stage, reproducible evaluation and a no-cost local deployment path. It connects help-desk knowledge to software engineering and applied AI.

### A 90-second demo

- Select HD-2401 and analyze the Wi-Fi ticket. Show ranked KB-101, its source-backed steps, and why a single affected device changes the triage plan.
- Click a citation and show the actual synthetic runbook evidence.
- Edit the draft, mark it reviewed, then export a JSON review. Emphasize that it never sends messages.
- Select HD-2402. Show that unexpected MFA approval prompts escalate rather than sending account recovery instructions to a model.
- Open the Evaluation lab. Explain the 24-case synthetic regression suite, what it measures and what it cannot prove.
- On a computer with Ollama running, enable the local AI engine; show AI focus badges. Explain that the model recommends only approved IDs and never changes safety ordering. If model execution is unavailable, demonstrate the explicit fallback and say why.

## Engineering choices and limitations

1. **No fantasy confidence number.** Lexical relevance scores are retrieval scores, not calibrated probabilities.
2. **Model is bounded.** The deterministic engine owns routing, knowledge selection and step sequence. The optional LLM only prioritizes approved step IDs; malformed, hallucinated and duplicate IDs fall back safely.
3. **Human review.** The app gates local copy/export; editing a reviewed draft invalidates that review. The check is a UI control, not a cryptographic signature or a production access-control mechanism.
4. **Data minimization.** Ticket processing and optional model are local. Regex redaction is a starter safeguard and may miss secrets or sensitive data. Never use real tickets in this prototype.
5. **Tradeoffs.** The deliberately small corpus is easy to audit and evaluate, but generalization to unfamiliar support requests is not known. Production would require authorized internal sources, versioned citations, authentication, audit logging and independent evaluation.

## Iterations

- **v0.1 Foundation:** 12 synthetic runbooks, 12 sample tickets, local HTTP API; offline lexical retrieval, citations, safety routes and customer reply.
- **v0.2 Product workflow:** responsive three-pane interface, queue search and filters, clickable citation details, edited reply review and local JSON export.
- **v0.3 AI and quality:** optional local Ollama JSON-schema selection, validated IDs, fixed runbook ordering, transparent fallback; 24-case synthetic evaluation, local host/origin protections, desktop window launcher and interactive offline preview.

- **v0.4 Local model operations:** installed-model discovery, cloud-tagged model blocking, endpoint-level model checks, a portable sample-only interactive preview, and an in-memory JavaScript workflow harness.
