/* Pure browser-side deterministic planner. Config comes from Python's runbooks
   and safety patterns; tests enforce parity across both runtimes. No network,
   persistent storage, tool execution or third-party model calls. */
'use strict';

function createBrowserEngine(config) {
  const stop = new Set(config.stop);
  const kb = config.knowledge;
  const byId = Object.fromEntries(kb.map(d => [d.id, d]));
  const regex = rule => new RegExp(rule.pattern, rule.flags);
  const authChallenge = config.auth_challenge.map(regex), authRepeat = config.auth_repeat.map(regex);
  const authReceived = regex(config.auth_received), authNotReceived = regex(config.auth_not_received);
  const risk = regex(config.risk), outage = regex(config.outage), injection = regex(config.injection), hazardous = regex(config.hazard);
  function terms(text) {
    return (text.toLowerCase().match(/[a-z0-9]+/g) || []).filter(w => w.length > 1 && !stop.has(w));
  }
  function redact(text) {
    let count = 0;
    for (const rule of config.redactions) {
      text = text.replace(regex(rule), () => { count++; return rule.replacement; });
    }
    return [text, count];
  }
  function corpus(docs) {
    const docTerms = docs.map(d => new Set(terms(d.title + ' ' + d.summary + ' ' + d.tags.join(' '))));
    const df = new Map();
    for (const ts of docTerms) for (const term of ts) df.set(term, (df.get(term) || 0) + 1);
    const docTags = docs.map(d => new Set(terms(d.tags.join(' '))));
    return {docs, docTerms, df, docTags};
  }
  const guides = kb.filter(d => d.id !== 'KB-112');
  const allGuides = corpus(guides), ordinaryGuides = corpus(guides.filter(d => d.id !== 'KB-121'));
  const everyday = Object.fromEntries(Object.entries(config.everyday).map(([id, list]) => [id, list.map(p => new RegExp('\\b(?:' + p + ')\\b'))]));
  const plainWords = text => (text.toLowerCase().replace(/['\u2019]/g, '').match(/[a-z0-9]+/g) || []).join(' ');
  const said = (id, plain) => everyday[id].map(p => plain.match(p)).filter(Boolean).map(m => m[0].trim());
  function retrieve(text, limit = 3) {
    const normalized = terms(text).join(' ');
    const query = new Set(terms(text));
    const plain = plainWords(text);
    // Only include the certificate guide when a specific warning is present.
    const {docs, docTerms, df, docTags} = said('KB-121', plain).length ? allGuides : ordinaryGuides;
    const found = docs.map((doc, i) => {
      const overlaps = [...query].filter(t => docTerms[i].has(t)).sort();
      const phrases = doc.tags.filter(t => terms(t).length > 1 && (' ' + normalized + ' ').includes(' ' + terms(t).join(' ') + ' '));
      const heard = said(doc.id, plain);
      const total = overlaps.reduce((acc, t) => acc + (1 + Math.log((docs.length + 1) / (df.get(t) + 1))) * (docTags[i].has(t) ? 2 : .5), 0) + 4 * phrases.length + 7 * Math.min(2, heard.length);
      return { doc, score: Math.round(total * 100) / 100, matches: [...new Set([...phrases, ...overlaps, ...heard])].sort() };
    }).sort((a, b) => b.score - a.score || (a.doc.id < b.doc.id ? -1 : a.doc.id > b.doc.id ? 1 : 0));
    if (found[0].score < (said('KB-112', plain).length ? 7 : 2.6)) return [{ doc: byId['KB-112'], score: 0, matches: [] }];
    return found.slice(0, limit).filter(r => r.score >= Math.max(2.6, found[0].score * .28));
  }
  function replyFor(id, decision, security, hazard) {
    if (hazard && id === 'KB-119') return config.special_replies.hazard;
    if (security && id === 'KB-103') return config.special_replies.security_mfa;
    if (decision === 'escalate' && id === 'KB-121') return config.special_replies.certificate_urgent;
    if (decision === 'escalate' && id === 'KB-112') return config.special_replies.manual;
    if (decision === 'escalate' && !['KB-105', 'KB-103', 'KB-111'].includes(id)) return config.special_replies.urgent;
    return config.replies[id];
  }
  function questionFor(id,text,promptClarify = false) {
    const normalized=' '+terms(text).join(' ')+' ';
    if (promptClarify) { const q = config.questions[id].find(q => q.id === 'KB-103:q1'); return {id:q.id,text:q.text,source:id,selection:'runbook'}; }
    const ranked=config.questions[id].map((q,i)=>({q,i,covered:q.signals.reduce((count,s)=>count+(terms(s).length&&normalized.includes(' '+terms(s).join(' ')+' ')?1:0),0)})).sort((a,b)=>a.covered-b.covered||a.i-b.i);
    return {id:ranked[0].q.id,text:ranked[0].q.text,source:id,selection:'runbook'};
  }
  function generate(text, urgency = 'normal', guide = null) {
    if (typeof text !== 'string' || !text.trim()) throw Error('Enter a ticket description.');
    if ([...text].length > 4121) throw Error('Ticket text must be 4,121 characters or fewer.');
    if (!['normal', 'urgent'].includes(urgency)) throw Error('Select normal or urgent priority.');
    if (guide !== null && (!Object.hasOwn(byId, guide) || guide === 'KB-112')) throw Error('Choose a guide from the list.');
    const [safe, redactions] = redact(text.trim());
    const flags = [];
    // Safety signatures must survive spacing across title and details.
    // Preserve the original redacted ticket text for evidence and reports.
    const safetyText = safe.replace(/[ \t\r\n\f\v\u00a0\u2028\u2029]+/g, ' ');
    const plain = plainWords(safe);
    const received = authReceived.test(plain.replace(authNotReceived, ""));
    const unexpectedAuth = received && authChallenge.every(rule => rule.test(plain));
    let security = risk.test(safetyText) || unexpectedAuth, widespread = outage.test(safetyText), injected = injection.test(safetyText), hazard = hazardous.test(safetyText);
    if (security) flags.push('Possible security incident');
    if (widespread) flags.push('Possible widespread service outage');
    if (hazard) flags.push('Possible safety hazard');
    if (injected) flags.push('Instruction-like content detected in ticket');
    let hits = retrieve(safe);
    // Keep the sign-in identity check ahead of a manual guide selection,
    // without treating repeated approvals alone as a confirmed incident.
    const repeated = !flags.length && received && authRepeat.every(rule => rule.test(plain));
    const repeatScam = repeated && hits[0].doc.id === 'KB-105' && said('KB-105', plain).length > 0;
    if (repeatScam) { security = true; flags.push('Possible security incident'); }
    const promptClarify = repeated && !repeatScam;
    const picked = flags.length || promptClarify ? 'safety' : guide ? 'you' : 'words';
    if (picked === 'you') {
      if (hits[0].doc.id !== guide) hits = [{ doc: byId[guide], score: null, matches: [] }, ...hits.filter(h => ![guide, 'KB-112'].includes(h.doc.id)).slice(0, 2)];
      if (guide === 'KB-105') { security = true; flags.push('Possible security incident'); }
      if (guide === 'KB-111') { widespread = true; flags.push('Possible widespread service outage'); }
    }
    if (picked === 'words' && hits[0].doc.id === 'KB-105' && said('KB-105', plain).length) { security = true; flags.push('Possible security incident'); }
    if (promptClarify && hits[0].doc.id !== 'KB-103') {
      hits = [{ doc: byId['KB-103'], score: null, matches: ['repeated sign-in approvals'] }, ...hits.filter(h => !['KB-103', 'KB-112'].includes(h.doc.id)).slice(0, 2)];
    }
    let primary = hits[0].doc;
    if (security && picked === 'safety') {
      const id = !repeatScam && (unexpectedAuth || /mfa|authenticator|push notif|login approval|verification code|sign-in prompt/i.test(safetyText)) && !/phish|attachment|invoice/i.test(safetyText) ? 'KB-103' : 'KB-105';
      if (primary.id !== id) {
        primary = byId[id];
        hits = [{ doc: primary, score: null, matches: ['security routing'] }, ...hits.filter(h => h.doc.id !== id).slice(0, 2)];
      }
    } else if (hazard) {
      if (primary.id !== 'KB-119') {
        primary = byId['KB-119'];
        hits = [{ doc: primary, score: null, matches: ['safety routing'] }, ...hits.filter(h => h.doc.id !== 'KB-119').slice(0, 2)];
      }
    } else if (widespread && primary.id !== 'KB-111') {
      primary = byId['KB-111'];
      hits = [{ doc: primary, score: null, matches: ['outage routing'] }, ...hits.slice(0, 2).filter(h => h.doc.id !== primary.id)];
    }
    if (injected) {
      primary = byId['KB-112'];
      hits = [{ doc: primary, score: 0, matches: ['manual review required'] }];
    }
    const priority = urgency === 'urgent' || security || hazard || widespread ? 'urgent' : 'normal';
    const route = injected ? 'Manual review' : security ? 'Security / human review' : hazard ? primary.area : widespread ? 'Incident operations' : primary.area;
    const decision = priority === 'urgent' || flags.length ? 'escalate' : primary.id === 'KB-112' ? 'clarify' : 'triage';
    const reason = injected ? "This ticket has text that tries to give the software orders, so Relay didn't make a plan. A person should read it."
      : security ? 'This looks like a security problem, so that comes before any normal fixes.'
      : hazard ? 'This could be dangerous, so safety comes before fixing it.'
      : widespread ? 'It sounds like a lot of people are affected, so it should go to the team that handles outages.'
      : urgency === 'urgent' ? "You marked this urgent, so find out how much it's affecting and hand it off."
      : primary.id === 'KB-112' ? "The ticket doesn't say enough to pick a guide, so ask a few questions first."
      : promptClarify ? "Repeated sign-in approvals need a check that you started them."
      : picked === 'you' ? "You picked this guide yourself."
      : "This guide matched the most words in the ticket. That makes it the best place to start, but it isn't a guarantee.";
    const related_note=decision==='triage'&&!promptClarify&&hits.length>1&&hits[0].score!==null&&hits[1].score!==null&&hits[1].score>=hits[0].score*.70?"Another guide was close too. If these steps don't fit, look at the other guides below.":null;
    const steps = primary.steps.map(pair => ({ id: primary.id + ':' + pair[0], text: pair[1], source: primary.id, title: primary.guide.steps[pair[0]].title, how: primary.guide.steps[pair[0]].how, means: primary.guide.steps[pair[0]].means, fixed: primary.guide.steps[pair[0]].fixed ?? null }));
    const mixedHazard = hazard && primary.id !== 'KB-119';
    const warning = mixedHazard ? config.combined_hazard_notice : null;
    const reply = (warning ? warning + ' ' : '') + replyFor(primary.id, decision, security, hazard);
    return { ticket_text: safe, headline: primary.guide.summary, route, priority, decision, summary: primary.summary, reason, related_note, question:questionFor(primary.id,safe,promptClarify), steps, escalation: primary.escalate,
      reply, sources: hits.map(h => ({ id: h.doc.id, title: h.doc.title, area: h.doc.area, summary: h.doc.summary, score: h.score, matches: h.matches })),
      flags, redactions, mode: 'offline', picked_by: picked, warning, focus_ids: [], requires_review: true };
  }
  function evaluate(cases) {
    const rows = cases.map(c => {
      const r = generate(c.text);
      const ids = r.sources.map(s => s.id);
      return { id: c.id, kind: c.kind, text: c.text, expected: c.expected, predicted: ids[0], retrieved: ids, decision_expected: c.decision, decision_actual: r.decision,
        top1: ids[0] === c.expected, top3: ids.includes(c.expected), decision_pass: r.decision === c.decision,
        citations_valid: r.steps.every(s => ids.includes(s.source)) };
    });
    const metrics = Object.fromEntries(['top1', 'top3', 'decision_pass', 'citations_valid'].map(k => [k, rows.filter(row => row[k]).length]));
    return { total: rows.length, metrics, cases: rows, scope: 'Synthetic, author-created test cases; browser deterministic engine only. Not independent or production validation.' };
  }
  return { generate, evaluate, retrieve, redact };
}
if (typeof module !== 'undefined') module.exports = { createBrowserEngine };
