# Relay: portfolio case study

## Problem

IT support requests often arrive as short, incomplete descriptions. A useful tool must help the analyst find a grounded next step without confusing a plausible reply with proof that an issue is resolved.

## Approach

Relay uses a small synthetic knowledge corpus, deterministic lexical retrieval, explicit security/incident routing, and source-backed step selection. A local LLM can identify which approved steps merit focus, but cannot change critical step order, invent citations, execute commands, or send messages. The public web demo provides the same offline engine in JavaScript so recruiters can test custom fictional tickets without installing a model. Explicit workspace files let a user carry fictional cases to another session while making prior approval unusable after import.

## Ten deliberate passes

| Pass | What could be better? | Change + validation |
|---|---|---|
| 1: Interface | Three dense columns, four metric cards and prominent engine configuration distracted from the action. | Compact identity/queue, clearer hierarchy, larger type, collapsible mobile queue, engine settings disclosure. Existing 37 tests and UI harness passed. |
| 2: Workflow | Changing tickets discarded the proposed response, and request state was global. | Per-ticket session drafts, plans, and review; revision tokens isolate delayed requests and edits. Existing 37 tests and updated interaction harness passed. |
| 3: Function | Generic replies and JSON-only export were less useful for a real help-desk process. | Checkable steps, notes, contextual reply templates, decision reasons, reviewed JSON/Markdown exports. 39 Python tests and expanded UI harness passed. |
| 4: Product demo | Static precomputed sample-only preview was not representative of a working app. | Implemented a dependency-free browser planner with shared safety configuration; free-form fictional tickets and real browser evaluation. 56 complete-output cross-runtime parity cases and UI harness passed. |
| 5: Quality | Long reference lists, review friction, mobile navigation, and status race conditions could reduce trust. | Search runbooks, filter/rerun benchmark, mobile focus and keyboard shortcut, prevent blank reviewed replies and stale models, validate asynchronous isolation, document tradeoffs. Full regression suite passed. |

## Better word matching

The website has no AI, so it missed half of the tickets written in everyday words. Now each guide also has a list of the ways people describe the problem, like "takes ages" or "nothing comes out". A scam described in everyday words also raises the security alarm.

## Version 1.6: the AI picks the guide

Before this, the local model could only highlight steps after word matching had already picked a guide. If the words were wrong, the AI couldn't help. Now it reads the ticket and picks one guide from the list, or says none of them fit.

I tried two models on practice tickets I wrote. `gemma3:4b` was only a little better than word matching. `qwen3:8b` got 46 of 47. I also tried giving it each guide's keywords, and that made it worse, so I left them out.

I also added a way to pick another guide yourself, since the website doesn't use AI and word matching gets some tickets wrong.

## Version 1.5: made for beginners

The older version told you what to check but not how. I rewrote every step to say how to do it and what the result tells you, added the "This fixed it" button and the automatic handoff note, added guides for no sound and computers that won't turn on, made it understand everyday wording better, and added a safety rule for swollen batteries, smoke and spills.

## 90-second interview demo

1. Enter a custom fictional ticket: “I connected to the VPN, but our internal site won't load while public websites work.” Get a plan and point out KB-104, the reason, and its cited steps.
2. Check off a step and point out how it explains what to do and what the result means. Press "This fixed it" and show the closing reply, or finish every step to show the handoff note. Copying a reply stays off until you approve it.
3. Switch to an unexpected MFA sample. Explain why safety routing takes priority and why the model is skipped.
4. Open Test results. Explain the authored synthetic test cases, retrieval metrics and what 96 complete-output cross-runtime parity cases establish—and what they don't.
5. If local Ollama is available, run the desktop app and choose a local model. Show its validated focus selections and curated clarification question; preserve the sequence and explain the fallback. The web demo is offline rules, not an LLM.

## Portfolio highlights and limitations

- **Product design:** moved from a dense prototype to a task-focused, progressive layout with a browsable queue and case workspace.
- **Engineering:** state isolation, structured outputs, allowlisted evidence, two matching execution paths, repeatable evaluation, local-only transport and failure recovery.
- **Testing:** 50 Python tests, 96 full-output cross-runtime cases, UI workflow and delayed-result regression checks. Synthetic benchmark is not independent validation or a production quality claim.
- **Ownership and review:** the app is AI-assisted work. A candidate should run it, read the code, verify the architecture, and explain what they learned before making claims in an interview.
- **Real-world limits:** the corpus is fictional. A real deployment needs approved policies, audit/security controls, independent redacted evaluations, more robust privacy protections, and measured local-model quality/latency. No native GUI or real Ollama execution was verified during the build.

## Suggested next development topic

Add an independently labeled set of difficult, multi-issue tickets and measure retrieval recall and escalation errors. Compare a vector retrieval adapter against lexical retrieval under the same dataset, and document when the added complexity is worth it.
