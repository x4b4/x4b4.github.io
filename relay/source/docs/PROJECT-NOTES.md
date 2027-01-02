# Relay: portfolio case study

[Try the public demo](https://x4b4.github.io/relay/) · [Source and current tests](../README.md) · [Full guide](USER-GUIDE.md)

## Problem

IT support tickets often arrive with incomplete descriptions. Relay was built with AI assistance to help someone find the right troubleshooting steps, check the evidence and draft a reply without treating an AI answer as proof that a problem is fixed.

## Design decisions

- **Ground the plan in existing guides.** Both the offline browser engine and Python app retrieve from the same 21 runbooks. The optional local Ollama model selects a guide, highlights existing steps and chooses a curated question. Relay validates those IDs, keeps the guide's step order and falls back to built-in matching.
- **Safety before suggestions.** Security incidents, widespread outages and physical hazards take precedence over keyword matching or model selection. [Unexpected sign-in approvals (EV-06)](https://x4b4.github.io/relay/#test-results/EV-06) demonstrates an urgent handoff. Repeated approvals with unclear origin ask for clarification first. Mixed security and hardware incidents retain the stop-use warning.
- **Keep the human in control.** The checklist explains each step and what its result means. A recorded fix is separate from approving a reply. Correcting the ticket invalidates an old plan and its approval; returning to another ticket preserves that ticket's work. Revision checks prevent late model responses from replacing newer work.
- **Make the process easy to inspect.** The dense early interface evolved into a searchable queue, a mobile-friendly ticket workspace and an explicit review step. Workspace downloads preserve fictional ticket text, notes and drafts, but never restore approvals or step progress.

## 90-second demo

1. Enter the fictional ticket: “I connected to the VPN, but our internal site won't load while public websites work.” Select **Get a plan**. Relay chooses KB-104. Open a cited guide to check where the instructions came from.
2. Record the first step, then mark **Look at the VPN** as fixed. Choose **Write the closing reply**. Copy and report export remain unavailable until the reply is approved. Nothing is sent automatically.
3. Open [EV-06](https://x4b4.github.io/relay/#test-results/EV-06) and select **Try ticket**, then **Get a plan**. Show the urgent KB-103 handoff and explain why normal troubleshooting and model selection must not take priority.
4. Open [Test results](https://x4b4.github.io/relay/#test-results). Explain expected versus actual guide and next move, and the cited steps. These are authored fictional tests, not a measurement of production-ticket accuracy.

## Evidence and limitations

- [Current test commands and counts](../README.md) identify the Python and browser checks. [Cross-runtime parity tests](../tests/browser_parity.cjs) compare complete outputs; [the synthetic benchmark](evaluation.json) checks guide selection, next move and citation validity.
- An [earlier local-model experiment](ai-check.txt) recorded 46 of 47 guide matches for qwen3:8b versus 24 of 47 for built-in word matching at the time. It also recorded a wrong answer. The [full guide](USER-GUIDE.md#use-a-local-ai-model-optional) describes that historical experiment; the current browser demo runs rules, not an LLM. Offline tests do not revalidate native desktop windows or live Ollama execution.
- Use fictional data only. Redaction is limited, and edited ticket text, notes and drafts are not scrubbed. Relay does not change devices or send replies. A real deployment would need approved policies, privacy and audit controls, independent evaluation and measured model reliability. A useful next experiment is an independently labeled set of difficult, overlapping tickets before adding more retrieval complexity.
