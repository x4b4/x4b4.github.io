# Relay user and developer guide

**[Try Relay online](https://x4b4.github.io/relay/)** · [Source](https://github.com/x4b4/x4b4.github.io/tree/main/relay/source)

I wanted to explore how AI could help with everyday IT tickets, so I used AI to build and iterate on Relay. You give it a support ticket, it finds the right guide, and it walks you through fixing the problem. You don't need to know much about IT to follow it.

## How to use it

1. **Pick a ticket.** There are 20 practice tickets, or you can write your own in normal words, like "my laptop won't turn on". A short title is enough to start; add details if you have them.
2. **Follow the steps.** Each one tells you how to do it on Windows or Mac and what the result means. Completed steps fold away. Choose **Next step** to resume a partly finished plan, or **Show details** to read a completed step again. Open a cited guide and choose **Back to step** to return where you left off. After adding a question, choose **View reply** to jump to the draft. Use **Your notes** to record what you found before or while getting a plan. Changing a note requires a fresh review, even if a replacement plan fails. Opened notes, handoff panels, explanations, step details and guides stay open when you return to the same plan.
3. **Say what happened.** If a step fixes it, press **This fixed it**. Only the steps you tried remain visible; choose **Undo** on that step to restore the full checklist. Relay can write the closing reply. If you run out of steps, it writes a handoff note with the plan's warnings and everything you tried, plus a suggested reply. Immediate handoffs keep their original safety-specific reply and do not wait for the checks to finish. Choose **Handoff note** at the top of a plan that needs to be passed on to jump to the note without changing the reply or its review. Relay asks before replacing a reply you edited. Undoing an outcome restores the plan reply unless you edited it. Correcting a ticket keeps your edited draft (including added questions) or imported draft, but clears the old plan and approval. When replacing a plan, you can also choose to keep an edited reply and review it again.

Relay only gives advice. It doesn't change anything on a computer or send anything. Copying or saving a reviewed report becomes available only after you approve the reply. The saved report records who or what selected the guide, the actual plan engine and the question’s guide source. The Markdown report highlights the next action, keeps a resolved ticket’s original question as context, and lists only guides cited in the report (the JSON retains every retrieved match). The copied handoff note also identifies the actual engine and cites the guides for the steps it lists.

## What it can do

- **21 guides** for things like Wi-Fi, passwords, printers, VPN, browser certificate warnings, slow computers, no sound and computers that won't turn on. Search guide text and handoff conditions using several words in any order, like `printer offline`, or use a guide directly for your ticket, even with just a title. See how many guides match. Press Enter to open a single match, or use Up/Down and Home/End to browse results. Your guide search and open articles stay in place while you work.
- **It knows when to stop.** Scams, unrequested sign-in approvals, big outages, and safety problems like a swollen battery get handed off right away. Repeated approvals prompt an identity check before guide or AI selection, instead of assuming compromise.
- **It asks first when a ticket is vague.** "It's broken, help" gets a question, not a guess.
- **You can pick the guide yourself.** If Relay gets it wrong, choose another one unless a safety rule applies. Relay asks before replacing checked steps or an edited or approved reply. If a replacement fails or you stop waiting, your previous plan stays.
- **It hides private details** it recognizes in generated ticket evidence, including quoted passwords and tokens. It can miss some; your original ticket, edited notes and drafts are not scrubbed. Use made-up tickets only.
- **Review queue.** Search ticket details, status (like Fixed), urgent priority, requester, team, your notes or the current plan’s guide and route using words in any order. See how many tickets match; clear combined filters or empty results in one click. Press Enter in the search to open one match, or use Up/Down and Home/End to browse the matching tickets without selecting them. Use **Needs plan** to find tickets without a plan, urgent first, including reopened work. After getting a plan, **Next ticket** opens the next matching ticket without starting its analysis. Choose **To review** to find plans that still need approval, urgent first. Use **Resume** to find partly completed troubleshooting plans, even if you already approved the reply. After a fix or the last attempted step, choose **Next unfinished** to open the next matching plan without changing its work or review. When plans need to be handed off, **Hand off** shows safety escalations and exhausted plans, urgent first, even after reply approval. **Next handoff** moves through matching plans without marking them sent. **Need info** finds clarification plans, even after the reply is approved. **Next clarification** opens the next matching plan without changing its work or review. The filter appears only when needed; exhausted plans still belong to **Hand off**. **Fixed** appears when you mark at least one ticket fixed, regardless of reply approval. Search for the step or action that fixed it, and use **Next fixed** to browse matching tickets. Undo removes the recorded fix from the queue and search. The **Urgent** filter includes both tickets marked urgent and plans Relay escalates as urgent. After approval, choose **Next review** to open the next pending plan (urgent first); it stays within your search while you're in **To review**. Editing an approved draft puts it back in the queue. On phones, reopening a ticket takes you to its plan. Use **Details** to check the ticket and **View plan** to return without starting a new plan. **Tickets** returns you to the same list without losing your place or progress. Remove your own or imported tickets after confirming. Removing a filtered match opens its neighbor if one remains. Reset a worked-on sample without losing other work. Sample tickets always remain.
- **You can save your work** to a file and open it later. Use **Download this ticket** to save just the selected worked-on ticket when there are several. Use **Download matches** to save only worked-on tickets in your current search or filter. The workspace counts unsaved tickets and shows **Download unsaved** when that is a different set of tickets from the other download options. Closing Save / open while a file is opening cancels that import. Files use the same limits. Plans, step progress and approvals are not restored. Nothing is saved automatically. Your browser may warn before you leave with unsaved ticket text, notes or replies. If two or more visible tickets have approved replies, **Save reviewed reports** downloads those reports together as Markdown, respecting the current queue and search. Only the exact workspace download or opened file covers unsaved work, not another ticket or a reviewed report. The warning cannot confirm a file reached disk or that every device will prompt.
- **You can check my testing.** The **Test results** button checks built-in matching on 52 fictional practice tickets, even if local AI is selected. Expand **Next move breakdown** for matched / tested separately for handoffs, questions and troubleshooting. Choose a row to filter by expected next move; choose it again or clear its chip to see other moves. Counts still use the whole fictional benchmark, even when you filter results. Search by ticket, guide or next move. Enter opens a single match; Up/Down and Home/End browse results without trying a ticket. Open a result to see the guide, next move and whether every step cites a retrieved guide. Choose **Copy link** to share just that fictional case, or **Try ticket** to inspect it in a fresh ticket. Its unchanged built-in plan shows whether the guide and next move match the authored expectation. Open Test results again after trying a case to return to the same result, search and filters. **Save results** downloads the full synthetic offline run as JSON, including expected and actual answers, metrics and its scope. It never includes your workspace.

## Run it on your computer

Run the commands in this guide from the Relay source folder (the folder containing `launch.py`).

You need Python 3.10 or newer. On Windows, double-click `Start-Relay.bat`. On Mac, use `Start-Relay.command`. Or run:

```sh
python launch.py
```

It opens at `http://127.0.0.1:8787`. You can also open `docs/Relay-Interactive-Demo.html` by itself, even offline.

For a native desktop window, optionally install PyWebView:

```sh
python -m pip install -r requirements-desktop.txt
python launch.py
```

Use `--browser` to use the default browser instead. See [PyWebView's installation guide](https://pywebview.flowrl.com/guide/installation.html) for platform dependencies. No GUI package is required for the core browser-based local app.

## Use a local AI model (optional)

1. Install [Ollama](https://ollama.com/download) locally.
2. Pull a local model, for example `ollama pull qwen3:8b` (about 5 GB).
3. Start Ollama, launch Relay, open **Advanced: use local AI**, choose **Ollama**, and select an installed model.

Model refresh keeps your selected model, plan and review. Switching tickets during model discovery shares the existing request. If an explicit model is no longer listed, choose another one or keep it and use the existing safe fallback on the next plan. The default option follows the server recommendation. Relay discovers models at loopback only and filters explicit cloud or remote listings. For defense in depth, [disable Ollama cloud features](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features) when starting Ollama. The default model can be selected through `RELAY_MODEL` (e.g. `RELAY_MODEL=qwen3:8b python launch.py` on macOS/Linux; PowerShell: `$env:RELAY_MODEL="qwen3:8b"; python launch.py`).

With the AI on, it reads the ticket and picks one guide from Relay's list, or says that none of them fit. That helps a lot when a ticket doesn't use the usual words. I wrote 47 tickets in everyday language and tried both ways on my Mac:

| | Right guide |
|---|---|
| Built-in word matching, at the time | 24 of 47 |
| `qwen3:8b` | 46 of 47 |
| `gemma3:4b` (first 21 tickets only) | 14 of 21 |

Word matching has improved since. In the earlier word-matching update, 114 new everyday tickets written by an AI that hadn't seen Relay's word lists went from 56 right to 96. [The tickets](../data/unseen_cases.json) are a test: don't tune the word lists on them.

The model still got one wrong: it sent "the letter e does not type anymore" to the network guide. You can see every answer in [ai-check.txt](ai-check.txt), or run it yourself with `python -m relay.ai_check`. I wrote the tickets myself, so this compares the two ways. It doesn't show how either would do on real tickets.

The safety rules always run before the AI, even when the problem is split across the ticket title and details. It can't turn off a handoff for a scam, an outage or a swollen battery.

The local LLM also ranks existing runbook step IDs and selects one curated clarification question using a [JSON schema](https://docs.ollama.com/capabilities/structured-outputs). Relay validates each step and question ID against the retrieved runbook and preserves the authoritative runbook order. The model cannot invent executable actions, questions, or change security escalations. If a model is unavailable or invalid, Relay visibly falls back to the offline planner. The public browser demo does **not** run an LLM.

I tested this with real Ollama models on a Mac. I haven't tested the PyWebView desktop window yet.

## How it works

```text
   Browser demo (JavaScript)          Desktop app (Python, loopback API)
           │                                  │
           ├──── shared runbooks, patterns ───┤
           ▼                                  ▼
   redact → classify → retrieve       redact → classify → retrieve
           │                                  │
           │                    optional local LLM: guide, steps, question
           │                                  │  validate IDs, preserve order
           └─────────── source-backed plan ────┘
                                  │
                     question · checklist · notes · review
                                  │
                        copy or export locally
```

- **Retrieval:** lexical search with document-frequency weighting and exact phrase matches, tested against two runtime implementations. Relevance scores are not calibrated confidence.
- **Grounding:** each step maps to a runbook ID; compare it against the source. The model can highlight relevant steps, not invent commands.
- **Safety:** deterministic security/outage escalation and prompt-injection-like text handling; bounded input, pattern-based redaction, fixed action order, local host/origin protections, and an explicit human review gate.
- **Privacy:** no persistent ticket history or analytics. Use **fictional data only**. Regex redaction is a limited demonstration, not a comprehensive privacy control or authorization boundary.
- **UX:** responsive, keyboard-friendly workflow, search and filters, progressive disclosure, per-case session state, explicit workspace export/import, review invalidation after edits, stop-waiting control, and downloadable reports.

## Tests

```sh
python -m unittest discover -s tests -v
python -m relay.evaluate
python build_preview.py
python build_site.py --check
node tests/workspace_codec.cjs
node tests/browser_parity.cjs
node tests/ui_logic.cjs
```

There are 70 Python tests, 445 plans that have to match exactly in Python and in the browser, and a test that clicks through the whole workflow. `tests/browser_smoke.py` does the same in a real browser and needs Playwright. They all [run on GitHub](https://github.com/x4b4/x4b4.github.io/actions/workflows/relay-tests.yml) when I change something.

Relay gets all 52 practice tickets right, but I wrote those tickets myself. That shows my changes didn't break anything. It doesn't show how it would do on real ones.

## What it isn't

Relay is a project, not something a company should run as it is. The tickets and company rules are made up. Before using it for real, you'd want your own guides, logins, a record of who did what, and testing on real tickets. I also haven't tested the desktop window with this build.

More about how it changed over time is in the [project notes](PROJECT-NOTES.md).
