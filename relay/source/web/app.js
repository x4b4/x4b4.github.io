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
const state = { tickets: [], cases: new Map(), kb: [], selected: null, filter: 'all', nextCustom: 1, models: [], modelStatus: 'Not checked', evaluationData:null, evaluating:false };

function makeCase(ticket) {
  return { ticket, title: ticket.title, description: ticket.text, urgency: ticket.severity, mode: 'offline', model: '', revision: 0, busy: false, controller:null, analysis: null, reply: '', pendingReply: '', restoredDraft: false, reviewed: false, reviewedAt: null, checkedSteps: new Set(), notes: '', error: '', custom: ticket.custom || false };
}
const current = () => state.cases.get(state.selected);
const active = c => c && state.selected === c.ticket.id;

function queue() {
  const q = $('search').value.trim().toLowerCase();
  const all = [...state.cases.values()].sort((a,b)=>Number(b.custom)-Number(a.custom) || (a.custom&&b.custom ? b.ticket.id.localeCompare(a.ticket.id,undefined,{numeric:true}) : 0));
  const data = all.filter(c => (!q || [c.ticket.id, c.title, c.description, c.ticket.team].join(' ').toLowerCase().includes(q))
    && (state.filter === 'all' || (state.filter === 'custom' && c.custom) || (state.filter === 'urgent' && c.urgency === 'urgent') || (state.filter === 'reviewed' && c.reviewed)));
  $('queueCount').textContent = all.length;
  $('urgentCount').textContent = all.filter(c => c.urgency === 'urgent').length;
  $('reviewCount').textContent = all.filter(c => c.reviewed).length;
  const list = $('tickets');
  list.replaceChildren();
  for (const c of data) {
    const t = c.ticket;
    const button = el('button', 'ticket' + (active(c) ? ' selected' : ''));
    button.setAttribute('aria-pressed', String(active(c)));
    const dot = el('span', 'ticket-dot' + (c.reviewed ? ' reviewed' : c.urgency === 'urgent' ? ' urgent' : ''));
    dot.setAttribute('aria-hidden', 'true');
    const copy = el('span', 'ticket-copy');
    const top = el('small');
    const status = c.reviewed ? 'Reviewed' : c.busy ? 'Analyzing' : c.analysis ? 'Plan ready' : t.age;
    add(top, el('span', 'ticket-ref', t.id), el('span', '', status));
    add(copy, top, el('strong', '', c.title.trim() || 'Untitled ticket'), el('small', '', t.team + (c.urgency === 'urgent' ? ' · Urgent' : '')));
    add(button, dot, copy);
    button.addEventListener('click', () => choose(c));
    list.append(button);
  }
  if (!data.length) list.append(el('span', 'placeholder', 'No tickets match this filter.'));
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
    const selected = p.dataset.filter === filter;
    p.classList.toggle('active', selected);
    p.setAttribute('aria-pressed', String(selected));
  }
  queue();
}
function clearResult() {
  $('analysisStatus').textContent = 'READY';
  const box = el('div', 'empty');
  add(box, el('span', 'empty-logo', '↳'), el('h3', '', 'Ready when you are'), el('p', '', 'Analyze the ticket to see next steps and supporting evidence.'));
  $('result').replaceChildren(box);
}
function showError(text) { $('error').textContent = text; $('error').hidden = !text; }
function updateEngine(c) {
  const local = c.mode === 'ollama';
  $('mode').value = c.mode;
  $('modelConfig').hidden = !local;
  $('metricEngine').textContent = local ? 'Local AI' : 'Offline';
  $('modeHelp').textContent = local
    ? 'Uses a running Ollama model at localhost. Falls back safely if unavailable.'
    : 'Uses local runbooks. No model or API key required.';
  const select = $('localModel');
  select.replaceChildren();
  if (!state.models.length) {
    const option = el('option', '', 'Default (configured)'); option.value = '';
    select.append(option);
  } else {
    for (const name of state.models) { const option = el('option', '', name); option.value = name; select.append(option); }
  }
  select.value = state.models.includes(c.model) ? c.model : state.models[0] || '';
  $('modelStatus').textContent = state.modelStatus;
}
function renderPlan(c) {
  $('result').setAttribute('aria-busy',String(c.busy));
  $('analyze').disabled = c.busy;
  $('cancelAnalysis').hidden = !c.busy;
  $('analyze').textContent = c.busy ? 'Analyzing…' : c.analysis ? 'Analyze again' : 'Analyze ticket';
  showError(c.error);
  if (c.busy) {
    $('analysisStatus').textContent = 'ANALYZING';
    $('result').replaceChildren(el('div', 'loading', 'Preparing a plan…'));
  } else if (c.analysis) {
    showResult(c);
  } else {
    clearResult();
  }
}
function choose(c) {
  if (!c) return;
  state.selected = c.ticket.id;
  const t = c.ticket;
  $('ticketId').textContent = t.id;
  $('title').value = c.title;
  $('description').value = c.description;
  $('urgency').value = c.urgency;
  const meta = $('ticketMeta');
  meta.replaceChildren();
  add(meta, el('span', 'initials', c.custom ? '+' : t.requester.split(' ').map(w => w[0]).join('')),
    el('strong', '', t.requester), el('span', 'quiet', c.custom ? 'Fictional request' : t.team + ' · ' + t.age + ' ago'));
  updateCount();
  updateEngine(c);
  renderPlan(c);
  queue();
  if (compactLayout()) queueExpanded(false);
}
function newTicket() {
  if(state.cases.size>=200){showError('Workspace limit: 200 cases. Export your work and start a fresh session.');return;}
  const id = 'HD-C' + String(state.nextCustom++).padStart(2, '0');
  const t = { id, title: '', text: '', requester: 'Custom ticket', team: 'Lab', age: 'Now', severity: 'normal', custom: true };
  const c = makeCase(t);
  state.cases.set(id, c);
  $('search').value = '';
  changeFilter('all');
  choose(c);
  $('title').focus();
}
function invalidate(c) {
  c.controller?.abort();c.controller=null;c.revision++;
  c.analysis = null;
  c.reply = ''; c.pendingReply=''; c.restoredDraft=false;
  c.reviewed = false;
  c.reviewedAt = null;
  c.checkedSteps = new Set();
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

function evidence(source, runbook) {
  const details = el('details', 'source');
  details.id = 'source-' + source.id;
  const summary = el('summary');
  add(summary, el('span', 'source-id', source.id), el('strong', '', source.title));
  const info = el('div', 'info');
  add(info, el('div', '', source.summary), el('div', 'matches', source.score === null
    ? 'Safety route · ' + source.matches.join(', ')
    : 'Search relevance ' + source.score.toFixed(1) + ' · ' + (source.matches.length ? source.matches.join(', ') : 'Clarification fallback')));
  if (runbook) {
    const list = el('ol', 'evidence-list');
    for (const step of runbook.steps) list.append(el('li', '', step[1]));
    info.append(list);
  }
  return add(details, summary, info);
}

function invalidateReview(c) {
  c.reviewed = false; c.reviewedAt = null;
  const check=$('reviewCheck'),mark=$('markReview'),copy=$('copyReply'),json=$('exportJson'),md=$('exportMd'),info=$('reviewStatus');
  if (check) check.checked=false;
  for(const button of [mark,copy,json,md]) if(button) button.disabled=true;
  if (info) info.textContent='';
  $('analysisStatus').textContent='REVIEW NEEDED';
  queue();
}

function reportFor(c) {
  return { ticket_id: c.ticket.id, reviewed_at: c.reviewedAt, analysis: c.analysis,
    checked_step_ids: [...c.checkedSteps], analyst_notes: c.notes, reviewed_reply: c.reply,
    review_status: 'human-reviewed demo', external_action_taken: false };
}

function reportMarkdown(report) {
  const {analysis:a}=report;
  const lines=['# Relay review — '+report.ticket_id,'','Reviewed: '+report.reviewed_at,'',
    'Route: '+a.route+' | Priority: '+a.priority+' | Engine: '+a.mode,
    'Decision: '+a.decision,'','## Plan',a.summary,'',a.reason||'',''];
  for (const step of a.steps) lines.push('- ['+(report.checked_step_ids.includes(step.id)?'x':' ')+'] '+step.text+' ('+step.source+')');
  lines.push('','## Suggested question',a.question?.text||'None.',a.question?.source?'Source: '+a.question.source:'','','## Escalation',a.escalation,'','## Evidence',...a.sources.map(s=>'- '+s.id+': '+s.title),'','## Analyst notes',report.analyst_notes||'None.','','## Reviewed reply',report.reviewed_reply,'','Synthetic demo; no external action was taken.');
  return lines.join('\n');
}

function makeReview(c) {
  const data = c.analysis;
  const review = el('div', 'review');
  const draft = el('textarea'); draft.id = 'draft'; draft.value = c.reply; draft.setAttribute('aria-label', 'Editable reply draft');
  const label = el('label', 'review-label');
  const check = el('input'); check.type = 'checkbox'; check.id = 'reviewCheck'; check.checked = c.reviewed;
  add(label, check, el('span', '', 'I reviewed the sources, proposed steps and draft reply.'));
  const mark = el('button', 'btn primary', 'Mark reviewed'); mark.id='markReview'; mark.disabled = true;
  const copy = el('button', 'btn', 'Copy reviewed draft'); copy.id='copyReply'; copy.disabled = !c.reviewed;
  const exportBtn = el('button', 'btn', 'Export review'); exportBtn.id='exportJson'; exportBtn.disabled = !c.reviewed;
  const markdown = el('button','btn','Export Markdown'); markdown.id='exportMd'; markdown.disabled=!c.reviewed;
  const info = el('div', 'review-status'); info.id='reviewStatus'; info.setAttribute('role', 'status');
  if (c.reviewed) info.textContent = 'Review recorded in this session. Nothing was sent.';
  else if(c.restoredDraft) info.textContent='Imported draft restored. Review it against the new plan.';
  function resetApproval() { invalidateReview(c); }
  check.addEventListener('change', () => { if (!check.checked) resetApproval(); else { mark.disabled = !c.reply.trim(); if(!c.reply.trim()) info.textContent='Add a reply before reviewing.'; } });
  draft.addEventListener('input', () => { c.reply = draft.value; resetApproval(); const addQ=$('addQuestion');if(addQ)addQ.disabled=c.reply.includes(data.question?.text||''); });
  mark.addEventListener('click', () => {
    if (!check.checked || !c.reply.trim() || !active(c) || c.analysis !== data) return;
    c.reviewed = true; c.reviewedAt = new Date().toISOString(); mark.disabled = true; copy.disabled = false; exportBtn.disabled = false; markdown.disabled=false;
    $('analysisStatus').textContent = 'REVIEWED'; info.textContent = 'Review recorded in this session. Nothing was sent.'; queue();
  });
  copy.addEventListener('click', async () => {
    if (!c.reviewed || !active(c) || c.analysis !== data) return;
    try { await navigator.clipboard.writeText(c.reply); info.textContent = 'Reviewed draft copied. Nothing was sent.'; }
    catch { draft.focus(); draft.select(); info.textContent = 'Select and copy the reviewed draft manually.'; }
  });
  exportBtn.addEventListener('click', () => {
    if (!c.reviewed || !active(c) || c.analysis !== data) return;
    const report = reportFor(c);
    download(JSON.stringify(report, null, 2), 'application/json', c.ticket.id + '-relay-review.json');
    info.textContent = 'Review exported locally.';
  });
  markdown.addEventListener('click',()=>{
    if (!c.reviewed || !active(c) || c.analysis!==data) return;
    download(reportMarkdown(reportFor(c)), 'text/markdown', c.ticket.id+'-relay-review.md');
    info.textContent='Markdown report exported locally.';
  });
  const notes=el('textarea','notes');notes.id='analystNotes';notes.value=c.notes;notes.placeholder='Optional fictional findings or notes…';notes.setAttribute('aria-label','Analyst notes');
  notes.addEventListener('input',()=>{c.notes=notes.value;invalidateReview(c);});
  const notesDetails=add(el('details','notes-details'),el('summary','','Analyst notes'),notes);
  const actions = add(el('div', 'review-actions'), mark, copy, exportBtn, markdown);
  return add(review, el('h3', '', 'Review reply'), el('p', '', 'Edit the suggested reply, then approve it to copy or export. Relay never sends it.'), notesDetails, draft, label, actions, info);
}
function download(content, type, name) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const a = el('a'); a.href = url; a.download = name; document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function showResult(c) {
  const data = c.analysis;
  $('analysisStatus').textContent = c.reviewed ? 'REVIEWED' : 'REVIEW NEEDED';
  const root = $('result'); root.replaceChildren();
  const top = add(el('div', 'result-top'), tag(data.decision, data.decision === 'escalate' ? 'danger' : data.decision === 'clarify' ? 'warn' : ''),
    tag(data.priority, data.priority === 'urgent' ? 'danger' : 'neutral'), tag(data.mode === 'ollama' ? 'LOCAL AI' : 'OFFLINE PLAN', 'neutral'));
  add(root, top, el('h3', '', data.route), el('p', 'summary', data.summary));
  for (const flag of data.flags) root.append(el('div', 'warning', flag));
  if (data.warning) root.append(el('div', 'warning', data.warning));
  if (data.redactions) root.append(el('p', 'tiny', data.redactions + ' sensitive pattern(s) redacted before processing.'));
  const explanation=add(el('details','explanation'),el('summary','','Why this plan?'),el('p','quiet',data.reason||data.summary));if(data.related_note)explanation.append(el('p','quiet',data.related_note));root.append(explanation);
  if(data.question){
    const block=el('section','question-block');const title=el('div','question-top');
    add(title,el('strong','','Suggested question'),tag(data.question.selection==='local_ai'?'AI selected':'Runbook','neutral'));
    const question=el('p','',data.question.text);
    const cite=el('button','citation',data.question.source);cite.setAttribute('aria-label','Evidence for suggested question '+data.question.source);
    cite.addEventListener('click',()=>{const node=$('source-'+data.question.source);if(node){node.open=true;node.scrollIntoView({block:'nearest'});node.querySelector('summary')?.focus();}});
    question.append(cite);
    const button=el('button','btn subtle','Add to reply');button.id='addQuestion';button.disabled=c.reply.includes(data.question.text);
    button.addEventListener('click',()=>{
      if(!active(c)||c.analysis!==data||c.reply.includes(data.question.text))return;
      c.reply=(c.reply.trim()?c.reply.trim()+'\n\n':'')+data.question.text;
      const draft=$('draft');if(draft)draft.value=c.reply;
      button.disabled=true;invalidateReview(c);
    });
    add(block,title,question,button);root.append(block);
  }
  const progress=el('span','check-progress',c.checkedSteps.size+' / '+data.steps.length+' checked');progress.id='stepProgress';
  add(root,add(el('div','steps-head'),el('h3','','Proposed next steps'),progress),el('p','tiny','Check steps off as you review the fictional case. Relay does not execute anything.'));
  const steps = el('ol', 'steps');
  data.steps.forEach((step, i) => {
    const desc = el('div', '', step.text + ' ');
    const cite = el('button', 'citation', step.source); cite.type = 'button'; cite.setAttribute('aria-label', 'Open evidence ' + step.source);
    cite.addEventListener('click', () => {
      const node = $('source-' + step.source);
      if (node) { node.open = true; node.scrollIntoView({ block: 'nearest' }); node.querySelector('summary')?.focus(); }
    });
    desc.append(cite);
    if (data.focus_ids?.includes(step.id)) {
      const focus = el('span', 'focus-badge', 'AI focus'); focus.title = 'Selected by the local model; runbook order preserved'; desc.append(focus);
    }
    const checkbox=el('input','step-check');checkbox.type='checkbox';checkbox.checked=c.checkedSteps.has(step.id);
    checkbox.setAttribute('aria-label','Mark step '+(i+1)+' checked');
    checkbox.addEventListener('change',()=>{
      if(checkbox.checked)c.checkedSteps.add(step.id);else c.checkedSteps.delete(step.id);
      progress.textContent=c.checkedSteps.size+' / '+data.steps.length+' checked';
      invalidateReview(c);
    });
    steps.append(add(el('li'),checkbox,desc));
  });
  add(root, steps, el('h3', '', 'Escalation'), el('p', 'summary', data.escalation), el('h3', '', 'Retrieved evidence'));
  for (const source of data.sources) root.append(evidence(source, state.kb.find(d => d.id === source.id)));
  root.append(makeReview(c));
}

function stopWaiting(){
  const c=current();if(!c?.busy)return;
  c.revision++;c.controller?.abort();c.controller=null;c.busy=false;c.error='Stopped waiting. A discarded local model request may still finish in the background.';
  renderPlan(c);queue();
}

async function analyze() {
  const c = current();
  if (!c || c.busy) return;
  if (!c.description.trim()) { c.error = 'Enter a fictional ticket description before analyzing.'; showError(c.error); return; }
  const text = [c.title.trim(), c.description.trim()].filter(Boolean).join('\n');
  const revision = ++c.revision;
  c.controller=typeof AbortController==='function'?new AbortController():null;
  c.analysis = null; c.reviewed = false; c.reviewedAt = null; c.checkedSteps = new Set(); c.busy = true; c.error = '';
  renderPlan(c); queue();
  try {
    const payload = { text, urgency: c.urgency, mode: c.mode, ...(c.mode === 'ollama' && c.model ? { model: c.model } : {}) };
    const response = await fetch('/api/analyze', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload), ...(c.controller?{signal:c.controller.signal}:{}) });
    const data = await response.json();
    if (revision !== c.revision) return;
    if (!response.ok) throw Error(data.error || 'Analysis failed.');
    c.analysis = data; c.restoredDraft=Boolean(c.pendingReply); c.reply = c.pendingReply || data.reply; c.pendingReply='';
  } catch (err) {
    if (revision !== c.revision) return;
    c.error = err.message || 'The local server is unavailable.';
  } finally {
    if (revision === c.revision) {
      c.busy = false;c.controller=null;
      if (active(c)) {
        renderPlan(c);
        if (stackedLayout() && c.analysis) { $('planHeading').focus({preventScroll:true}); $('planHeading').scrollIntoView({block:'start'}); }
      }
      queue();
    }
  }
}

function renderKnowledge() {
  const body = $('kbArticles'); body.replaceChildren();
  const query=$('kbSearch').value.trim().toLowerCase();
  for (const d of state.kb.filter(d=>!query || [d.id,d.title,d.area,d.summary,...(d.tags||[]),...d.steps.map(s=>s[1])].join(' ').toLowerCase().includes(query))) {
    const item = el('details', 'source dialog-article');
    const head=add(el('summary'),el('span','source-id',d.id),el('strong','',d.title));
    const list=el('ol');for(const step of d.steps)list.append(el('li','',step[1]));
    const info=add(el('div','info'),el('p','',d.summary),list,el('p','','Escalation: '+d.escalate));
    add(item,head,info);body.append(item);
  }
  if(!body.children.length)body.append(el('p','quiet','No runbooks match this search.'));
}
function openWorkspace(){
  const count=[...state.cases.values()].filter(WorkspaceCodec.touched).length;
  $('workspaceCount').textContent=count+' touched case(s) ready to save.';$('saveWorkspace').disabled=count===0;
  $('workspaceStatus').textContent='';
  $('workspaceDialog').showModal();
}
function saveWorkspace(){
  try{
    const text=WorkspaceCodec.encode(state.cases.values());
    download(text,'application/json','relay-workspace.json');
    $('workspaceStatus').textContent='Workspace downloaded locally. It contains fictional case data.';
  }catch(err){$('workspaceStatus').textContent=err.message;}
}
async function importWorkspace(){
  const input=$('workspaceFile');
  const file=input.files?.[0];if(!file)return;
  $('workspaceStatus').textContent='Reading local workspace…';
  try{
    if(file.size>WorkspaceCodec.MAX_BYTES)throw Error('Workspace file must be 500 KB or smaller.');
    const entries=WorkspaceCodec.decode(await file.text());
    if(!entries.length)throw Error('This workspace has no saved cases.');
    if(state.cases.size+entries.length>200)throw Error('Workspace limit: 200 total cases. Start a fresh session before importing more.');
    let first;
    for(const entry of entries){
      const id='HD-C'+String(state.nextCustom++).padStart(2,'0');
      const t={id,title:entry.title,text:entry.description,requester:'Imported ticket',team:'Imported',age:'Now',severity:entry.urgency,custom:true};
      const c=makeCase(t);c.notes=entry.notes;c.pendingReply=entry.draft;
      state.cases.set(id,c);if(!first)first=c;
    }
    $('search').value='';changeFilter('custom');choose(first);
    $('workspaceStatus').textContent=entries.length+' case(s) added. Reanalyze and review before exporting.';
    $('workspaceCount').textContent=[...state.cases.values()].filter(WorkspaceCodec.touched).length+' touched case(s) ready to save.';$('saveWorkspace').disabled=false;
  }catch(err){$('workspaceStatus').textContent=err.message;}
  finally{input.value='';}
}
function knowledge() {
  $('kbSearch').value='';renderKnowledge();$('kbDialog').showModal();$('kbSearch').focus();
}
async function refreshModels() {
  const target=current();
  state.modelStatus = 'Checking Ollama at localhost…'; $('refreshModels').disabled = true;
  if (current()) updateEngine(current());
  try {
    const response = await fetch('/api/models'); if (!response.ok) throw Error('Model list unavailable.');
    const data = await response.json(); state.models = data.models || [];
    state.modelStatus = data.available && state.models.length ? state.models.length + ' installed local model(s) available.'
      : data.available ? 'No installed local models. Pull a model in Ollama first.' : 'Ollama is not running. Offline fallback is available.';
    if (target?.mode === 'ollama' && state.models.length && !state.models.includes(target.model)) {
      const chosen=state.models.includes(data.default) ? data.default : state.models[0];
      target.model=chosen; invalidate(target);
    }
  } catch { state.models = []; state.modelStatus = 'Local model list unavailable.'; }
  finally { if (current()) updateEngine(current()); $('refreshModels').disabled = false; }
}
function renderEvaluation() {
  const data=state.evaluationData; $('evalCases').replaceChildren();
  if(!data)return;
  const rows=data.cases.filter(item=>!$('evalFailed').checked || !(item.top1&&item.decision_pass&&item.citations_valid));
  $('evalCount').textContent=rows.length+' of '+data.total+' cases';
  for(const item of rows){
    const pass=item.top1&&item.decision_pass&&item.citations_valid;
    const head=add(el('summary'),el('span','source-id',item.id),el('strong','',item.kind),tag(pass?'PASS':'CHECK',pass?'':'warn'));
    const info=add(el('div','info'),el('p','',item.text),el('p','','Expected '+item.expected+' / '+item.decision_expected),el('p','','Retrieved '+item.retrieved.join(', ')+' / '+item.decision_actual));
    $('evalCases').append(add(el('details','source'),head,info));
  }
  if(!rows.length)$('evalCases').append(el('p','quiet','No issues in this authored synthetic suite.'));
}
async function runEvaluation(){
  if(state.evaluating)return;state.evaluating=true;$('evalRerun').disabled=true;$('evalScope').textContent='Running synthetic scenarios…';$('evalMetrics').replaceChildren();$('evalCases').replaceChildren();$('evalCount').textContent='';
  try{
    const response=await fetch('/api/evaluation');if(!response.ok)throw Error('Evaluation unavailable');
    const data=await response.json();state.evaluationData=data;$('evalScope').textContent=data.scope;
    const names=[['top1','Top result'],['top3','Top three'],['decision_pass','Routing'],['citations_valid','Citations']];
    for(const [key,label] of names)$('evalMetrics').append(add(el('div','eval-stat'),el('span','label',label),el('strong','',data.metrics[key]+'/'+data.total)));
    renderEvaluation();
  }catch(err){state.evaluationData=null;$('evalScope').textContent=err.message;}finally{state.evaluating=false;$('evalRerun').disabled=false;}
}
async function evaluation() {
  $('evalFailed').checked=false;$('evalDialog').showModal();await runEvaluation();
}
async function init() {
  try {
    const [a, b] = await Promise.all([fetch('/api/tickets').then(r => r.json()), fetch('/api/kb').then(r => r.json())]);
    state.kb = b.articles; state.tickets = a.tickets;
    for (const t of state.tickets) state.cases.set(t.id, makeCase(t));
    $('kbCount').textContent = state.kb.length; choose(state.cases.values().next().value);
  } catch { showError('Could not load Relay. Start the local app with python launch.py.'); }
}
function toolsExpanded(expanded){$('toolsMenu').dataset.collapsed=String(!expanded);$('toolsToggle').setAttribute('aria-expanded',String(expanded));}
$('toolsToggle').addEventListener('click',()=>toolsExpanded($('toolsMenu').dataset.collapsed==='true'));
toolsExpanded(!compactLayout());
$('toolsMenu').addEventListener('click',e=>{if(compactLayout()&&(e.target.closest('button')||e.target.closest('a')))toolsExpanded(false);});
window.matchMedia?.('(max-width: 760px)').addEventListener?.('change',()=>toolsExpanded(!compactLayout()));
$('queueToggle').addEventListener('click', () => queueExpanded($('queueBody').dataset.collapsed === 'true'));
queueExpanded(!compactLayout());
$('search').addEventListener('input', queue);
$('filters').addEventListener('click', e => { const b = e.target.closest('button'); if (b) changeFilter(b.dataset.filter); });
$('newTicket').addEventListener('click', newTicket);
$('description').addEventListener('input', () => { updateCount(); inputChanged('description', $('description').value); });
$('title').addEventListener('input', () => inputChanged('title', $('title').value));
$('urgency').addEventListener('change', () => inputChanged('urgency', $('urgency').value));
$('mode').addEventListener('change', () => {
  const c = current(); if (!c) return; inputChanged('mode', $('mode').value); updateEngine(c); if (c.mode === 'ollama') refreshModels();
});
$('localModel').addEventListener('change', () => inputChanged('model', $('localModel').value));
$('refreshModels').addEventListener('click', refreshModels);
$('analyze').addEventListener('click', analyze);
$('cancelAnalysis').addEventListener('click',stopWaiting);
$('backToTicket').addEventListener('click',()=>{$('ticketHeading').focus({preventScroll:true});$('ticketHeading').scrollIntoView({block:'start'});});
$('workspaceButton').addEventListener('click',openWorkspace);
$('closeWorkspace').addEventListener('click',()=>$('workspaceDialog').close());
$('saveWorkspace').addEventListener('click',saveWorkspace);
$('importWorkspaceButton').addEventListener('click',()=>$('workspaceFile').click());
$('workspaceFile').addEventListener('change',importWorkspace);
$('kbButton').addEventListener('click', knowledge);
$('closeKb').addEventListener('click', () => $('kbDialog').close());
$('kbSearch').addEventListener('input',renderKnowledge);
$('evalButton').addEventListener('click', evaluation);
$('closeEval').addEventListener('click', () => $('evalDialog').close());
$('evalFailed').addEventListener('change',renderEvaluation);$('evalRerun').addEventListener('click',runEvaluation);
document.addEventListener?.('keydown', e => { if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); analyze(); } });
init();
