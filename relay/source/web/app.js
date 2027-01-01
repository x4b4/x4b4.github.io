'use strict';

const $ = id => document.getElementById(id);
const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};
const add = (parent, ...nodes) => { parent.append(...nodes); return parent; };
const tag = (text, cls = '') => el('span', 'tag ' + cls, text);
const state = { tickets: [], cases: new Map(), kb: [], selected: null, filter: 'all', nextCustom: 1, models: [], modelDefault: '', modelStatus: 'Not checked', evaluationData:null, evaluating:false };

function makeCase(ticket) {
  return { ticket, title: ticket.title, description: ticket.text, urgency: ticket.severity, mode: 'offline', model: '', revision: 0, guide: '', busy: false, controller:null, previousPlan: null, analysis: null, reply: '', pendingReply: '', restoredDraft: false, editedReply: false, reviewed: false, reviewedAt: null, checkedSteps: new Set(), solvedBy: '', notes: '', readyNotesOpen: false, error: '', custom: ticket.custom || false };
}
const current = () => state.cases.get(state.selected);
const active = c => c && state.selected === c.ticket.id && state.cases.get(c.ticket.id) === c;
// The title and optional details form one input for both planner entry points.
const ticketText = c => [c.title.trim(), c.description.trim()].filter(Boolean).join('\n');
// Practice tickets stay in the queue, but only changed ones need a reset action.
const canDiscard = c => c && (WorkspaceCodec.touched(c) || c.busy || c.error || c.mode !== 'offline' || c.model);
const needsPlan = c => !c.analysis && !c.busy;
const needsReview = c => Boolean(c.analysis) && !c.busy && !c.reviewed;
// Approval is a reply review, not a troubleshooting outcome.
const needsResume = c => Boolean(c.analysis) && !c.busy && !c.solvedBy && c.checkedSteps.size > 0 && c.checkedSteps.size < c.analysis.steps.length;
// The plan may escalate a ticket whose original urgency was Normal.
// A draft approval is not a completed handoff; Relay cannot send it.
const needsHandoff = c => Boolean(c.analysis) && !c.busy && !c.solvedBy &&
  (c.analysis.decision === 'escalate' || stuck(c));
// A clarification reply can be approved before the requester supplies details.
// A fixed outcome is recorded by the person, separately from reply approval.
const isFixed = c => Boolean(c.analysis && !c.busy && c.solvedBy);
const needsInfo = c => Boolean(c.analysis) && !c.busy && !c.solvedBy &&
  c.analysis.decision === 'clarify' && !needsHandoff(c);
const isUrgent = c => c.urgency === 'urgent' || c.analysis?.priority === 'urgent';
const queuePriority = c => c.urgency === 'urgent' ? 'Urgent' : isUrgent(c) ? 'Urgent plan' : '';
const orderedCases = () => [...state.cases.values()].sort((a,b)=>Number(b.custom)-Number(a.custom) || (a.custom&&b.custom ? b.ticket.id.localeCompare(a.ticket.id,undefined,{numeric:true}) : 0));
// Remember only the portable fields from each explicit download/open, in this
// tab's memory. No autosave, no restored approvals, and no new file format.
const savedWork = new WeakMap();
function isUnsavedWork(c) {
  if (!WorkspaceCodec.touched(c)) return false;
  const saved = savedWork.get(c);
  if (!saved) return true;
  const entry = WorkspaceCodec.reviewSafeEntry(c);
  return Object.keys(entry).some(key => saved[key] !== entry[key]);
}
function hasUnsavedWork() {
  return [...state.cases.values()].some(isUnsavedWork);
}
let leaveGuardActive = false;
function warnBeforeLeaving(event) {
  if (!hasUnsavedWork()) return;
  event.preventDefault();
  event.returnValue = '';
}
function updateLeaveGuard() {
  // Register only while there is unsaved portable work. A clean tab should
  // not get a prompt or be kept out of browser history caching unnecessarily.
  const unsaved = hasUnsavedWork();
  if (unsaved === leaveGuardActive) return;
  if (unsaved) window.addEventListener?.('beforeunload', warnBeforeLeaving);
  else window.removeEventListener?.('beforeunload', warnBeforeLeaving);
  leaveGuardActive = unsaved;
}

// Stay within the active review queue, including its search. From other
// views, the shortcut still opens the full urgent-first review queue.
function nextPendingReview(all = orderedCases()) {
  if (state.filter === 'pending') return matchingQueueCases(searchWords($('search').value), all)[0];
  return all.find(c => needsReview(c) && isUrgent(c)) || all.find(needsReview);
}

// Every typed word must match, regardless of field, case or word order.
const searchWords = value => value.trim().toLowerCase().split(/\s+/).filter(Boolean);
function matchesWords(words, fields) {
  const text = fields.join(' ').toLowerCase();
  return words.every(word => text.includes(word));
}
function ticketQueueStatus(c) {
  let status = c.reviewed ? 'Reviewed' : c.busy ? 'Analyzing' : needsReview(c) ? 'To review' : c.ticket.age;
  if (c.analysis && !c.busy) {
    if (c.solvedBy) status += ' · Fixed';
    else if (needsHandoff(c)) status += ' · Pass on';
    else if (needsInfo(c)) status += ' · Need info' + (c.checkedSteps.size ? ' · ' + c.checkedSteps.size + '/' + c.analysis.steps.length : '');
    else if (c.checkedSteps.size) status += ' · ' + c.checkedSteps.size + '/' + c.analysis.steps.length;
  }
  return status;
}
function queueSearchFields(c) {
  // Include only the guide actually used by the current plan, not alternatives.
  const guide = c.analysis?.sources[0];
  // Search what actually fixed a ticket, not every suggestion in its plan.
  const fixedStep = isFixed(c) ? c.analysis.steps.find(step => step.id === c.solvedBy) : null;
  return [c.ticket.id, c.title, c.description, c.ticket.team, c.ticket.requester, c.notes,
    guide?.id, guide?.title, c.analysis?.route, ticketQueueStatus(c), queuePriority(c), fixedStep?.title, fixedStep?.fixed];
}
function matchingQueueCases(q, all = orderedCases()) {
  const data = all.filter(c => matchesWords(q, queueSearchFields(c))
    && (state.filter === 'all' || (state.filter === 'custom' && c.custom) || (state.filter === 'urgent' && isUrgent(c)) || (state.filter === 'unplanned' && needsPlan(c)) || (state.filter === 'pending' && needsReview(c)) || (state.filter === 'resume' && needsResume(c)) || (state.filter === 'handoff' && needsHandoff(c)) || (state.filter === 'info' && needsInfo(c)) || (state.filter === 'fixed' && isFixed(c)) || (state.filter === 'reviewed' && c.reviewed)));
  // Work queues show urgent tickets first, keeping the usual order within each priority.
  if (state.filter === 'pending' || state.filter === 'unplanned' || state.filter === 'resume' || state.filter === 'handoff' || state.filter === 'info') data.sort((a,b) => Number(isUrgent(b)) - Number(isUrgent(a)));
  return data;
}
// Work queues use one contextual shortcut. Finishing troubleshooting or
// approving a reply does not send a handoff; retain the active search and order.
function nextWorkTicket(c, matches) {
  if (!c?.analysis || c.busy || !matches.length) return null;
  if (state.filter === 'unplanned' && needsPlan(matches[0])) return matches[0];
  if (state.filter === 'resume' && (c.solvedBy || (c.checkedSteps.size > 0 && stuck(c))) && needsResume(matches[0])) return matches[0];
  // Browse visible handoffs, clarifications or fixed tickets once, not a cycle; opening
  // another plan does not resolve or approve anything. Start at the top if outside.
  if (state.filter === 'handoff' || state.filter === 'info' || state.filter === 'fixed') return matches[matches.indexOf(c) + 1] || null;
  return null;
}
function queue(resetScroll = false) {
  const selected = current(), discard = $('removeTicket');
  discard.hidden = !canDiscard(selected);
  discard.textContent = selected?.custom ? 'Remove ticket' : 'Reset sample';
  const q = searchWords($('search').value);
  const all = orderedCases();
  const data = matchingQueueCases(q, all);
  const filtered = state.filter !== 'all' || q.length > 0;
  $('queueCount').textContent = filtered ? data.length + '/' + all.length : all.length;
  const countStatus = $('queueCountStatus'), countText = filtered ? data.length + ' of ' + all.length + ' tickets shown' : all.length + ' tickets';
  if (countStatus.textContent !== countText) countStatus.textContent = countText;
  const clearFilters = $('clearQueueFilters');
  // Single matching filters already have an All pill or the search clear.
  clearFilters.hidden = !filtered || (data.length > 0 && (state.filter === 'all' || !q.length));
  if (clearFilters.hidden && document.activeElement === clearFilters) $('search').focus({preventScroll:true});
  $('urgentCount').textContent = all.filter(isUrgent).length;
  $('reviewCount').textContent = all.filter(c => c.reviewed).length;
  $('unplannedCount').textContent = all.filter(needsPlan).length;
  $('reviewPendingCount').textContent = all.filter(needsReview).length;
  $('resumeCount').textContent = all.filter(needsResume).length;
  // Show extra work filters only when needed. Keep the selected one
  // reachable if its last matching ticket changes.
  for (const [filter, countId, predicate] of [['handoff', 'handoffCount', needsHandoff], ['info', 'infoCount', needsInfo], ['fixed', 'fixedCount', isFixed]]) {
    const count = all.filter(predicate).length;
    const pill = [...$('filters').querySelectorAll('button')].find(p => p.dataset.filter === filter);
    $(countId).textContent = count;
    pill.hidden = !count && state.filter !== filter;
    if (pill.hidden && document.activeElement === pill) $('search').focus({preventScroll:true});
  }
  const nextReview = $('nextReview');
  if (nextReview) {
    nextReview.hidden = !current()?.reviewed || !nextPendingReview(all);
    if (nextReview.hidden && document.activeElement === nextReview) $('search').focus({preventScroll:true});
  }
  const nextTicket = $('nextPlanTicket');
  if (nextTicket) {
    nextTicket.hidden = !nextWorkTicket(selected, data);
    const resume = state.filter === 'resume', handoff = state.filter === 'handoff', info = state.filter === 'info', fixed = state.filter === 'fixed';
    nextTicket.textContent = handoff ? 'Next handoff' : info ? 'Next clarification' : fixed ? 'Next fixed' : resume ? 'Next unfinished' : 'Next ticket';
    nextTicket.setAttribute('aria-label', handoff ? 'Next matching handoff plan' : info ? 'Next matching clarification plan' : fixed ? 'Next matching fixed ticket' : resume ? 'Next unfinished plan' : 'Next ticket that needs a plan');
    if (nextTicket.hidden && document.activeElement === nextTicket) $('planHeading').focus({preventScroll:true});
  }
  const list = $('tickets'), focusedId = document.activeElement?.dataset.ticketId, scrollTop = resetScroll ? 0 : list.scrollTop;
  let replacement;
  list.replaceChildren();
  for (const c of data) {
    const t = c.ticket;
    const button = el('button', 'ticket' + (active(c) ? ' selected' : ''));
    button.setAttribute('aria-pressed', String(active(c)));
    button.setAttribute('aria-keyshortcuts', 'ArrowDown ArrowUp Home End');
    button.dataset.ticketId = t.id;
    if (focusedId === t.id) replacement = button;
    // Approval is not a completed handoff; keep urgent handoffs visible.
    const dot = el('span', 'ticket-dot' + (isUrgent(c) && needsHandoff(c) ? ' urgent' : c.reviewed ? ' reviewed' : isUrgent(c) ? ' urgent' : ''));
    dot.setAttribute('aria-hidden', 'true');
    const copy = el('span', 'ticket-copy');
    const top = el('small');
    add(top, el('span', 'ticket-ref', t.id), el('span', '', ticketQueueStatus(c)));
    add(copy, top, el('strong', '', c.title.trim() || t.practiceLabel || 'Untitled ticket'), el('small', '', t.team + (queuePriority(c) ? ' · ' + queuePriority(c) : '')));
    add(button, dot, copy);
    button.addEventListener('click', () => openTicket(c));
    button.addEventListener('keydown', event => queueRowKey(event, button));
    list.append(button);
  }
  if (!data.length) list.append(el('span', 'placeholder', state.filter === 'pending' && !q.length ? 'No plans need review.' : state.filter === 'unplanned' && !q.length ? 'No tickets need a plan.' : state.filter === 'resume' && !q.length ? 'No started plans to resume.' : state.filter === 'handoff' && !q.length ? 'No plans to hand off.' : state.filter === 'info' && !q.length ? 'No tickets need more info.' : state.filter === 'fixed' && !q.length ? 'No tickets marked fixed.' : 'No tickets match this filter.'));
  list.scrollTop = scrollTop;
  if (focusedId) (replacement || $('search')).focus({preventScroll:true});
  // A running plan may change the filtered queue while the dialog is open.
  if ($('workspaceDialog').open) updateWorkspaceActions();
  updateLeaveGuard();
}

// Navigate only visible queue results, without selecting or planning by
// accident. Tab and ordinary button activation remain unchanged.
function queueRows() {
  return [...$('tickets').children].filter(row => row.dataset.ticketId);
}
function plainKey(event) {
  return !event.defaultPrevented && !event.isComposing && !event.altKey &&
    !event.ctrlKey && !event.metaKey && !event.shiftKey;
}
function focusQueueRow(row) {
  row.focus({preventScroll:true});
  row.scrollIntoView({block:'nearest'});
}
function queueSearchKey(event) {
  if (!plainKey(event) || !['Enter','ArrowDown','ArrowUp'].includes(event.key)) return;
  const rows = queueRows();
  if (!rows.length) return;
  event.preventDefault();
  if (event.key === 'Enter' && rows.length === 1 && !event.repeat) {
    const c = state.cases.get(rows[0].dataset.ticketId);
    if (!c) return;
    openTicket(c);
    if (!stackedLayout()) $(c.analysis || c.busy ? 'planHeading' : 'ticketHeading').focus({preventScroll:true});
  } else if (event.key !== 'Enter' || !event.repeat) {
    focusQueueRow(event.key === 'ArrowUp' ? rows.at(-1) : rows[0]);
  }
}
function queueRowKey(event, row) {
  if (!plainKey(event) || !['ArrowDown','ArrowUp','Home','End'].includes(event.key)) return;
  const rows = queueRows();
  const index = rows.indexOf(row);
  if (index < 0) return;
  event.preventDefault();
  if (event.key === 'ArrowUp' && index === 0) {
    focusQueueRow($('search'));
    return;
  }
  const next = event.key === 'Home' ? 0 : event.key === 'End' ? rows.length - 1 :
    Math.min(rows.length - 1, index + (event.key === 'ArrowDown' ? 1 : -1));
  focusQueueRow(rows[next]);
}

function queueExpanded(expanded) {
  $('queueBody').dataset.collapsed = String(!expanded);
  $('queueToggle').setAttribute('aria-expanded', String(expanded));
  $('queueToggle').textContent = expanded ? 'Hide tickets' : 'Browse tickets';
}
function compactLayout() { return typeof window.matchMedia === 'function' && window.matchMedia('(max-width: 760px)').matches; }
function stackedLayout() { return typeof window.matchMedia === 'function' && window.matchMedia('(max-width: 1200px)').matches; }
function updateCount() { $('charCount').textContent = $('description').value.length + ' / 4000'; }
function changeFilter(filter) {
  state.filter = filter;
  for (const p of $('filters').querySelectorAll('button')) {
    if (!p.dataset.filter) continue;
    const selected = p.dataset.filter === filter;
    p.classList.toggle('active', selected);
    p.setAttribute('aria-pressed', String(selected));
  }
  queue(true);
}
function clearResult(c) {
  $('analysisStatus').textContent = 'READY';
  const box = el('div', 'empty ready-empty');
  add(box, el('span', 'empty-logo'), el('h3', '', 'Ready when you are'), el('p', '', c.pendingReply ? 'Get a new plan to review your kept draft.' : 'Press Get a plan and the steps will show up here.'));
  const notes = notesPanel(c);
  notes.open = c.readyNotesOpen;
  $('result').replaceChildren(box, notes);
}
function showError(text) { $('error').textContent = text; $('error').hidden = !text; }
function updateEngine(c) {
  const local = c.mode === 'ollama';
  $('mode').value = c.mode;
  $('modelConfig').hidden = !local;
  $('metricEngine').textContent = local ? 'Local AI' : 'Built-in guides';
  $('modeHelp').textContent = local
    ? 'The AI reads the ticket and picks a guide from Relay\'s list. It needs Ollama running on this computer. If it isn\'t, Relay uses the built-in matching.'
    : 'Built-in matching works without AI, an account or the internet.';
  const select = $('localModel');
  select.replaceChildren();
  // Default is the server's current recommendation, not the first item.
  const defaultOption = el('option', '', state.modelDefault ? 'Default (' + state.modelDefault + ')' : 'Default (configured)');
  defaultOption.value = '';
  select.append(defaultOption);
  for (const name of state.models) { const option = el('option', '', name); option.value = name; select.append(option); }
  // An unavailable model must not silently become a different selection.
  // The server will safely fall back if this explicit model cannot run.
  if (c.model && !state.models.includes(c.model)) {
    const option = el('option', '', c.model + ' (not listed)'); option.value = c.model;
    select.append(option);
  }
  select.value = c.model;
  $('modelStatus').textContent = state.modelStatus;
}
function renderPlan(c) {
  $('result').setAttribute('aria-busy',String(c.busy));
  $('analyze').disabled = c.busy;
  $('cancelAnalysis').hidden = !c.busy;
  $('jumpToReply').hidden = c.busy || !c.analysis;
  $('returnToPlan').hidden = c.busy || !c.analysis;
  $('analyze').textContent = c.busy ? 'Working on it…' : c.analysis ? 'Get a new plan' : 'Get a plan';
  showError(c.error);
  if (c.busy) {
    $('analysisStatus').textContent = 'ANALYZING';
    const notes = notesPanel(c);
    notes.open = c.readyNotesOpen;
    $('result').replaceChildren(el('div', 'loading', c.mode === 'ollama' && !c.guide ? 'The AI is reading the ticket. The first one can take a little longer…' : 'Finding the right guide…'), notes);
  } else if (c.analysis) {
    showResult(c);
  } else {
    clearResult(c);
  }
}
// Snapshot disclosures synchronously before replacing the DOM. Plan panels
// belong to the exact plan; notes entered while ready can follow the first plan.
const planPanels = new WeakMap();
function rememberPlanPanels(c) {
  const notes = $('analystNotes')?.parentNode, handoff = $('handoff');
  if (c?.analysis && notes && handoff) {
    const steps = new Set(c.analysis.steps.filter((step, i) =>
      c.checkedSteps.has(step.id) && $('step-instructions-' + (i + 1))?.hidden === false
    ).map(step => step.id));
    const sources = new Set(c.analysis.sources.filter(source =>
      $('source-' + source.id)?.open
    ).map(source => source.id));
    const picker = $('guidePicker');
    planPanels.set(c.analysis, {notes: notes.open, handoff: handoff.open,
      explanation: $('planExplanation')?.open, steps, sources,
      // An unsubmitted choice is UI state of this exact plan, not a guide
      // override for a different ticket or a new plan.
      picker: picker ? {open: picker.open, choice: $('guideChoice').value} : null});
  } else if (c && notes) {
    c.readyNotesOpen = notes.open;
  }
}
function choose(c) {
  if (!c) return;
  rememberPlanPanels(current());
  state.selected = c.ticket.id;
  const t = c.ticket;
  $('ticketId').textContent = t.id;
  $('title').value = c.title;
  $('description').value = c.description;
  $('urgency').value = c.urgency;
  const meta = $('ticketMeta');
  meta.replaceChildren();
  add(meta, el('span', 'initials', c.custom ? '+' : t.requester.split(' ').map(w => w[0]).join('')),
    el('strong', '', t.requester), el('span', 'quiet', c.custom ? 'Your own ticket' : t.team + ' · ' + t.age + ' ago'));
  updateCount();
  updateEngine(c);
  renderPlan(c);
  queue();
  if (compactLayout()) queueExpanded(false);
}
// Go right to the selected work on narrow screens, without altering the plan.
function focusPanel(id) {
  const heading = $(id);
  heading.focus({preventScroll:true});
  heading.scrollIntoView({block:'start'});
}
// Return to the same filtered queue, without changing the current plan.
function returnToQueue() {
  queueExpanded(true);
  const selected = [...$('tickets').children].find(row => row.dataset.ticketId === state.selected);
  const target = selected || $('queueHeading');
  target.focus({preventScroll:true});
  target.scrollIntoView({block:'center'});
}
function openTicket(c) {
  choose(c);
  if (stackedLayout()) focusPanel(c.analysis || c.busy ? 'planHeading' : 'ticketHeading');
}
function addCustomTicket(details = {}) {
  const id = 'HD-C' + String(state.nextCustom++).padStart(2, '0');
  const t = { id, title: '', text: '', requester: 'My ticket', team: 'Mine', age: 'Now', severity: 'normal', custom: true, ...details };
  const c = makeCase(t);
  state.cases.set(id, c);
  $('search').value = '';
  changeFilter('all');
  choose(c);
}
function newTicket() {
  if(state.cases.size>=200){showError('That\'s the limit of 200 tickets. Save your work and start fresh.');return;}
  addCustomTicket();
  $('title').focus();
}
let removalTarget = null;
function askRemoveTicket() {
  const c = current();
  if (!canDiscard(c)) return;
  removalTarget = c;
  $('removeHeading').textContent = (c.custom ? 'Remove ' : 'Reset ') + c.ticket.id + '?';
  $('removeWarning').textContent = c.custom
    ? 'This removes the ticket, its plan, notes and reply from this session. Saved files are unchanged.'
    : 'Restore the original details and clear its plan, notes, reply and approval. Other tickets and saved files stay unchanged.';
  $('confirmRemove').textContent = c.custom ? 'Remove ticket' : 'Reset sample';
  $('removeDialog').showModal();
  $('cancelRemove').focus();
}
function removeTicket() {
  const c = removalTarget;
  if (!$('removeDialog').open || !canDiscard(c) || !active(c)) return;
  $('removeDialog').close();
  removalTarget = null;
  // Capture the visible queue before retiring the case. Keep a neighboring
  // match when removing a ticket from a search or filtered work queue.
  const words = searchWords($('search').value);
  const visible = c.custom && (state.filter !== 'all' || words.length) ? matchingQueueCases(words) : [];
  const position = visible.indexOf(c);
  const neighbor = position < 0 ? null : visible[position + 1] || visible[position - 1];
  // Retire the revision before aborting: even a late non-abortable response
  // cannot render or reinsert this case.
  c.revision++; c.controller?.abort(); c.controller = null; c.busy = false;
  if (!c.custom) {
    // A new case object prevents old asynchronous work from applying to the
    // reset sample, even though its public ticket ID stays the same.
    const fresh = makeCase(c.ticket);
    state.cases.set(c.ticket.id, fresh);
    state.selected = null;
    choose(fresh);
    focusPanel('ticketHeading');
    return;
  }
  state.cases.delete(c.ticket.id);
  if (neighbor) {
    choose(neighbor);
    focusPanel(neighbor.analysis || neighbor.busy ? 'planHeading' : 'ticketHeading');
    return;
  }
  const remaining = [...state.cases.values()];
  const next = remaining.filter(ticket => ticket.custom).at(-1) || remaining[0];
  $('search').value = '';
  changeFilter('all');
  choose(next);
  focusPanel('ticketHeading');
}
function invalidate(c) {
  if (active(c)) rememberPlanPanels(c);
  if (c.analysis) c.readyNotesOpen = planPanels.get(c.analysis)?.notes || false;
  c.controller?.abort();c.controller=null;c.revision++;
  c.analysis = null; c.previousPlan = null;
  // Keep intentionally edited text as an unapproved draft, never the old
  // analysis or review. Further edits leave an already pending draft intact.
  if (c.editedReply && c.reply.trim()) c.pendingReply = c.reply;
  c.reply = ''; c.restoredDraft=false; c.editedReply=false;
  c.reviewed = false;
  c.reviewedAt = null;
  c.checkedSteps = new Set(); c.solvedBy = ''; c.guide = '';
  c.busy = false;
  c.error = '';
  if (active(c)) renderPlan(c);
  queue();
}
function inputChanged(field, value) {
  const c = current();
  if (!c || c[field] === value) return;
  c[field] = value;
  invalidate(c);
}

function guideStep(doc, step) {
  const g = doc.guide?.steps[step[0]];
  return g ? add(el('li'), el('strong', '', g.title), el('div', '', g.how), el('div', 'means', g.means)) : el('li', '', step[1]);
}
// Keep the exact same safety context in both handoff notes and reviewed reports.
const planWarnings = a => [...a.flags, ...(a.warning ? [a.warning] : [])];
// Identify only the actual plan engine and guide selection, even after a
// model is skipped or falls back. Share the wording between both exports.
function planProvenance(a) {
  const pickedBy = new Map([['words','Built-in matching'],['safety','Safety rule'],['you','Analyst'],['ai','Local AI']]).get(a.picked_by);
  const engine = new Map([['offline','Offline'],['ollama','Local AI-assisted']]).get(a.mode);
  return pickedBy && engine ? 'Guide selected by: '+pickedBy+' | Plan engine: '+engine : '';
}
// A curated question carries only a citation that actually belongs to this
// plan. Share the text with handoffs and reviewed reports.
function planQuestion(a) {
  if (!a.question?.text) return null;
  const source = a.sources.find(s => s.id === a.question.source);
  return { text: a.question.text + (source ? ' (' + source.id + ')' : ''), source: source?.id };
}
/* A note the next person can use without asking the same questions again. */
function handoffNote(c) {
  const a = c.analysis, tried = a.steps.filter(s => c.checkedSteps.has(s.id)), left = a.steps.filter(s => !c.checkedSteps.has(s.id));
  const lines = ['Ticket ' + c.ticket.id + ' (' + a.priority + ')', 'For: ' + a.route, '', "What's wrong:", a.ticket_text, ''];
  const warnings = planWarnings(a);
  if (warnings.length) lines.push('Watch out:', ...warnings.map(text => '- ' + text), '');
  const citedStep = s => '- ' + s.title + ' (' + s.source + ')';
  lines.push("What I've done:", ...(tried.length ? tried.map(s => citedStep(s) + (c.solvedBy === s.id ? ' (this fixed it)' : '')) : ['- Nothing yet']));
  if (left.length && !c.solvedBy) lines.push('', 'Not done yet:', ...left.map(citedStep));
  if (c.notes.trim()) lines.push('', 'What I found:', c.notes.trim());
  // A question is a suggestion, not a claim that it was already asked.
  // After a recorded fix it need not be repeated in a handoff.
  const question = c.solvedBy ? null : planQuestion(a);
  if (question) lines.push('', 'Question (if still unanswered):', question.text);
  lines.push('', 'When to pass this on: ' + a.escalation);
  const provenance = planProvenance(a);
  if (provenance) lines.push('', provenance);
  // List only guides cited by steps or the question present in the note,
  // not related matches or unfinished steps omitted after a recorded fix.
  const cited = new Set([...tried, ...(c.solvedBy ? [] : left)].map(s => s.source));
  if (question?.source) cited.add(question.source);
  const guides = a.sources.filter(s => cited.has(s.id));
  if (guides.length) lines.push('Guides: ' + guides.map(s => s.id + ': ' + s.title).join('; '));
  return lines.join('\n');
}
const stuck = c => !c.solvedBy && c.analysis.steps.every(s => c.checkedSteps.has(s.id));
function closingReply(c) {
  const step = c.analysis.steps.find(s => s.id === c.solvedBy);
  return "I'm glad it's working again. What fixed it was " + step.fixed + '. If it happens again, reply to this ticket and I\'ll take another look.';
}
const HANDOFF_REPLY = "Thanks for your patience. I've tried what I can from here. The next step is to pass this to someone who can take a closer look. I'll share what we've tried so far.";
function outcomeReply(c) {
  // An immediate escalation already has a specific reply. A generic
  // late handoff must not replace its safety directions.
  return c.solvedBy ? closingReply(c) : stuck(c) && c.analysis.decision !== 'escalate' ? HANDOFF_REPLY : '';
}
// If a generated outcome no longer matches the checklist, remove its stale claim.
// Leave even an appended question or a restored/edited draft to the analyst.
function reconcileOutcomeReply(c, previous) {
  if (!previous || previous === outcomeReply(c)) return '';
  if (c.reply === c.analysis.reply) return '';
  if (c.editedReply || c.restoredDraft || c.reply !== previous) return 'Outcome changed. Check your reply.';
  c.reply = c.analysis.reply;
  $('draft').value = c.reply;
  updateWorkspaceFieldNotice($('draftWorkspaceLimit'), c.reply);
  updateQuestionAction(c);
  return 'Outcome changed. Plan reply restored.';
}
// Changing an outcome should not silently replace a reply someone edited.
let replyReplacement = null;
function questionActionLabel(c) {
  return c.analysis?.question && c.reply.includes(c.analysis.question.text) ? 'View reply' : 'Add to reply';
}
function updateQuestionAction(c) {
  const button = $('addQuestion');
  if (button) button.textContent = questionActionLabel(c);
}
function applyOutcomeReply(c, text) {
  const draft = $('draft');
  if (c.reply !== text) {
    c.reply = text; c.restoredDraft = false; c.editedReply = false;
    if (draft) draft.value = text;
    updateWorkspaceFieldNotice($('draftWorkspaceLimit'), c.reply);
    invalidateReview(c);
    updateQuestionAction(c);
  }
  draft?.scrollIntoView({block:'center'});
  draft?.focus();
}
function requestOutcomeReply(c, text, focus) {
  if (!active(c) || !c.analysis || $('replaceReplyDialog').open) return;
  if (c.reply !== text && (c.reviewed || (c.reply.trim() && c.reply !== c.analysis.reply))) {
    replyReplacement = {c, analysis:c.analysis, before:c.reply, text, focus};
    $('replaceReplyDialog').showModal();
    $('keepReply').focus();
    return;
  }
  applyOutcomeReply(c, text);
}
function keepReply() {
  const pending = replyReplacement;
  replyReplacement = null;
  $('replaceReplyDialog').close();
  if (pending?.focus && $('result').contains(pending.focus)) pending.focus.focus({preventScroll:true});
}
function replaceReply() {
  const pending = replyReplacement;
  if (!$('replaceReplyDialog').open || !pending) return;
  replyReplacement = null;
  $('replaceReplyDialog').close();
  const {c, analysis, before, text, focus} = pending;
  if (!active(c) || c.analysis !== analysis || c.reply !== before || !$('result').contains(focus)) return;
  applyOutcomeReply(c, text);
}
/* Keeps the banner and the handoff note in step with what has been tried. */
function renderProgress(c) {
  const box = $('outcome'), note = $('handoffText'), panel = $('handoff');
  if (note) note.value = handoffNote(c);
  if (!box) return;
  box.replaceChildren(); box.className = 'outcome';
  const useReply = (label, text) => {
    const b = el('button', 'btn', label);
    b.type = 'button';
    b.addEventListener('click', () => requestOutcomeReply(c, text, b));
    return b;
  };
  if (c.solvedBy) {
    box.className = 'outcome solved';
    const stepNumber = c.analysis.steps.findIndex(s => s.id === c.solvedBy) + 1;
    add(box, el('strong', '', 'Fixed in step ' + stepNumber), el('p', '', 'Review the reply before closing.'), useReply('Write the closing reply', closingReply(c)));
  } else if (stuck(c)) {
    box.className = 'outcome stuck';
    if (c.analysis.decision === 'escalate') {
      // These are checks to do while handing off, not before. Keep the
      // plan's specific reply (or the analyst's edits) and review gate.
      add(box, el('strong', '', 'Steps recorded.'), el('p', '', "Hand off right away if you haven't already."));
    } else {
      add(box, el('strong', '', 'All steps tried'), el('p', '', 'Use the note below to hand off.'), useReply('Write handoff reply', HANDOFF_REPLY));
    }
    if (panel) panel.open = true;
  }
}
function handoffPanel(c) {
  const panel = el('details', 'handoff'); panel.id = 'handoff'; panel.open = c.analysis.decision === 'escalate' || stuck(c);
  const text = el('textarea'); text.id = 'handoffText'; text.readOnly = true; text.setAttribute('aria-label', 'Handoff note'); text.value = handoffNote(c);
  const info = el('span', 'quiet'); info.setAttribute('role', 'status');
  const copy = el('button', 'btn', 'Copy handoff note'); copy.id = 'copyHandoff';
  copy.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(text.value); info.textContent = 'Copied. Read it over before you send it.'; }
    catch { text.focus(); text.select(); info.textContent = 'Select the note and copy it.'; }
  });
  return add(panel, el('summary', '', 'Hand it off to someone else'), el('p', 'quiet', c.analysis.escalation), text, add(el('div', 'review-actions'), copy, info));
}

function evidence(source, runbook, pickedBy) {
  const details = el('details', 'source');
  details.id = 'source-' + source.id;
  const summary = el('summary');
  add(summary, el('span', 'source-id', source.id), el('strong', '', source.title));
  const info = el('div', 'info');
  // Only reveal a return link when the guide was opened by a citation.
  const back = el('button', 'btn subtle citation-return');
  back.id = 'return-' + source.id;
  back.type = 'button';
  back.hidden = true;
  add(info, back, el('div', '', source.summary), el('div', 'matches', source.score === null
    ? ({ you: 'You picked this one', ai: 'The local AI picked this one' })[pickedBy] || 'Picked for safety, not by matching words'
    : source.matches.length ? 'Matched these words: ' + source.matches.join(', ') : 'Used when nothing else fits'));
  if (runbook) {
    const list = el('ol', 'evidence-list');
    for (const step of runbook.steps) list.append(guideStep(runbook, step));
    info.append(list);
  }
  return add(details, summary, info);
}

function invalidateReview(c, notice = '') {
  c.reviewed = false; c.reviewedAt = null;
  const check=$('reviewCheck'),mark=$('markReview'),copy=$('copyReply'),json=$('exportJson'),md=$('exportMd'),info=$('reviewStatus');
  // Hide unavailable actions without loosening the approval gate. If
  // focus was on an action that disappears, return it to review.
  const lostFocus = [mark,copy,json,md,$('nextReview')].filter(Boolean).includes(document.activeElement);
  if (check) check.checked=false;
  if (mark) { mark.hidden=false; mark.disabled=true; }
  for(const button of [copy,json,md]) if(button) { button.hidden=true; button.disabled=true; }
  if (lostFocus) check?.focus({preventScroll:true});
  if (info) info.textContent=notice || (c.restoredDraft ? 'Your saved reply is back. Check that it still fits the new plan.' : '');
  $('analysisStatus').textContent='REVIEW NEEDED';
  queue();
}

function reportFor(c) {
  return { ticket_id: c.ticket.id, reviewed_at: c.reviewedAt, analysis: c.analysis,
    checked_step_ids: [...c.checkedSteps], solved_by_step_id: c.solvedBy || null, handoff_note: handoffNote(c), analyst_notes: c.notes, reviewed_reply: c.reply,
    review_status: 'human-reviewed', external_action_taken: false };
}

function reportMarkdown(report) {
  const {analysis:a}=report;
  const done = a.steps.filter(step => report.checked_step_ids.includes(step.id));
  const fix = done.find(step => step.id === report.solved_by_step_id);
  const outcome = done.length+' of '+a.steps.length+' steps marked done. '+
    (fix ? 'Marked fixed: '+fix.title+'.' : 'No fix recorded.');
  // Reviewing a reply is not the same as carrying out its next action.
  // Safety handoffs take precedence over progress or reply approval.
  const remaining = a.steps.find(step => !report.checked_step_ids.includes(step.id));
  const next = a.decision === 'escalate' ? 'Hand off now.' :
    fix ? '' : !remaining && a.steps.length ? 'All steps tried; hand off.' :
    a.decision === 'clarify' ? 'Ask for more information.' :
    remaining ? 'Next unchecked step: '+remaining.title+'.' : '';
  const lines=['# Ticket '+report.ticket_id,'','Reviewed: '+report.reviewed_at,'',
    'Team: '+a.route+' | Priority: '+a.priority];
  const provenance = planProvenance(a);
  if (provenance) lines.push(provenance);
  lines.push('Recorded outcome: '+outcome+(next ? ' '+next : ''),'','## What happened',a.ticket_text,'');
  // Keep the same safety context as the reviewed plan, without claiming
  // that Relay verified the fix or carried out a handoff.
  const warnings = planWarnings(a);
  if (warnings.length) lines.push('## Watch out', ...warnings.map(text => '- '+text), '');
  lines.push('## Plan',a.headline,'',a.reason||'','');
  for (const step of a.steps) lines.push('- ['+(report.checked_step_ids.includes(step.id)?'x':' ')+'] '+step.title+' ('+step.source+')'+(fix?.id===step.id?' **This fixed it.**':''));
  // A recorded fix doesn't make the original plan question the next action.
  // Keep it as context in the reviewed report; immediate safety handoffs
  // still take precedence over a marked fix.
  const question = planQuestion(a);
  if (question) lines.push('', fix && a.decision !== 'escalate' ? '## Plan question' : '## Question to ask', question.text);
  lines.push('', '## When to hand it off', a.escalation);
  // The full Markdown checklist includes all planned steps, even untried ones.
  // Only cite guides supporting those steps or the shown question, not
  // alternative retrieved matches. The JSON report keeps complete retrieval.
  const cited = new Set(a.steps.map(step => step.source));
  if (question?.source) cited.add(question.source);
  const guides = a.sources.filter(source => cited.has(source.id));
  if (guides.length) lines.push('', '## Guides cited', ...guides.map(s => '- '+s.id+': '+s.title));
  lines.push('','## Notes',report.analyst_notes||'None.','','## Reply',report.reviewed_reply,'','Relay did not send or change anything.');
  return lines.join('\n');
}

// Keep long text intact; only portable workspace files have this field limit.
function updateWorkspaceFieldNotice(notice, value) {
  if (!notice) return;
  const text = value.length > WorkspaceCodec.MAX_NOTE_DRAFT_CHARS
    ? 'Shorten to ' + WorkspaceCodec.MAX_NOTE_DRAFT_CHARS.toLocaleString('en-US') + ' characters for a workspace file.' : '';
  notice.hidden = !text;
  if (notice.textContent !== text) notice.textContent = text;
}
function workspaceFieldNotice(id, value) {
  const notice = el('p', 'tiny'); notice.id = id; notice.setAttribute('role', 'status');
  updateWorkspaceFieldNotice(notice, value);
  return notice;
}
function makeReview(c) {
  const data = c.analysis;
  const review = el('div', 'review');
  const draft = el('textarea'); draft.id = 'draft'; draft.value = c.reply; draft.setAttribute('aria-label', 'Editable reply draft');
  const draftLimit = workspaceFieldNotice('draftWorkspaceLimit', c.reply); draft.setAttribute('aria-describedby', draftLimit.id);
  const label = el('label', 'review-label');
  const check = el('input'); check.type = 'checkbox'; check.id = 'reviewCheck'; check.checked = c.reviewed;
  add(label, check, el('span', '', 'I read this reply and it\'s right.'));
  const mark = el('button', 'btn primary', 'Approve it'); mark.id='markReview'; mark.disabled = true; mark.hidden = c.reviewed;
  const copy = el('button', 'btn primary', 'Copy reply'); copy.id='copyReply'; copy.disabled = copy.hidden = !c.reviewed;
  const exportBtn = el('button', 'btn', 'Save as JSON'); exportBtn.id='exportJson'; exportBtn.disabled = exportBtn.hidden = !c.reviewed;
  const markdown = el('button','btn','Save report'); markdown.id='exportMd'; markdown.disabled = markdown.hidden = !c.reviewed;
  const next = el('button', 'btn subtle', 'Next review'); next.id='nextReview'; next.type='button';
  next.hidden = !c.reviewed || !nextPendingReview();
  next.addEventListener('click', () => {
    if (!active(c) || c.analysis !== data || !c.reviewed) return;
    const pending = nextPendingReview();
    if (!pending) return;
    if (state.filter !== 'pending') { $('search').value = ''; changeFilter('pending'); }
    choose(pending); focusPanel('planHeading');
  });
  const info = el('div', 'review-status'); info.id='reviewStatus'; info.setAttribute('role', 'status');
  if (c.reviewed) info.textContent = 'Approved. You can copy it now.';
  else if(c.restoredDraft) info.textContent='Your saved reply is back. Check that it still fits the new plan.';
  function resetApproval() { invalidateReview(c); }
  check.addEventListener('change', () => { if (!check.checked) resetApproval(); else { mark.disabled = !c.reply.trim(); if(!c.reply.trim()) info.textContent='Add a reply before reviewing.'; } });
  draft.addEventListener('input', () => { c.reply = draft.value; c.editedReply = Boolean(c.reply.trim()) && c.reply !== data.reply; updateWorkspaceFieldNotice(draftLimit, c.reply); resetApproval(); updateQuestionAction(c); });
  mark.addEventListener('click', () => {
    if (c.reviewed || mark.disabled || !check.checked || !c.reply.trim() || !active(c) || c.analysis !== data) return;
    const wasFocused = document.activeElement === mark;
    c.reviewed = true; c.reviewedAt = new Date().toISOString();
    mark.disabled = mark.hidden = true;
    for (const button of [copy, exportBtn, markdown]) button.disabled = button.hidden = false;
    $('analysisStatus').textContent = 'REVIEWED'; info.textContent = 'Approved. You can copy it now.'; queue();
    if (wasFocused) copy.focus({preventScroll:true});
  });
  copy.addEventListener('click', async () => {
    if (!c.reviewed || !active(c) || c.analysis !== data) return;
    try { await navigator.clipboard.writeText(c.reply); info.textContent = 'Reply copied. Paste it where you answer tickets.'; }
    catch { draft.focus(); draft.select(); info.textContent = 'Select the reply and copy it.'; }
  });
  exportBtn.addEventListener('click', () => {
    if (!c.reviewed || !active(c) || c.analysis !== data) return;
    const report = reportFor(c);
    download(JSON.stringify(report, null, 2), 'application/json', c.ticket.id + '-relay-review.json');
    info.textContent = 'Saved to your downloads.';
  });
  markdown.addEventListener('click',()=>{
    if (!c.reviewed || !active(c) || c.analysis!==data) return;
    download(reportMarkdown(reportFor(c)), 'text/markdown', c.ticket.id+'-relay-review.md');
    info.textContent='Report saved to your downloads.';
  });
  const actions = add(el('div', 'review-actions'), mark, copy, exportBtn, markdown, next);
  const heading = el('h3', '', 'Reply to the person');
  heading.id = 'replyHeading'; heading.setAttribute('tabindex', '-1');
  return add(review, heading, el('p', '', 'Approve your reply to copy or save it. Relay never sends it.'), draft, draftLimit, label, actions, info);
}
function notesPanel(c) {
  const notes = el('textarea', 'notes'); notes.id = 'analystNotes'; notes.value = c.notes;
  notes.placeholder = 'What did you find?'; notes.setAttribute('aria-label', 'Your notes');
  const notesLimit = workspaceFieldNotice('notesWorkspaceLimit', c.notes); notes.setAttribute('aria-describedby', notesLimit.id);
  notes.addEventListener('input', () => {
    if (!active(c) || $('analystNotes') !== notes) return;
    c.notes = notes.value;
    updateWorkspaceFieldNotice(notesLimit, c.notes);
    if (c.analysis) { invalidateReview(c); renderProgress(c); }
    else {
      // A canceled or failed replacement may restore its old plan, but
      // a note edit during the wait must not restore its stale approval.
      if (c.previousPlan) { c.previousPlan.reviewed = false; c.previousPlan.reviewedAt = null; }
      queue(); // Notes alone do not start a plan or permit review.
    }
  });
  return add(el('details', 'notes-details'), el('summary', '', 'Your notes'), notes, notesLimit);
}
function download(content, type, name) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const a = el('a'); a.href = url; a.download = name; document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
/* Matching words can get it wrong, so the person can always choose another guide. */
function guidePicker(c, saved) {
  const data = c.analysis, unsure = data.decision === 'clarify', used = data.sources[0].id;
  const box = el('details', 'explanation guide-picker'); box.id = 'guidePicker'; box.open = saved?.open ?? unsure;
  const select = el('select'); select.id = 'guideChoice'; select.setAttribute('aria-label', 'Choose a guide');
  const first = el('option', '', 'Choose a guide…'); first.value = ''; select.append(first);
  const guides = state.kb.filter(d => d.id !== 'KB-112' && d.id !== used).sort((a, b) => a.title.localeCompare(b.title));
  for (const d of guides) { const o = el('option', '', d.title); o.value = d.id; select.append(o); }
  select.value = guides.some(d => d.id === saved?.choice) ? saved.choice : '';
  const go = el('button', 'btn subtle', 'Use this guide'); go.id = 'useGuide'; go.disabled = !select.value;
  select.addEventListener('change', () => { go.disabled = !select.value; });
  go.addEventListener('click', () => { if (select.value && active(c) && c.analysis === data) return requestPlan(select.value); });
  return add(box, el('summary', '', unsure ? 'Know what it is? Pick a guide' : 'Not the right guide? Pick another'),
    el('p', 'quiet', unsure ? "If you already know what's wrong, you can go straight to the steps." : 'Relay can get this wrong. Picking another guide starts the steps over.'), add(el('div', 'picker-row'), select, go));
}
function showResult(c) {
  const data = c.analysis, panels = planPanels.get(data);
  $('analysisStatus').textContent = c.reviewed ? 'REVIEWED' : 'REVIEW NEEDED';
  const root = $('result'); root.replaceChildren();
  let previousReturn;
  function followCitation(source, cite, label) {
    const node = $('source-' + source), back = $('return-' + source);
    if (!node || !back) return;
    if (previousReturn) previousReturn.hidden = true;
    previousReturn = back;
    back.textContent = label;
    back.hidden = false;
    back.onclick = () => {
      if (!active(c) || c.analysis !== data || !root.contains(cite)) return;
      back.hidden = true;
      previousReturn = null;
      cite.focus({preventScroll:true});
      cite.scrollIntoView({block:'center'});
    };
    node.open = true;
    const summary = node.querySelector('summary');
    summary.focus({preventScroll:true});
    summary.scrollIntoView({block:'center'});
  }
  const top = add(el('div', 'result-top'), tag({ triage: 'Try these steps', escalate: 'Hand this off', clarify: 'Need more info' }[data.decision], data.decision === 'escalate' ? 'danger' : data.decision === 'clarify' ? 'warn' : ''),
    tag(data.priority, data.priority === 'urgent' ? 'danger' : 'neutral'));
  if (data.mode === 'ollama') top.append(tag('Local AI', 'neutral'));
  const nextTicket = el('button', 'btn subtle', 'Next ticket');
  nextTicket.id = 'nextPlanTicket'; nextTicket.type = 'button'; nextTicket.hidden = true;
  nextTicket.setAttribute('aria-label', 'Next ticket that needs a plan');
  nextTicket.addEventListener('click', () => {
    if (!active(c) || c.analysis !== data) return;
    const next = nextWorkTicket(c, matchingQueueCases(searchWords($('search').value)));
    if (!next) return;
    const heading = ['resume', 'handoff', 'info', 'fixed'].includes(state.filter) ? 'planHeading' : 'ticketHeading';
    choose(next); focusPanel(heading);
  });
  top.append(nextTicket);
  // A safety escalation can be handed off before any checks are recorded.
  // This shortcut only opens the existing note; it never sends or approves it.
  const jumpHandoff = el('button', 'btn subtle', 'Handoff note');
  jumpHandoff.id = 'jumpHandoff'; jumpHandoff.type = 'button'; jumpHandoff.hidden = true;
  jumpHandoff.setAttribute('aria-controls', 'handoff');
  jumpHandoff.addEventListener('click', () => {
    if (!active(c) || c.analysis !== data || !needsHandoff(c)) return;
    const handoff = $('handoff');
    handoff.open = true;
    const heading = handoff.querySelector('summary');
    heading.focus({preventScroll:true});
    heading.scrollIntoView({block:'start'});
  });
  top.append(jumpHandoff);
  add(root, top, el('h3', 'plan-title', data.sources[0].title), el('p', 'summary', data.headline), el('p', 'tiny', 'Team: ' + data.route));
  for (const flag of data.flags) root.append(el('div', 'warning', flag));
  if (data.warning) root.append(el('div', 'warning', data.warning));
  if (data.redactions) root.append(el('p', 'tiny', 'Relay hid ' + data.redactions + ' private detail' + (data.redactions === 1 ? '' : 's') + ', like an email address or password.'));
  const comparison = practiceComparison(c);
  if (comparison) {
    const check = el('p', 'tiny', comparison); check.id = 'practiceComparison';
    root.append(check);
  }
  const explanation=add(el('details','explanation'),el('summary','','Why did it pick this?'),el('p','quiet',data.reason||data.summary));if(data.related_note)explanation.append(el('p','quiet',data.related_note));explanation.id='planExplanation';explanation.open=panels?.explanation ?? (data.picked_by==='safety' && !data.flags.length);root.append(explanation);
  if(data.picked_by!=='safety')root.append(guidePicker(c, panels?.picker));
  if(data.question){
    const block=el('section','question-block');const title=el('div','question-top');
    add(title,el('strong','','Good question to ask'));
    const question=el('p','',data.question.text);
    const cite=el('button','citation',data.question.source);cite.setAttribute('aria-label','Guide for this question '+data.question.source);
    cite.type = 'button';
    cite.addEventListener('click', () => followCitation(data.question.source, cite, 'Back to question'));
    question.append(cite);
    const button=el('button','btn subtle',questionActionLabel(c));button.id='addQuestion';button.type='button';
    button.addEventListener('click',()=>{
      if(!active(c)||c.analysis!==data)return;
      if(c.reply.includes(data.question.text)) {
        focusPanel('replyHeading');
        return;
      }
      c.reply=(c.reply.trim()?c.reply.trim()+'\n\n':'')+data.question.text;
      c.editedReply = Boolean(c.reply.trim()) && c.reply !== data.reply;
      const draft=$('draft');if(draft)draft.value=c.reply;
      updateWorkspaceFieldNotice($('draftWorkspaceLimit'), c.reply);
      updateQuestionAction(c);invalidateReview(c);
    });
    add(block,title,question,button);root.append(block);
  }
  const progress=el('span','check-progress',c.checkedSteps.size+' of '+data.steps.length+' done');progress.id='stepProgress';
  const steps = el('ol', 'steps'), rows = [];
  const nextStep = el('button', 'btn subtle next-step', 'Next step');
  nextStep.id = 'nextStep'; nextStep.type = 'button'; nextStep.hidden = true;
  const unfinished = () => rows.find(r => !c.checkedSteps.has(r.step.id));
  nextStep.addEventListener('click', () => {
    if (!active(c) || c.analysis !== data || c.solvedBy) return;
    const next = unfinished();
    if (!next) return;
    next.checkbox.focus({preventScroll:true});
    next.li.scrollIntoView({block:'center'});
  });
  const stepActions = add(el('div','step-actions'), progress, nextStep);
  const stepsHeading = el('h3','',data.decision==='escalate'?'Do this while you hand it off':'Do these in order');
  const stepsHint = el('p','tiny',data.decision==='triage'?'Check off each step as you go. If one fixes it, say so and you can stop there.':'Check off each step as you go.');
  add(root,add(el('div','steps-head'),stepsHeading,stepActions),stepsHint);
  const syncDetails = r => {
    const done = c.checkedSteps.has(r.step.id), expanded = !done || r.expanded;
    r.instructions.hidden = !expanded;
    r.detailsToggle.hidden = !done;
    r.detailsToggle.textContent = expanded ? 'Hide details' : 'Show details';
    r.detailsToggle.setAttribute('aria-expanded', String(expanded));
    r.detailsToggle.setAttribute('aria-label', (expanded ? 'Hide' : 'Show') + ' step ' + (r.index + 1) + ' details');
  };
  const sync = () => {
    progress.textContent = c.checkedSteps.size + ' of ' + data.steps.length + ' done';
    const next = unfinished(), solved = Boolean(c.solvedBy);
    nextStep.hidden = !c.checkedSteps.size || solved || !next;
    if (next) nextStep.setAttribute('aria-label', 'Next step: step ' + (next.index + 1) + ', ' + next.step.title);
    stepsHeading.textContent = solved ? 'Steps tried' : data.decision==='escalate'?'Do this while you hand it off':'Do these in order';
    stepsHint.hidden = solved;
    let focusUndo = false;
    for (const r of rows) {
      const done = c.checkedSteps.has(r.step.id), fix = c.solvedBy === r.step.id;
      // A fix ends troubleshooting, not evidence: retain completed steps and
      // restore the original ordered checklist if the analyst undoes the fix.
      const hide = solved && !done;
      if (hide && r.li.contains(document.activeElement)) focusUndo = true;
      r.li.hidden = r.checkbox.disabled = hide;
      r.checkbox.checked = done; r.li.className = fix ? 'fix' : done ? 'done' : '';
      syncDetails(r);
      if (r.fixed) {
        r.fixed.textContent = fix ? '✓ This fixed it · Undo' : 'This fixed it';
        r.fixed.setAttribute('aria-label', 'Step ' + (r.index + 1) + ' fixed it' + (fix ? ' — undo' : ''));
        r.fixed.setAttribute('aria-pressed', String(fix)); r.fixed.hidden = solved && !fix;
      }
    }
    if (focusUndo) rows.find(r => r.step.id === c.solvedBy)?.fixed?.focus({preventScroll:true});
    jumpHandoff.hidden = !needsHandoff(c);
    if (jumpHandoff.hidden && document.activeElement === jumpHandoff) $('planHeading').focus({preventScroll:true});
    renderProgress(c);
  };
  data.steps.forEach((step, i) => {
    const desc = el('div', 'step-body'), title = el('strong', 'step-title', step.title + ' ');
    const cite = el('button', 'citation', step.source); cite.type = 'button'; cite.setAttribute('aria-label', 'Open guide ' + step.source);
    cite.addEventListener('click', () => followCitation(step.source, cite, 'Back to step ' + (i + 1)));
    title.append(cite);
    const instructions = add(el('div', 'step-instructions'), el('p', 'step-how', step.how), add(el('p', 'means'), el('b', '', 'What it tells you: '), el('span', '', step.means)));
    instructions.id = 'step-instructions-' + (i + 1);
    const detailsToggle = el('button','btn subtle step-details-toggle','Show details');
    detailsToggle.type = 'button'; detailsToggle.hidden = true;
    detailsToggle.setAttribute('aria-controls', instructions.id);
    title.append(detailsToggle); add(desc, title, instructions);
    if (data.focus_ids?.includes(step.id)) {
      const focus = el('span', 'focus-badge', 'AI focus'); focus.title = 'Selected by the local model; runbook order preserved'; title.append(focus);
    }
    const checkbox=el('input','step-check');checkbox.type='checkbox';checkbox.checked=c.checkedSteps.has(step.id);
    const row = {index: i, step, checkbox, instructions, detailsToggle, expanded: Boolean(panels?.steps?.has(step.id))};
    detailsToggle.addEventListener('click', () => { row.expanded = !row.expanded; syncDetails(row); });
    checkbox.setAttribute('aria-label','Step '+(i+1)+' done');
    checkbox.addEventListener('change',()=>{
      if (!active(c) || c.analysis !== data) return;
      if (c.solvedBy && !c.checkedSteps.has(step.id)) {
        checkbox.checked = false;
        return;
      }
      const previous = outcomeReply(c);
      if(checkbox.checked)c.checkedSteps.add(step.id);else c.checkedSteps.delete(step.id);
      row.expanded = false;
      if(!checkbox.checked&&c.solvedBy===step.id)c.solvedBy='';
      sync();invalidateReview(c, reconcileOutcomeReply(c, previous));
    });
    const li=add(el('li'),checkbox,desc); row.li = li;
    if(data.decision==='triage'&&step.fixed){
      const fixed=el('button','btn subtle fixed','This fixed it');fixed.setAttribute('aria-label','Step '+(i+1)+' fixed it');
      fixed.addEventListener('click',()=>{
        if (!active(c) || c.analysis !== data || (c.solvedBy && c.solvedBy !== step.id)) return;
        const previous = outcomeReply(c);
        c.solvedBy=c.solvedBy===step.id?'':step.id;
        if(c.solvedBy){c.checkedSteps.add(step.id);row.expanded=false;}
        sync();invalidateReview(c, reconcileOutcomeReply(c, previous));if(c.solvedBy)$('outcome')?.scrollIntoView({block:'nearest'});
      });
      desc.append(fixed);row.fixed=fixed;
    }
    rows.push(row);steps.append(li);
  });
  const outcome = el('div', 'outcome'); outcome.id = 'outcome'; outcome.setAttribute('role', 'status');
  add(root, steps, outcome, notesPanel(c), handoffPanel(c), makeReview(c), el('h3', '', data.sources.length > 1 ? 'Guides that matched' : 'The guide it used'));
  for (const source of data.sources) {
    const article = evidence(source, state.kb.find(d => d.id === source.id), data.picked_by);
    article.open = Boolean(panels?.sources?.has(source.id));
    root.append(article);
  }
  sync();
  if (panels) {
    $('analystNotes').parentNode.open = panels.notes;
    // Keep urgent handoffs and exhausted plans visible on return.
    if (typeof panels.handoff === 'boolean' && data.decision !== 'escalate' && !stuck(c)) $('handoff').open = panels.handoff;
  }
}

// A replacement is committed only once it succeeds. Never restore across an
// input change (invalidate clears this snapshot and advances the revision).
function restorePreviousPlan(c) {
  const previous = c.previousPlan;
  c.previousPlan = null;
  if (!previous) return false;
  Object.assign(c, previous);
  const panels = planPanels.get(c.analysis);
  planPanels.set(c.analysis, {...panels, notes: c.readyNotesOpen});
  return true;
}
function stopWaiting(){
  const c=current();if(!c?.busy)return;
  rememberPlanPanels(c);
  c.revision++;c.controller?.abort();c.controller=null;c.busy=false;
  c.error='Stopped waiting. ' + (restorePreviousPlan(c) ? 'Previous plan kept. ' : '') + 'A discarded local model request may still finish in the background.';
  renderPlan(c);queue(); focusPanel('error');
}

// Replacing an existing plan is intentional, never a surprise data loss.
let planReplacement = null;
async function runRequestedPlan(c, guide, fromLibrary, retainedDraft = '') {
  const revision = c.revision;
  await analyze(guide, retainedDraft);
  if (fromLibrary && active(c) && c.revision === revision + 1 && c.analysis && !c.error && !stackedLayout() && document.activeElement !== $('analystNotes')) focusPanel('planHeading');
}
function requestPlan(guide = '', fromLibrary = false) {
  const c = current();
  if (!c || c.busy || $('replacePlanDialog').open) return;
  if (c.analysis && (c.checkedSteps.size || c.reviewed || c.reply !== c.analysis.reply)) {
    planReplacement = { c, analysis: c.analysis, revision: c.revision, guide, fromLibrary,
      focus: fromLibrary ? $('analyze') : document.activeElement || $('analyze') };
    $('replacePlanHeading').textContent = guide ? 'Use a different guide?' : 'Get a new plan?';
    $('keepEditedPlanReplyRow').hidden = !c.editedReply || !c.reply.trim();
    $('keepEditedPlanReply').checked = false;
    $('replacePlanDialog').showModal();
    $('keepPlan').focus();
    return;
  }
  return runRequestedPlan(c, guide, fromLibrary);
}
function keepPlan() {
  const target = planReplacement;
  planReplacement = null;
  $('replacePlanDialog').close();
  target?.focus?.focus({preventScroll:true});
}
function replacePlan() {
  const pending = planReplacement;
  if (!$('replacePlanDialog').open || !pending) return;
  planReplacement = null;
  $('replacePlanDialog').close();
  const {c, analysis, revision, guide, fromLibrary} = pending;
  if (!active(c) || c.busy || c.analysis !== analysis || c.revision !== revision) return;
  // The draft is retained only by an explicit choice for this replacement.
  const retainedDraft = !$('keepEditedPlanReplyRow').hidden && $('keepEditedPlanReply').checked && c.editedReply && c.reply.trim() ? c.reply : '';
  return runRequestedPlan(c, guide, fromLibrary, retainedDraft);
}

async function analyze(guide = '', retainedDraft = '') {
  const c = current();
  if (!c || c.busy) return;
  const text = ticketText(c);
  // A clear short title is enough to start. The planner still asks for
  // clarification on vague text and prioritizes safety signals.
  if (!text) {
    c.error = 'Describe the problem first, then get a plan.';
    showError(c.error);
    $('title').focus();
    return;
  }
  rememberPlanPanels(c);
  if (c.analysis) c.readyNotesOpen = Boolean(planPanels.get(c.analysis)?.notes);
  c.previousPlan = c.analysis ? { analysis: c.analysis, guide: c.guide, reply: c.reply, restoredDraft: c.restoredDraft, editedReply: c.editedReply, reviewed: c.reviewed, reviewedAt: c.reviewedAt, checkedSteps: c.checkedSteps, solvedBy: c.solvedBy } : null;
  c.guide = guide;
  const revision = ++c.revision;
  c.controller=typeof AbortController==='function'?new AbortController():null;
  c.analysis = null; c.reviewed = false; c.reviewedAt = null; c.checkedSteps = new Set(); c.solvedBy = ''; c.busy = true; c.error = '';
  renderPlan(c); queue();
  try {
    const payload = { text, urgency: c.urgency, mode: c.mode, ...(guide ? { guide } : {}), ...(c.mode === 'ollama' && c.model ? { model: c.model } : {}) };
    const response = await fetch('/api/analyze', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload), ...(c.controller?{signal:c.controller.signal}:{}) });
    const data = await response.json();
    if (revision !== c.revision) return;
    if (!response.ok) throw Error(data.error || 'Analysis failed.');
    if (active(c)) rememberPlanPanels(c);
    planPanels.set(data, {notes: c.readyNotesOpen});
    c.readyNotesOpen = false;
    c.previousPlan = null;
    const draft = c.pendingReply || retainedDraft;
    c.analysis = data; c.restoredDraft=Boolean(draft); c.editedReply=c.restoredDraft; c.reply = draft || data.reply; c.pendingReply='';
  } catch (err) {
    if (revision !== c.revision) return;
    if (active(c)) rememberPlanPanels(c);
    c.error = (err.message || 'The local server is unavailable.') + (restorePreviousPlan(c) ? ' Previous plan kept.' : '');
  } finally {
    if (revision === c.revision) {
      c.busy = false;c.controller=null;
      if (active(c)) {
        // If a plan arrives while the analyst is typing, do not jump away.
        const notes = $('analystNotes');
        const resumeTyping = notes && document.activeElement === notes;
        const selection = resumeTyping ? [notes.selectionStart, notes.selectionEnd, notes.selectionDirection] : null;
        const readingGuide = $('kbDialog').open;
        renderPlan(c);
        // The visible error is already a live alert. Keep the analyst's
        // cursor if they are writing notes, including on a failed request.
        if (resumeTyping) {
          const nextNotes = $('analystNotes');
          nextNotes.focus({preventScroll:true});
          nextNotes.setSelectionRange?.(...selection);
          nextNotes.scrollIntoView({block:'nearest'});
        } else if (!readingGuide && c.error) focusPanel('error');
        else if (!readingGuide && stackedLayout() && c.analysis) focusPanel('planHeading');
        if (readingGuide) refreshKnowledgeActions();
      }
      queue();
    }
  }
}

// Preserve reading position by guide ID, rather than keeping stale ticket actions.
const openGuides = new Set();
// Keep guide availability current without rebuilding the article being read.
function canUseKnowledgeGuide(ticket, d) {
  return d.id !== 'KB-112' && ticket && ticketText(ticket) && !ticket.busy &&
    ticket.analysis?.decision !== 'escalate' && ticket.analysis?.picked_by !== 'safety' && ticket.analysis?.sources[0]?.id !== d.id;
}
function syncKnowledgeGuideAction(item, d) {
  const ticket = current(), info = item.children[1];
  const existing = [...info.children].find(node => node.dataset.guideAction === d.id);
  if (!canUseKnowledgeGuide(ticket, d)) {
    if (existing) {
      if (document.activeElement === existing) item.querySelector('summary').focus({preventScroll:true});
      existing.remove();
    }
    return;
  }
  const label = ticket.analysis ? 'Use guide (new plan)' : 'Use this guide';
  if (existing) { existing.textContent = label; return; }
  const use = el('button', 'btn subtle', label);
  use.type = 'button'; use.dataset.guideAction = d.id;
  use.addEventListener('click', async () => {
    if (!$('kbDialog').open || !$('kbArticles').contains(use) || !active(ticket) || !canUseKnowledgeGuide(ticket, d)) return;
    $('kbDialog').close();
    await requestPlan(d.id, true);
  });
  info.append(use);
}
function refreshKnowledgeActions() {
  if (!$('kbDialog').open) return;
  for (const item of $('kbArticles').children) {
    const guide = state.kb.find(d => d.id === item.dataset.guideId);
    if (guide) syncKnowledgeGuideAction(item, guide);
  }
}
function renderKnowledge() {
  const body = $('kbArticles');
  for (const article of body.children) {
    const id = article.dataset.guideId;
    if (id) article.open ? openGuides.add(id) : openGuides.delete(id);
  }
  body.replaceChildren();
  const query=searchWords($('kbSearch').value);
  // Search the full guide people can read, including why to act and when to hand off.
  const matches = state.kb.filter(d => matchesWords(query, [d.id, d.title, d.area, d.summary,
    d.guide?.summary, d.escalate, ...(d.tags || []), ...d.steps.map(s => s[1]),
    ...Object.values(d.guide?.steps || {}).flatMap(g => [g.title, g.how, g.means])]));
  const count = query.length ? matches.length + ' of ' + state.kb.length + ' guides' : state.kb.length + ' guides';
  if ($('kbMatchCount').textContent !== count) $('kbMatchCount').textContent = count;
  for (const d of matches) {
    const item = el('details', 'source dialog-article');
    item.dataset.guideId = d.id;
    item.open = openGuides.has(d.id);
    const head=add(el('summary'),el('span','source-id',d.id),el('strong','',d.title));
    head.setAttribute('aria-keyshortcuts', 'ArrowDown ArrowUp Home End');
    const list=el('ol');for(const step of d.steps)list.append(guideStep(d,step));
    const info=add(el('div','info'),el('p','',d.guide?.summary||d.summary),list,el('p','','When to hand it off: '+d.escalate));
    add(item,head,info); syncKnowledgeGuideAction(item, d); body.append(item);
  }
  if(!body.children.length)body.append(el('p','quiet','No guides match that. Try a simpler word.'));
}
// Browsing a guide is separate from choosing it for a ticket. Only the
// existing Use guide button can request a new plan.
function guideSummaries() {
  return [...$('kbArticles').querySelectorAll('[data-guide-id] > summary')];
}
function focusGuideRow(node) {
  node.focus({preventScroll:true});
  node.scrollIntoView({block:'nearest'});
}
function guideSearchKey(event) {
  if (!plainKey(event) || !['Enter','ArrowDown','ArrowUp'].includes(event.key)) return;
  const rows = guideSummaries();
  if (!rows.length) return;
  event.preventDefault();
  if (event.key === 'Enter' && event.repeat) return;
  const row = event.key === 'ArrowUp' ? rows.at(-1) : rows[0];
  if (event.key === 'Enter' && rows.length === 1) row.parentElement.open = true;
  focusGuideRow(row);
}
function guideRowKey(event) {
  if (!plainKey(event) || !['ArrowDown','ArrowUp','Home','End'].includes(event.key)) return;
  const rows = guideSummaries(), index = rows.indexOf(event.target);
  if (index < 0) return;
  event.preventDefault();
  if (event.key === 'ArrowUp' && index === 0) {
    focusGuideRow($('kbSearch'));
    return;
  }
  const next = event.key === 'Home' ? 0 : event.key === 'End' ? rows.length - 1 :
    Math.min(rows.length - 1, index + (event.key === 'ArrowDown' ? 1 : -1));
  focusGuideRow(rows[next]);
}
function updateWorkspaceActions(){
  const touched=[...state.cases.values()].filter(WorkspaceCodec.touched);
  const count=touched.length, unsaved=touched.filter(isUnsavedWork);
  $('workspaceCount').textContent=count+(count===1?' ticket':' tickets')+' · '+unsaved.length+' unsaved';
  $('saveWorkspace').disabled=count===0;
  const c=current(), single=$('saveTicketWorkspace');
  single.hidden=count<2 || !c || !WorkspaceCodec.touched(c);
  single.setAttribute('aria-label', c ? 'Download this ticket ('+c.ticket.id+')' : 'Download this ticket');
  const words = searchWords($('search').value), filtered = state.filter !== 'all' || words.length > 0;
  const visible = matchingQueueCases(words);
  const matching = filtered ? visible.filter(WorkspaceCodec.touched) : [];
  const matches = $('saveMatchingWorkspace');
  // Do not duplicate the whole-workspace or selected-ticket actions.
  matches.hidden = !matching.length || matching.length === count ||
    (matching.length === 1 && matching[0] === c && !single.hidden);
  matches.textContent = 'Download matches (' + matching.length + ')';
  matches.setAttribute('aria-label', 'Download matching tickets (' + matching.length + ')');
  if (matches.hidden && document.activeElement === matches) $('closeWorkspace').focus({preventScroll:true});
  const remaining = $('saveUnsavedWorkspace'), remainingFocused = document.activeElement === remaining;
  // Show only a distinct subset: the full, selected or matching download
  // may already contain exactly the unsaved ticket text.
  const sameMatches = !matches.hidden && matching.length === unsaved.length && unsaved.every(c => matching.includes(c));
  remaining.hidden = !unsaved.length || unsaved.length === count ||
    (!single.hidden && unsaved.length === 1 && unsaved[0] === c) || sameMatches;
  remaining.textContent = 'Download unsaved (' + unsaved.length + ')';
  if (remaining.hidden && remainingFocused) $('saveWorkspace').focus({preventScroll:true});
  // The batch is a report, not a portable workspace. Each visible ticket
  // must still have a current human approval, and it never marks work saved.
  const reports = visible.filter(c => c.analysis && !c.busy && c.reviewed && c.reviewedAt && c.reply.trim());
  const reviewed = $('saveReviewedReports');
  reviewed.hidden = reports.length < 2;
  reviewed.textContent = 'Save reviewed reports (' + reports.length + ')';
  if (reviewed.hidden && document.activeElement === reviewed) $('closeWorkspace').focus({preventScroll:true});
  return {matching, unsaved, reports};
}
// A file read belongs to the Save / open visit that started it. Closing
// the dialog cancels that import, even if File.text() resolves later.
let workspaceImport = null;
function cancelWorkspaceImport(){
  workspaceImport = null;
  $('workspaceFile').value = '';
  $('importWorkspaceButton').disabled = false;
}
function openWorkspace(){
  if ($('workspaceDialog').open) return;
  cancelWorkspaceImport();
  updateWorkspaceActions();
  $('workspaceStatus').textContent='';
  $('workspaceDialog').showModal();
}
function closeWorkspace(){
  cancelWorkspaceImport();
  dismissToolDialog('workspaceDialog', 'workspaceButton');
}
function downloadWorkspace(cases, filename, label){
  try{
    const entries=[...cases].filter(WorkspaceCodec.touched);
    const text=WorkspaceCodec.encode(entries);
    const exported=JSON.parse(text).cases;
    download(text,'application/json',filename);
    // Only a completed encode and started download covers these exact cases.
    // A reviewed report, a failed export or another ticket is not a workspace save.
    entries.forEach((c, i) => savedWork.set(c, exported[i]));
    updateLeaveGuard();
    updateWorkspaceActions();
    $('workspaceStatus').textContent=label+' was downloaded. Open that file here next time.';
  }catch(err){$('workspaceStatus').textContent=err.message;}
}
function saveWorkspace(){
  downloadWorkspace(state.cases.values(),'relay-workspace.json','Your work');
}
function saveTicketWorkspace(){
  // Only include the selected case, regardless of search/queue filter or
  // another case exceeding the size limit. Reuse the same portable codec.
  const c=current();
  updateWorkspaceActions();
  if (!$('workspaceDialog').open || $('saveTicketWorkspace').hidden || !c) return;
  downloadWorkspace([c],'relay-'+c.ticket.id+'.json',c.ticket.id);
}
function saveMatchingWorkspace(){
  // Reuse the exact visible queue filter, not the selected case or all work.
  const {matching} = updateWorkspaceActions();
  if (!$('workspaceDialog').open || $('saveMatchingWorkspace').hidden) return;
  downloadWorkspace(matching,'relay-matching-tickets.json','Filtered work');
}
function saveUnsavedWorkspace(){
  // Use the exact same portable snapshot check as the native leave guard.
  const {unsaved} = updateWorkspaceActions();
  if (!$('workspaceDialog').open || $('saveUnsavedWorkspace').hidden) return;
  downloadWorkspace(unsaved,'relay-unsaved-tickets.json','Unsaved work');
}
function saveReviewedReports(){
  const {reports} = updateWorkspaceActions();
  if (!$('workspaceDialog').open || $('saveReviewedReports').hidden) return;
  try {
    download(reports.map(c => reportMarkdown(reportFor(c))).join('\n\n---\n\n'), 'text/markdown', 'relay-reviewed-reports.md');
    $('workspaceStatus').textContent = reports.length + ' reviewed reports downloaded. Workspace files are unchanged.';
  } catch (err) { $('workspaceStatus').textContent = err.message; }
}
async function importWorkspace(){
  const input=$('workspaceFile');
  const file=input.files?.[0];
  if (!file || !$('workspaceDialog').open || workspaceImport) return;
  const operation = {};
  workspaceImport = operation;
  const activeImport = () => workspaceImport === operation && $('workspaceDialog').open;
  $('importWorkspaceButton').disabled = true;
  $('workspaceStatus').textContent='Opening your file…';
  try{
    if(file.size>WorkspaceCodec.MAX_BYTES)throw Error('Workspace file must be 500 KB or smaller.');
    const text = await file.text();
    if (!activeImport()) return;
    const entries=WorkspaceCodec.decode(text);
    if(!entries.length)throw Error('This workspace has no saved cases.');
    if(state.cases.size+entries.length>200)throw Error('Workspace limit: 200 total cases. Start a fresh session before importing more.');
    let first;
    for(const entry of entries){
      const id='HD-C'+String(state.nextCustom++).padStart(2,'0');
      const t={id,title:entry.title,text:entry.description,requester:'Imported ticket',team:'Imported',age:'Now',severity:entry.urgency,custom:true};
      const c=makeCase(t);c.notes=entry.notes;c.pendingReply=entry.draft;
      // The imported portable work is already in the opened file. Its fresh
      // plan and approval are intentionally not inherited.
      savedWork.set(c, WorkspaceCodec.reviewSafeEntry(c));
      state.cases.set(id,c);if(!first)first=c;
    }
    $('search').value='';changeFilter('custom');choose(first);
    $('workspaceStatus').textContent=entries.length+(entries.length===1?' ticket':' tickets')+' added. Get a new plan for each one.';
    updateWorkspaceActions();
  }catch(err){if (activeImport()) $('workspaceStatus').textContent=err.message;}
  finally{if (workspaceImport === operation) cancelWorkspaceImport();}
}
function knowledge() {
  renderKnowledge();$('kbDialog').showModal();$('kbSearch').focus();
}
let refreshingModels = false;
async function refreshModels() {
  // Model discovery is shared across tickets; do not start overlapping requests.
  if (refreshingModels) return;
  refreshingModels = true;
  state.modelStatus = 'Checking Ollama at localhost…'; $('refreshModels').disabled = true;
  if (current()) updateEngine(current());
  try {
    const response = await fetch('/api/models'); if (!response.ok) throw Error('Model list unavailable.');
    const data = await response.json(); state.models = data.models || [];
    state.modelDefault = state.models.includes(data.default) ? data.default : '';
    state.modelStatus = data.available && state.models.length ? state.models.length + ' installed local model(s) available.'
      : data.available ? 'No installed local models. Pull a model in Ollama first.' : 'Ollama is not running. Offline fallback is available.';
    // Discovery updates the list only. A change of model is a ticket edit
    // only when the analyst actually selects one.
  } catch { state.models = []; state.modelDefault = ''; state.modelStatus = 'Local model list unavailable.'; }
  finally { refreshingModels = false; if (current()) updateEngine(current()); $('refreshModels').disabled = false; }
}
const evaluationMoves = {triage: 'Try these steps', escalate: 'Hand it off', clarify: 'Ask for more info'};
const evaluationMoveGroup = item => Object.hasOwn(evaluationMoves, item.decision_expected) ? item.decision_expected : 'other';
const evaluationMoveLabel = move => evaluationMoves[move] || 'Other expected moves';
let evaluationMoveFilter = '';
// Use the full authored benchmark, not the filtered view or current ticket.
// Group by expected decision so a mistaken handoff cannot inflate another group.
function evaluationBreakdown(cases) {
  const groups = new Map(['escalate', 'clarify', 'triage'].map(move => [move, {move, total:0, matched:0}]));
  for (const item of cases) {
    const key = evaluationMoveGroup(item);
    if (!groups.has(key)) groups.set(key, {move:key, total:0, matched:0});
    const group = groups.get(key);
    group.total++;
    if (item.decision_pass === true) group.matched++;
  }
  return [...groups.values()];
}
function renderEvaluationBreakdown(data) {
  const breakdown = $('evalBreakdown'), rows = $('evalBreakdownRows'), clear = $('evalClearMove');
  breakdown.hidden = !data; rows.replaceChildren();
  clear.hidden = !data || !evaluationMoveFilter;
  clear.textContent = evaluationMoveFilter ? evaluationMoveLabel(evaluationMoveFilter) + ' ×' : '';
  clear.setAttribute('aria-label', 'Clear expected move filter: ' + evaluationMoveLabel(evaluationMoveFilter));
  if (!data) return;
  for (const group of evaluationBreakdown(data.cases)) {
    const label = evaluationMoveLabel(group.move);
    const button = add(el('button', 'eval-move-filter'), el('span', '', label),
      el('strong', '', group.total ? group.matched + '/' + group.total : 'Not tested'));
    button.type = 'button'; button.dataset.move = group.move; button.disabled = !group.total;
    button.setAttribute('aria-pressed', String(evaluationMoveFilter === group.move));
    button.setAttribute('aria-controls', 'evalCases');
    button.setAttribute('aria-label', label + (group.total ? ', ' + group.matched + ' of ' + group.total + ' matched' : ', not tested') + ' · filter expected move');
    button.addEventListener('click', () => {
      if (!$('evalDialog').open || button.disabled || !rows.contains(button) || !state.evaluationData) return;
      evaluationMoveFilter = evaluationMoveFilter === group.move ? '' : group.move;
      renderEvaluation();
      // Re-rendering rows must not lose keyboard focus or scroll the dialog.
      [...rows.children].map(row => row.children[0]).find(next => next.dataset.move === group.move)?.focus({preventScroll:true});
    });
    rows.append(add(el('li'), button));
  }
}
function clearEvaluationMove() {
  if (!evaluationMoveFilter) return;
  evaluationMoveFilter = '';
  renderEvaluation();
  $('evalSearch').focus({preventScroll:true});
}
// Compare only the unchanged, automatically planned synthetic case. Expected
// answers stay in the presentation layer and are never sent to the planner.
function practiceComparison(c) {
  const expected = c.ticket.practiceExpected, plan = c.analysis;
  if (!expected || !plan || c.mode !== 'offline' || plan.mode !== 'offline' || c.guide ||
      c.title !== c.ticket.title || c.description !== c.ticket.text || c.urgency !== c.ticket.severity) return '';
  return plan.sources[0].id === expected.guide && plan.decision === expected.move
    ? 'Practice check: guide and next move match.'
    : 'Practice check: expected ' + expected.guide + ' · ' + evaluationMoves[expected.move] + '.';
}
function evaluationDetails(item) {
  const picked = item.retrieved[0] || 'None', expected = evaluationMoves[item.decision_expected] || item.decision_expected;
  const actual = evaluationMoves[item.decision_actual] || item.decision_actual;
  return [
    item.top1 ? 'Guide: ' + picked + ' · matched' : 'Guide: expected ' + item.expected + ', picked ' + picked + (item.top3 ? ' (expected in the top three)' : ''),
    item.decision_pass ? 'Next move: ' + actual + ' · matched' : 'Next move: expected ' + expected + ', got ' + actual,
    'Step sources: ' + (item.citations_valid ? 'All found among retrieved guides' : 'Missing from retrieved guides')
  ];
}
// A filtered result is still the same authored case. Remember disclosures by
// case ID, not by DOM position, and resume the exact case after trying it.
const openEvaluationCases = new Set();
let resumeEvaluationId = '';
function rememberEvaluationCases() {
  for (const row of $('evalCases').children) {
    if (row.dataset.caseId) row.open ? openEvaluationCases.add(row.dataset.caseId) : openEvaluationCases.delete(row.dataset.caseId);
  }
}
function renderEvaluation() {
  rememberEvaluationCases();
  const data=state.evaluationData; $('evalCases').replaceChildren();
  renderEvaluationBreakdown(data);
  if(!data)return;
  const words = searchWords($('evalSearch').value);
  const guideTitles = new Map(state.kb.map(guide => [guide.id, guide.title]));
  const rows = data.cases.filter(item => {
    const pass = item.top1 && item.decision_pass && item.citations_valid;
    if ($('evalFailed').checked && pass) return false;
    if (evaluationMoveFilter && evaluationMoveGroup(item) !== evaluationMoveFilter) return false;
    const guides = [item.expected, item.retrieved[0]];
    return matchesWords(words, [item.id, item.kind, item.text, ...guides,
      ...guides.map(id => guideTitles.get(id)), item.decision_expected, item.decision_actual,
      evaluationMoves[item.decision_expected], evaluationMoves[item.decision_actual]]);
  });
  $('evalCount').textContent=rows.length+' of '+data.total+' tickets';
  for(const item of rows){
    const pass=item.top1&&item.decision_pass&&item.citations_valid;
    const head=add(el('summary'),el('span','source-id',item.id),el('strong','',item.kind),tag(pass?'Right':'Wrong',pass?'':'warn'));
    head.setAttribute('aria-keyshortcuts', 'ArrowDown ArrowUp Home End');
    const info=add(el('div','info'),el('p','',item.text),...evaluationDetails(item).map(line=>el('p','',line)));
    const run = el('button', 'btn subtle', 'Try ticket');
    run.type = 'button';
    const updateLimit = () => {
      run.disabled = state.cases.size >= 200;
      run.textContent = run.disabled ? 'Workspace full (200 tickets)' : 'Try ticket';
    };
    updateLimit();
    run.addEventListener('click', () => {
      if (!$('evalDialog').open || !$('evalCases').contains(run) || !state.evaluationData?.cases.includes(item)) return;
      updateLimit();
      if (run.disabled) return;
      // Keep the label out of the input so the first plan receives exactly
      // the benchmark text; no plan, guide override or approval is imported.
      const practiceLabel = 'Practice ' + item.id;
      resumeEvaluationId = item.id;
      $('evalDialog').close();
      const practiceExpected = {guide:item.expected, move:item.decision_expected};
      addCustomTicket({text:item.text, requester:practiceLabel, team:'Test results', practiceLabel, practiceExpected});
      focusPanel('ticketHeading');
    });
    // Share only the authored case ID, never a ticket, draft, note or local path.
    const share = el('button', 'btn subtle', 'Copy link'); share.type = 'button';
    share.title = 'Copy public link to this fictional test case';
    share.disabled = !validBenchmarkId(item.id);
    const shareStatus = el('span', 'quiet'); shareStatus.setAttribute('role', 'status');
    const shareFallback = el('input'); shareFallback.type = 'url'; shareFallback.readOnly = true;
    shareFallback.hidden = true; shareFallback.setAttribute('aria-label', 'Public test case link');
    share.addEventListener('click', async () => {
      if (share.disabled || !$('evalDialog').open || !$('evalCases').contains(share) || !state.evaluationData?.cases.includes(item)) return;
      const url = 'https://x4b4.github.io/relay/' + BENCHMARK_HASH + '/' + item.id;
      try {
        await navigator.clipboard.writeText(url);
        if (!$('evalCases').contains(share)) return;
        shareFallback.hidden = true; shareStatus.textContent = 'Link copied.';
      } catch {
        if (!$('evalCases').contains(share)) return;
        shareFallback.value = url; shareFallback.hidden = false; shareFallback.focus(); shareFallback.select();
        shareStatus.textContent = 'Copy this link.';
      }
    });
    info.append(add(el('div', 'review-actions eval-case-actions'), run, share, shareStatus), shareFallback);
    const row = add(el('details','source'),head,info);
    row.dataset.caseId = item.id;
    row.open = openEvaluationCases.has(item.id);
    $('evalCases').append(row);
  }
  const hasExpectedMove = !evaluationMoveFilter || data.cases.some(item => evaluationMoveGroup(item) === evaluationMoveFilter);
  if (!rows.length) $('evalCases').append(el('p', 'quiet', words.length || !hasExpectedMove || (evaluationMoveFilter && !$('evalFailed').checked)
    ? 'No test tickets match these filters.' : evaluationMoveFilter ? 'No issues for this expected move.' : 'No issues. Relay got all of these right.'));
}
// Keyboard browsing follows the same pattern as the guide library. Opening
// a result only reveals the fictional example; Try ticket remains explicit.
function evaluationSummaries() {
  return [...$('evalCases').children].filter(row => row.dataset.caseId).map(row => row.querySelector('summary'));
}
function focusEvaluationRow(node) {
  node.focus({preventScroll:true});
  node.scrollIntoView({block:'nearest'});
}
function evaluationSearchKey(event) {
  if (!$('evalDialog').open || !plainKey(event) || !['Enter','ArrowDown','ArrowUp'].includes(event.key)) return;
  const rows = evaluationSummaries();
  if (!rows.length) return;
  event.preventDefault();
  if (event.key === 'Enter' && event.repeat) return;
  const row = event.key === 'ArrowUp' ? rows.at(-1) : rows[0];
  if (event.key === 'Enter' && rows.length === 1) row.parentNode.open = true;
  focusEvaluationRow(row);
}
function evaluationRowKey(event) {
  if (!$('evalDialog').open || !plainKey(event) || !['ArrowDown','ArrowUp','Home','End'].includes(event.key)) return;
  const rows = evaluationSummaries(), index = rows.indexOf(event.target);
  if (index < 0) return;
  event.preventDefault();
  if (event.key === 'ArrowUp' && index === 0) {
    focusEvaluationRow($('evalSearch'));
    return;
  }
  const next = event.key === 'Home' ? 0 : event.key === 'End' ? rows.length - 1 :
    Math.min(rows.length - 1, index + (event.key === 'ArrowDown' ? 1 : -1));
  focusEvaluationRow(rows[next]);
}
function saveEvaluation() {
  // Only the authored offline benchmark, never a live workspace or a filtered subset.
  if (!$('evalDialog').open || state.evaluating || !state.evaluationData) return;
  download(JSON.stringify(state.evaluationData, null, 2), 'application/json', 'relay-test-results.json');
}
async function runEvaluation(){
  if(state.evaluating)return;rememberEvaluationCases();state.evaluating=true;state.evaluationData=null;$('evalRerun').disabled=$('evalSave').disabled=true;$('evalScope').textContent='Running the practice tickets…';$('evalMetrics').replaceChildren();$('evalCases').replaceChildren();$('evalCount').textContent='';renderEvaluationBreakdown(null);
  try{
    const response=await fetch('/api/evaluation');if(!response.ok)throw Error('Evaluation unavailable');
    const data=await response.json();state.evaluationData=data;$('evalScope').textContent='I wrote '+data.total+' fictional tickets with expected answers. These test built-in matching only, not local AI or real-world accuracy.';
    const names=[['top1','Right guide'],['top3','In the top three'],['decision_pass','Right next move'],['citations_valid','Steps from a guide']];
    for(const [key,label] of names)$('evalMetrics').append(add(el('div','eval-stat'),el('span','label',label),el('strong','',data.metrics[key]+'/'+data.total)));
    renderEvaluation(); focusLinkedBenchmarkCase();
  }catch(err){state.evaluationData=null;$('evalScope').textContent=err.message;}finally{state.evaluating=false;$('evalRerun').disabled=false;$('evalSave').disabled=!state.evaluationData;}
}
async function evaluation() {
  const resume = resumeEvaluationId && state.evaluationData;
  const id = resumeEvaluationId;
  resumeEvaluationId = '';
  if (!resume) {
    $('evalBreakdown').open=false;
    $('evalFailed').checked=false;
    $('evalSearch').value='';
    evaluationMoveFilter = '';
    openEvaluationCases.clear();
    $('evalCases').replaceChildren();
  }
  $('evalDialog').showModal();
  if (resume) {
    // Keep the last run, search and result; Run again is still explicit.
    renderEvaluation();
    const row = [...$('evalCases').children].find(item => item.dataset.caseId === id);
    const target = row?.querySelector('summary') || $('evalSearch');
    target.focus({preventScroll:true});
    target.scrollIntoView({block:'center'});
    focusLinkedBenchmarkCase();
  } else await runEvaluation();
}
// A public benchmark link opens the same fictional offline evaluation. It
// carries at most one authored case ID and never starts a ticket analysis.
const BENCHMARK_HASH = '#test-results';
const validBenchmarkId = id => typeof id === 'string' && /^EV-\d{2,4}$/.test(id);
function benchmarkCaseId(hash) {
  if (hash === BENCHMARK_HASH) return '';
  const prefix = BENCHMARK_HASH + '/';
  const id = typeof hash === 'string' && hash.startsWith(prefix) ? hash.slice(prefix.length) : null;
  return validBenchmarkId(id) ? id : null;
}
let benchmarkReady = false, linkedEvaluation = false, pendingBenchmarkCase = '';
function focusLinkedBenchmarkCase() {
  if (!linkedEvaluation || !pendingBenchmarkCase || !$('evalDialog').open || !state.evaluationData) return;
  const id = pendingBenchmarkCase;
  pendingBenchmarkCase = '';
  // A direct case link takes priority over filters, but does not change the
  // authored benchmark, its denominator, or any ticket workspace state.
  $('evalFailed').checked = false; $('evalSearch').value = ''; evaluationMoveFilter = '';
  renderEvaluation();
  const row = [...$('evalCases').children].find(item => item.dataset.caseId === id);
  if (row) { row.open = true; openEvaluationCases.add(id); }
  else $('evalCount').textContent += ' · Test case not found';
  const target = row?.querySelector('summary') || $('evalSearch');
  target.focus({preventScroll:true}); target.scrollIntoView({block:'center'});
}
function syncBenchmarkLink() {
  if (!benchmarkReady) return;
  const id = benchmarkCaseId(window.location?.hash);
  if (id !== null) {
    if ($('evalDialog').open) {
      linkedEvaluation = true; pendingBenchmarkCase = id; focusLinkedBenchmarkCase(); return;
    }
    if (document.querySelector?.('dialog[open]')) return;
    linkedEvaluation = true; pendingBenchmarkCase = id;
    if (compactLayout()) toolsExpanded(false);
    evaluation();
  } else if (linkedEvaluation) {
    linkedEvaluation = false; pendingBenchmarkCase = '';
    dismissToolDialog('evalDialog', 'evalButton');
  }
}
function clearBenchmarkLink() {
  if ($('evalDialog').open || !linkedEvaluation) return;
  linkedEvaluation = false; pendingBenchmarkCase = '';
  if (benchmarkCaseId(window.location?.hash) !== null) {
    // Closing (including Try ticket) consumes the direct link without
    // creating an extra Back entry. Ordinary Tools use stays unchanged.
    window.history.replaceState(window.history.state, '', window.location.href.split('#')[0]);
  }
}
async function init() {
  try {
    const [a, b] = await Promise.all([fetch('/api/tickets').then(r => r.json()), fetch('/api/kb').then(r => r.json())]);
    state.kb = b.articles; state.tickets = a.tickets;
    for (const t of state.tickets) state.cases.set(t.id, makeCase(t));
    $('kbCount').textContent = state.kb.length; choose(state.cases.values().next().value);
    benchmarkReady = true; syncBenchmarkLink();
  } catch { showError('Could not load Relay. Start the local app with python launch.py.'); }
}
// The phone menu collapses when a tool opens, so its trigger is hidden.
// Restore focus only on dismissal, not when a tool starts ticket work.
function dismissToolDialog(dialogId, triggerId) {
  const dialog = $(dialogId);
  if (!dialog.open) return;
  dialog.close();
  const collapsed = compactLayout() && $('toolsMenu').dataset.collapsed === 'true';
  $(collapsed ? 'toolsToggle' : triggerId).focus({preventScroll:true});
}
function toolsExpanded(expanded){$('toolsMenu').dataset.collapsed=String(!expanded);$('toolsToggle').setAttribute('aria-expanded',String(expanded));}
$('toolsToggle').addEventListener('click',()=>toolsExpanded($('toolsMenu').dataset.collapsed==='true'));
toolsExpanded(!compactLayout());
$('toolsMenu').addEventListener('click',e=>{if(compactLayout()&&(e.target.closest('button')||e.target.closest('a')))toolsExpanded(false);});
window.matchMedia?.('(max-width: 760px)').addEventListener?.('change',()=>toolsExpanded(!compactLayout()));
$('queueToggle').addEventListener('click', () => queueExpanded($('queueBody').dataset.collapsed === 'true'));
queueExpanded(!compactLayout());
$('search').addEventListener('input', () => queue(true));
$('search').addEventListener('keydown', queueSearchKey);
$('clearQueueFilters').addEventListener('click', () => {
  $('search').value = '';
  changeFilter('all');
  $('search').focus({preventScroll:true});
});
$('filters').addEventListener('click', e => { const b = e.target.closest('button'); if (b?.dataset.filter) changeFilter(b.dataset.filter); });
$('newTicket').addEventListener('click', newTicket);
$('removeTicket').addEventListener('click', askRemoveTicket);
$('cancelRemove').addEventListener('click', () => $('removeDialog').close());
$('confirmRemove').addEventListener('click', removeTicket);
$('removeDialog').addEventListener('close', () => { if (!$('removeDialog').open) removalTarget = null; });
$('description').addEventListener('input', () => { updateCount(); inputChanged('description', $('description').value); });
$('title').addEventListener('input', () => inputChanged('title', $('title').value));
$('urgency').addEventListener('change', () => inputChanged('urgency', $('urgency').value));
$('mode').addEventListener('change', () => {
  const c = current(); if (!c) return; inputChanged('mode', $('mode').value); updateEngine(c); if (c.mode === 'ollama') refreshModels();
});
$('localModel').addEventListener('change', () => inputChanged('model', $('localModel').value));
$('refreshModels').addEventListener('click', refreshModels);
$('analyze').addEventListener('click', () => requestPlan());
$('keepPlan').addEventListener('click', keepPlan);
$('confirmReplacePlan').addEventListener('click', replacePlan);
$('replacePlanDialog').addEventListener('cancel', e => { e.preventDefault(); keepPlan(); });
$('keepReply').addEventListener('click', keepReply);
$('confirmReplaceReply').addEventListener('click', replaceReply);
$('replaceReplyDialog').addEventListener('cancel', e => { e.preventDefault(); keepReply(); });
$('cancelAnalysis').addEventListener('click',stopWaiting);
$('backToQueue').addEventListener('click', returnToQueue);
$('backToTicket').addEventListener('click',()=>focusPanel('ticketHeading'));
$('returnToPlan').addEventListener('click', () => {
  const c = current();
  if (c?.analysis && !c.busy) focusPanel('planHeading');
});
$('jumpToReply').addEventListener('click', () => {
  const c = current();
  if (!c?.analysis || c.busy || !$('replyHeading')) return;
  focusPanel('replyHeading');
});
$('workspaceButton').addEventListener('click',openWorkspace);
$('closeWorkspace').addEventListener('click', closeWorkspace);
$('workspaceDialog').addEventListener('cancel', e => { e.preventDefault(); closeWorkspace(); });
$('workspaceDialog').addEventListener('close', () => { if (!$('workspaceDialog').open) cancelWorkspaceImport(); });
$('saveWorkspace').addEventListener('click',saveWorkspace);
$('saveTicketWorkspace').addEventListener('click',saveTicketWorkspace);
$('saveMatchingWorkspace').addEventListener('click',saveMatchingWorkspace);
$('saveUnsavedWorkspace').addEventListener('click',saveUnsavedWorkspace);
$('saveReviewedReports').addEventListener('click',saveReviewedReports);
$('importWorkspaceButton').addEventListener('click',()=>$('workspaceFile').click());
$('workspaceFile').addEventListener('change',importWorkspace);
$('kbButton').addEventListener('click', knowledge);
$('closeKb').addEventListener('click', () => dismissToolDialog('kbDialog', 'kbButton'));
$('kbDialog').addEventListener('cancel', e => { e.preventDefault(); dismissToolDialog('kbDialog', 'kbButton'); });
$('kbSearch').addEventListener('input',renderKnowledge);
$('kbSearch').addEventListener('keydown',guideSearchKey);
$('kbArticles').addEventListener('keydown',guideRowKey);
$('evalButton').addEventListener('click', evaluation);
$('closeEval').addEventListener('click', () => dismissToolDialog('evalDialog', 'evalButton'));
$('evalDialog').addEventListener('cancel', e => { e.preventDefault(); dismissToolDialog('evalDialog', 'evalButton'); });
$('evalDialog').addEventListener('close', clearBenchmarkLink);
window.addEventListener?.('hashchange', syncBenchmarkLink);
$('evalSearch').addEventListener('input',renderEvaluation);
$('evalSearch').addEventListener('keydown',evaluationSearchKey);
$('evalCases').addEventListener('keydown',evaluationRowKey);
$('evalClearMove').addEventListener('click',clearEvaluationMove);
$('evalFailed').addEventListener('change',renderEvaluation);$('evalRerun').addEventListener('click',runEvaluation);
$('evalSave').addEventListener('click',saveEvaluation);
document.addEventListener?.('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && !document.querySelector?.('dialog[open]')) {
    e.preventDefault(); requestPlan();
  }
});
init();
