(() => {
  'use strict';
  const L = window.DeckLab, view = document.getElementById('view'), fmtBox = document.getElementById('fmt');
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const plural = (n, w) => `${n.toLocaleString('en-US')} ${w}${n === 1 ? '' : 's'}`;
  const API = 'https://db.ygoresources.com';
  const S = { cards: [], byId: new Map(), byName: new Map(), konami: new Map(), decks: [], events: [], fmt: 'TCG', question: '', deckText: '', picked: new Set() };
  try { const f = localStorage.getItem('decklab-format'); if (['TCG', 'OCG', 'Genesys'].includes(f)) S.fmt = f; } catch (_) {}
  fmtBox.value = S.fmt;

  const json = async url => { const r = await fetch(url); if (!r.ok) throw Error(`${r.status} from ${url}`); return r.json(); };
  let textJob; const texts = () => textJob ||= json('data/text.json').catch(e => { textJob = null; throw e; });
  const memo = new Map(), remote = path => { if (!memo.has(path)) memo.set(path, json(API + path).catch(e => { memo.delete(path); throw e; })); return memo.get(path); };

  /* ---- shared pieces ---- */
  const nameOf = id => S.byId.get(id)?.name ?? `Card #${id}`;
  const kind = t => /Spell/.test(t) ? 'spell' : /Trap/.test(t) ? 'trap' : /Link/.test(t) ? 'link' : /XYZ/.test(t) ? 'xyz' : /Synchro/.test(t) ? 'synchro' : /Fusion/.test(t) ? 'fusion' : /Ritual/.test(t) ? 'ritual' : /Normal/.test(t) ? 'normal' : /Monster/.test(t) ? 'effect' : 'other';
  const limit = c => S.fmt === 'TCG' ? c.tcg : S.fmt === 'OCG' ? c.ocg : null;
  const badge = (c, all) => {
    if (!c) return '';
    if (S.fmt === 'Genesys') return c.points == null ? (all ? 'Not in the Genesys pool' : '') : c.points || all ? `<span class="badge" title="${c.points} Genesys points">${c.points}</span>` : '';
    const n = limit(c); if (n == null) return all ? `Not in the ${S.fmt} pool` : ''; if (n === 3 && !all) return '';
    const t = ['Forbidden', 'Limited', 'Semi-Limited', 'Unlimited'][n];
    return `<span class="badge l${n}" title="${t}">${n}</span>`;
  };
  const typeLine = c => [c.attribute, c.race, c.type].filter(Boolean).join(' · ');
  const tile = (id, qty) => { const c = S.byId.get(id); return `<a class="tile t-${kind(c?.type || '')}" href="#card/${id}"><b>${esc(nameOf(id))}</b>${badge(c)}<small>${esc(c?.race || c?.type || '')}</small>${qty ? `<span class="qty">${qty}x</span>` : ''}</a>`; };
  const part = (title, m) => m.size ? `<h3 class="section">${title} <span class="dim">${L.size(m)}</span></h3><div class="grid">${[...m].map(([id, n]) => tile(id, n)).join('')}</div>` : '';
  const date = d => new Date(d + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  const event = d => S.events[d.event];
  const inFormat = () => S.decks.filter(d => event(d).format === S.fmt);
  const rank = p => p === 'Winner' || p === '1st Place' ? 1 : p === 'Runner-Up' ? 2 : +(String(p).match(/\d+/)?.[0] ?? 999);
  const deckRow = (d, main) => `<li><a href="#deck/${d.id}"><span><strong>${esc(main === 'type' ? d.archetype : event(d).name)}</strong><span class="dim">${main === 'type' ? plural(L.size(d.main), 'Main Deck card') : date(event(d).date)}</span></span><span>${esc(d.placement || '')}</span></a></li>`;
  const set = html => { view.innerHTML = html; };
  const $ = s => view.querySelector(s);
  const paged = (box, items, per, draw) => {
    let page = 0; const pages = Math.max(1, Math.ceil(items.length / per));
    const show = () => {
      box.innerHTML = draw(items.slice(page * per, page * per + per)) + (pages > 1 ? `<div class="pager"><button class="ghost" ${page ? '' : 'disabled'}>Previous</button><span class="dim">Page ${page + 1} of ${pages}</span><button class="ghost" ${page + 1 < pages ? '' : 'disabled'}>Next</button></div>` : '');
      const b = box.querySelectorAll('.pager button'); if (b.length) { b[0].onclick = () => { page--; show(); }; b[1].onclick = () => { page++; show(); }; }
    }; show();
  };

  /* ---- rulings: identify cards, then retrieve evidence (rulings_context_for_cards) ---- */
  const EXAMPLES = ['Can I chain Called by the Grave to Ash Blossom & Joyous Spring?', "Does Magician's Rod search a card that mentions Dark Magician?", 'If Macro Cosmos is on the field, can I activate Maxx "C" from my hand?'];
  let run = 0;
  function rulings() {
    set(`<h2>Look up a ruling</h2>
      <p class="lede">Ask about an interaction in plain English. Deck Lab works out which cards you mean, then pulls their text and any Q&amp;A records that cover them.</p>
      <form id="ask"><label class="dim" for="q">Your question</label><textarea id="q" rows="3" maxlength="600" placeholder="Can my opponent respond to…">${esc(S.question)}</textarea>
      <div class="row" style="margin-top:10px"><button class="btn">Find evidence</button></div></form>
      <div class="row" style="margin-top:14px">${EXAMPLES.map(e => `<button class="ghost" data-ex>${esc(e)}</button>`).join('')}</div>
      <div id="out" aria-live="polite"></div>`);
    $('#ask').onsubmit = e => { e.preventDefault(); ask($('#q').value); };
    view.querySelectorAll('[data-ex]').forEach(b => b.onclick = () => { $('#q').value = b.textContent; ask(b.textContent); });
    if (S.question) ask(S.question);
  }
  const LIMITS = `<div class="panel note"><h3>No verdict in the browser</h3><p>The desktop app passes this evidence to a language model running locally through Ollama, which writes the ruling. GitHub Pages can't run that model, so this version stops at the evidence. For a real event, ask a judge.</p></div>`;
  async function ask(question) {
    S.question = question.trim(); const token = ++run, out = $('#out');
    if (!S.question) { out.innerHTML = '<p class="err">Type a question first.</p>'; return; }
    S.index ||= L.indexCatalog(S.cards);
    const mentions = L.findMentions(S.question, S.index); let html = '', at = 0;
    mentions.forEach(m => { const one = m.candidates.length === 1; html += esc(S.question.slice(at, m.start)) + `<mark class="${one ? '' : 'amb'}">${esc(m.text)}</mark>`; at = m.end; });
    html += esc(S.question.slice(at));
    const cards = [...new Map(mentions.filter(m => m.candidates.length === 1).map(m => [m.candidates[0].id, m.candidates[0]])).values()];
    const unclear = mentions.map((m, i) => [m, i]).filter(([m]) => m.candidates.length > 1);
    out.innerHTML = `<div class="panel"><h3>${cards.length ? plural(cards.length, 'card') + ' identified' : 'No card identified yet'}</h3><p class="asked">${html}</p>
      ${unclear.map(([m, i]) => `<p style="margin:14px 0 8px">“${esc(m.text)}” matches ${plural(m.candidates.length, 'card')}. Which one?</p><div class="row">${m.candidates.slice(0, 10).map(c => `<button class="ghost" data-m="${i}" data-c="${c.id}">${esc(c.name)}</button>`).join('')}</div>${m.candidates.length > 10 ? '<p class="dim" style="margin-top:8px">Showing the first 10. Type more of the name to narrow it down.</p>' : ''}`).join('')}
      ${mentions.length ? '' : '<p class="dim" style="margin-top:8px">Use at least part of a card name.</p>'}</div><div id="ev"></div>`;
    out.querySelectorAll('[data-m]').forEach(b => b.onclick = () => {
      const m = mentions[b.dataset.m], q = S.question.slice(0, m.start) + nameOf(+b.dataset.c) + S.question.slice(m.end); $('#q').value = q; ask(q);
    });
    if (!cards.length) return;
    const ev = $('#ev'), live = () => token === run && ev.isConnected; ev.innerHTML = '<p class="dim" style="margin-top:16px">Retrieving evidence…</p>';
    const text = await texts().catch(() => null); if (!live()) return;
    ev.innerHTML = cards.map(c => `<div class="panel"><h3><a href="#card/${c.id}">${esc(c.name)}</a></h3><p class="dim" style="margin-bottom:8px">${esc(typeLine(c))}</p><p class="cardtext">${esc(text ? text[c.id] : 'Card text could not be loaded.')}</p></div>`).join('') + '<div class="panel" id="qas"><h3>Q&amp;A records</h3><p class="dim">Searching YGOResources…</p></div>' + LIMITS;
    const qas = $('#qas'), counts = new Map(); let failed = 0;
    await Promise.all(cards.map(async c => { if (!c.konami) return; try { for (const id of (await remote('/data/card/' + c.konami)).qaIndex || []) counts.set(id, (counts.get(id) || 0) + 1); } catch (_) { failed++; } }));
    if (!live()) return;
    // Shared records first; otherwise a small exploratory sample, as the desktop app does.
    const shared = [...counts].filter(x => x[1] > 1).sort((a, b) => b[1] - a[1] || a[0] - b[0]).map(x => x[0]);
    const ids = shared.length ? shared.slice(0, 10) : [...counts.keys()].sort((a, b) => a - b).slice(0, 6);
    const stop = new Set('what does will can from your their with being opponent opponents have field card effect'.split(' '));
    const terms = new Set(L.normalizeName(S.question).split(' ').filter(w => !stop.has(w)));
    const fill = s => s.replace(/<<(\d+)>>/g, (_, id) => S.konami.get(+id) || `card ${id}`).replace(/『/g, ' “').replace(/』/g, '” ').replace(/\n?~~~\n?/g, '\n').trim();
    const rows = (await Promise.all(ids.map(async id => {
      try { const q = (await remote('/data/qa/' + id)).qaData?.en; if (!q?.question || !q?.answer) return null;
        const r = { id, q: fill(q.question), a: fill(q.answer) }, words = new Set(L.normalizeName(r.q + ' ' + r.a).split(' '));
        return counts.get(id) > 1 || [...terms].filter(w => words.has(w)).length >= 2 ? r : null;
      } catch (_) { failed++; return null; }
    }))).filter(Boolean);
    if (!live()) return;
    const body = rows.length
      ? `<p class="dim" style="margin-bottom:14px">${shared.length ? `${plural(shared.length, 'record')} mention${shared.length === 1 ? 's' : ''} more than one of these cards.` : `No record links these cards together, so this is a small sample of ${plural(counts.size, 'record')}.`} They may not answer your exact question.</p>` + rows.map(r => `<div class="qa"><p class="q">${esc(r.q)}</p><p class="a">${esc(r.a)}</p><p style="margin-top:8px"><a class="dim" href="${API}/qa/${r.id}">Q&amp;A ${r.id} on YGOResources</a></p></div>`).join('')
      : failed ? '' : '<p class="dim">No matching English record found. That doesn\'t mean no ruling exists.</p>';
    qas.innerHTML = '<h3>Q&amp;A records</h3>' + body + (failed ? '<p class="err">Some YGOResources requests failed, so this may be incomplete. Try again in a moment.</p>' : '');
  }

  /* ---- deck types ---- */
  const groupTypes = ds => { const g = new Map(); ds.forEach(d => { if (!g.has(d.archetype)) g.set(d.archetype, []); g.get(d.archetype).push(d); }); return [...g].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0])); };
  function types() {
    const all = inFormat(), latest = all.reduce((m, d) => event(d).date > m ? event(d).date : m, ''), since = latest && new Date(new Date(latest + 'T12:00:00Z') - 30 * 864e5).toISOString().slice(0, 10);
    const groups = groupTypes(all.filter(d => event(d).date >= since));
    set(`<h2>${S.fmt} deck types</h2><p class="lede">${latest ? `Tournament lists from ${date(since)} to ${date(latest)}, grouped by deck type.` : 'No lists for this format.'}</p>
      <div class="row"><input type="search" id="s" placeholder="Filter deck types" aria-label="Filter deck types"></div><div class="types" id="g" style="margin-top:16px"></div>`);
    const draw = () => { const q = L.normalizeName($('#s').value), f = groups.filter(g => L.normalizeName(g[0]).includes(q));
      $('#g').innerHTML = f.map(([a, ds]) => `<a class="type" href="#type/${encodeURIComponent(a)}"><strong>${esc(a)}</strong><span class="n">${plural(ds.length, 'list')}</span><span class="dim">Best finish: ${esc(ds.reduce((m, d) => rank(d.placement) < rank(m.placement) ? d : m).placement || 'not recorded')}</span></a>`).join('') || '<p class="dim">No deck type matches.</p>'; };
    $('#s').oninput = draw; draw();
  }
  const capOf = id => { const c = S.byId.get(id); if (S.fmt === 'Genesys') return !c || c.points == null || /Link|Pendulum|Token/.test(c.type) ? 0 : 3; return (c && limit(c)) ?? 3; };
  function type(name) {
    const ds = inFormat().filter(d => d.archetype === name).sort((a, b) => event(b).date.localeCompare(event(a).date) || rank(a.placement) - rank(b.placement));
    if (!ds.length) return set(`<h2>${esc(name)}</h2><p class="lede">No ${S.fmt} lists for this deck type. <a href="#types">See all deck types</a></p>`);
    const s = L.sampleDeck(ds, capOf, nameOf);
    set(`<p><a href="#types">All deck types</a></p><h2>${esc(name)}</h2><p class="lede">${plural(ds.length, `${S.fmt} list`)}.</p>
      ${s ? `<div class="panel"><h3>Typical list</h3><p class="dim">Built from the most common cards and copy counts in ${plural(s.lists, 'complete list')}. It's an average, not a tested deck.</p>${part('Main Deck', s.main)}${part('Extra Deck', s.extra)}</div>` : ''}
      <div class="panel"><h3>Tournament lists</h3><div id="l"></div></div>`);
    paged($('#l'), ds, 12, x => `<ul class="list">${x.map(d => deckRow(d)).join('')}</ul>`);
  }
  const ydk = d => `#main\n${[...d.main].flatMap(([i, n]) => Array(n).fill(i)).join('\n')}\n#extra\n${[...d.extra].flatMap(([i, n]) => Array(n).fill(i)).join('\n')}\n!side\n${[...d.side].flatMap(([i, n]) => Array(n).fill(i)).join('\n')}\n`;
  function deck(id) {
    const d = S.decks.find(x => x.id === +id); if (!d) return set('<h2>Deck not found</h2><p class="lede"><a href="#types">See all deck types</a></p>');
    const e = event(d);
    set(`<p><a href="#type/${encodeURIComponent(d.archetype)}">${esc(d.archetype)} lists</a></p><h2>${esc(d.archetype)}</h2><p class="lede">${esc(d.placement || 'Placement not recorded')} at ${esc(e.name)}, ${date(e.date)} (${e.format})</p>
      <div class="row"><button class="btn" id="an">Check this deck</button>${d.url ? `<a class="ghost" style="text-decoration:none" href="${esc(d.url)}">View on YGOPRODeck</a>` : ''}</div>${part('Main Deck', d.main)}${part('Extra Deck', d.extra)}${part('Side Deck', d.side)}`);
    $('#an').onclick = () => { S.deckText = ydk(d); S.picked.clear(); location.hash = 'analyze'; };
  }

  /* ---- cards ---- */
  function cards() {
    const pop = new Map(); inFormat().forEach(d => { for (const id of new Set([...d.main.keys(), ...d.extra.keys(), ...d.side.keys()])) pop.set(id, (pop.get(id) || 0) + 1); });
    const popular = [...pop].sort((a, b) => b[1] - a[1] || a[0] - b[0]);
    set(`<h2>Card search</h2><div class="row" style="margin:12px 0 6px"><input type="search" id="s" placeholder="Card name" aria-label="Card name"></div><p class="dim" id="n" role="status"></p><div class="grid" id="g" style="margin-top:12px"></div>`);
    const draw = () => {
      const q = L.normalizeName($('#s').value); let ids;
      if (!q) { ids = popular.slice(0, 32).map(x => x[0]); $('#n').textContent = `Most played in ${S.fmt} tournament lists`; }
      else { const f = S.cards.filter(c => c.norm.includes(q)).sort((a, b) => b.norm.startsWith(q) - a.norm.startsWith(q) || (pop.get(b.id) || 0) - (pop.get(a.id) || 0) || a.name.localeCompare(b.name)); ids = f.slice(0, 60).map(c => c.id); $('#n').textContent = f.length > 60 ? `Showing 60 of ${f.length.toLocaleString('en-US')} cards` : plural(f.length, 'card'); }
      $('#g').innerHTML = ids.map(i => tile(i)).join('');
    }; $('#s').oninput = draw; draw();
  }
  async function card(id) {
    const c = S.byId.get(+id); if (!c) return set('<h2>Card not found</h2><p class="lede"><a href="#cards">Search for a card</a></p>');
    const monster = /Monster/.test(c.type), lv = /Link/.test(c.type) ? 'Link' : /XYZ/.test(c.type) ? 'Rank' : 'Level', stat = v => v == null || v < 0 ? '?' : v;
    const seen = groupTypes(inFormat().filter(d => d.main.has(c.id) || d.extra.has(c.id) || d.side.has(c.id)));
    set(`<p><a href="#cards">Card search</a></p><div class="detail"><img src="https://images.ygoprodeck.com/images/cards/${c.id}.jpg" alt="${esc(c.name)} card" width="421" height="614" style="height:auto"><div><h2>${esc(c.name)}</h2><p class="dim">${esc(typeLine(c))}${monster && c.level != null ? ` · ${lv} ${c.level}` : ''}</p>${monster ? `<p style="margin-top:6px">ATK ${stat(c.atk)}${lv === 'Link' ? '' : ` / DEF ${stat(c.def)}`}</p>` : ''}
      <p style="margin:12px 0">${S.fmt}: ${S.fmt === 'Genesys' ? (c.points == null ? 'not in the pool' : plural(c.points, 'point')) : limit(c) == null ? 'not in the pool' : ['Forbidden', 'Limited (1 copy)', 'Semi-Limited (2 copies)', 'Unlimited (3 copies)'][limit(c)]}</p>
      <p class="cardtext" id="t">Loading card text…</p>
      <h3 class="section">Played in</h3>${seen.length ? `<div class="row">${seen.slice(0, 8).map(([a, x]) => `<a class="ghost" style="text-decoration:none" href="#type/${encodeURIComponent(a)}">${esc(a)} (${x.length})</a>`).join('')}</div>` : `<p class="dim">No ${S.fmt} tournament list in this data uses it.</p>`}</div></div>`);
    $('.detail img').onerror = e => e.target.remove();
    const t = $('#t'); try { t.textContent = (await texts())[c.id] || 'No card text recorded.'; } catch (_) { t.textContent = 'Card text could not be loaded.'; }
  }

  /* ---- tournaments ---- */
  function events() {
    const by = new Map(); inFormat().forEach(d => { if (!by.has(d.event)) by.set(d.event, []); by.get(d.event).push(d); });
    const list = [...by].sort((a, b) => a[0] - b[0]);
    set(`<h2>${S.fmt} tournaments</h2><p class="lede">${plural(list.length, 'event')} with published deck lists.</p><div class="row"><input type="search" id="s" placeholder="Event name" aria-label="Event name"></div><div class="panel" id="l"></div>`);
    const draw = () => { const q = L.normalizeName($('#s').value), f = list.filter(([i]) => L.normalizeName(S.events[i].name).includes(q));
      paged($('#l'), f, 15, x => x.length ? `<ul class="list">${x.map(([i, ds]) => `<li><a href="#event/${i}"><span><strong>${esc(S.events[i].name)}</strong><span class="dim">${date(S.events[i].date)}</span></span><span class="dim">${plural(ds.length, 'list')}</span></a></li>`).join('')}</ul>` : '<p class="dim">No event matches.</p>'); };
    $('#s').oninput = draw; draw();
  }
  function eventPage(i) {
    const e = S.events[+i], ds = S.decks.filter(d => d.event === +i).sort((a, b) => rank(a.placement) - rank(b.placement)); if (!e) return events();
    set(`<p><a href="#events">All tournaments</a></p><h2>${esc(e.name)}</h2><p class="lede">${date(e.date)} (${e.format})</p><div class="panel"><ul class="list">${ds.map(d => deckRow(d, 'type')).join('')}</ul></div>`);
  }

  /* ---- deck check ---- */
  function analyze() {
    set(`<h2>Check a deck</h2><p class="lede">Paste a YDK file or a list with card names. You'll see format problems, the closest tournament decks and your odds of opening the cards you need. Nothing you paste leaves your browser.</p>
      <form id="f"><label class="dim" for="d">Deck list</label><textarea id="d" rows="8" spellcheck="false" placeholder="Main Deck&#10;3 Ash Blossom &amp; Joyous Spring&#10;…">${esc(S.deckText)}</textarea><div class="row" style="margin-top:10px"><button class="btn">Check deck</button><button type="button" class="ghost" id="sample">Use a recent tournament list</button></div></form><div id="out" aria-live="polite"></div>`);
    $('#f').onsubmit = e => { e.preventDefault(); S.picked.clear(); S.deckText = $('#d').value; check(); };
    $('#sample').onclick = () => { const ds = inFormat().filter(d => L.size(d.main) >= 40).sort((a, b) => event(b).date.localeCompare(event(a).date) || rank(a.placement) - rank(b.placement)); if (!ds.length) return; S.picked.clear(); S.deckText = $('#d').value = ydk(ds[0]); check(); };
    if (S.deckText) check();
  }
  function check() {
    const out = $('#out'); let d; try { d = L.parseDeck(S.deckText, S.byId, S.byName); } catch (e) { out.innerHTML = `<p class="err">${esc(e.message)}</p>`; return; }
    const n = { main: L.size(d.main), extra: L.size(d.extra), side: L.size(d.side) }, total = new Map(); ['main', 'extra', 'side'].forEach(s => d[s].forEach((q, id) => total.set(id, (total.get(id) || 0) + q)));
    const bad = []; if (n.main < 40 || n.main > 60) bad.push(`Main Deck has ${n.main} cards. It needs 40 to 60.`); if (n.extra > 15) bad.push(`Extra Deck has ${n.extra} cards. The most allowed is 15.`); if (n.side > 15) bad.push(`Side Deck has ${n.side} cards. The most allowed is 15.`);
    let points = 0; total.forEach((q, id) => { const c = S.byId.get(id); if (S.fmt === 'Genesys') { if (c.points == null || /Link|Pendulum/.test(c.type)) bad.push(`${c.name} isn't in the Genesys pool.`); else points += c.points * q; } else { const m = limit(c); if (m == null) bad.push(`${c.name} isn't in the ${S.fmt} pool.`); else if (q > m) bad.push(`${c.name}: ${q} in the deck, ${m} allowed.`); } });
    const pool = inFormat().filter(x => x.main.size), near = L.matchArchetypes(d, pool).slice(0, 3), peers = near.length ? pool.filter(x => x.archetype === near[0].archetype) : [];
    const stats = new Map(L.sectionStats(peers, 'main', nameOf).map(s => [s.id, s]));
    out.innerHTML = `<div class="panel"><h3>${bad.length ? plural(bad.length, 'problem') + ` for ${S.fmt}` : `No ${S.fmt} problems found`}</h3><p class="dim">${n.main} Main, ${n.extra} Extra, ${n.side} Side${S.fmt === 'Genesys' ? `, ${plural(points, 'Genesys point')} (check your event's cap)` : ''}</p>${bad.length ? `<ul style="padding-left:20px;margin-top:8px">${bad.map(b => `<li>${esc(b)}</li>`).join('')}</ul>` : ''}</div>
      ${near.length ? `<div class="panel"><h3>Closest tournament decks</h3><ul class="list">${near.map(m => `<li><a href="#type/${encodeURIComponent(m.archetype)}"><span><strong>${esc(m.archetype)}</strong><span class="dim">${plural(m.lists, 'list')}</span></span><span>${Math.round(m.score * 100)}% overlap</span></a></li>`).join('')}</ul></div>` : ''}
      <div class="panel"><h3>Opening odds</h3><p class="dim">Tick the cards you'd be happy to open. The odds are for drawing at least one of them.</p><div class="odds" id="odds"></div>
      <div class="scroll"><table><thead><tr><th>Main Deck card</th><th>Copies</th>${peers.length ? `<th>Average in ${esc(near[0].archetype)}</th><th>Lists using it</th>` : ''}</tr></thead><tbody>${[...d.main].map(([id, q]) => `<tr><td><label><input type="checkbox" value="${id}" ${S.picked.has(id) ? 'checked' : ''}>${esc(nameOf(id))}</label></td><td>${q}</td>${peers.length ? `<td>${(stats.get(id)?.average || 0).toFixed(1)}</td><td>${Math.round((stats.get(id)?.usage || 0) * 100)}%</td>` : ''}</tr>`).join('')}</tbody></table></div></div>`;
    const odds = () => { const k = [...S.picked].reduce((a, id) => a + (d.main.get(id) || 0), 0), p = h => n.main >= h ? (L.openingProbability(n.main, k, h) * 100).toFixed(1) + '%' : 'n/a'; $('#odds').innerHTML = `<div><b>${p(5)}</b><span class="dim">going first, 5 cards</span></div><div><b>${p(6)}</b><span class="dim">going second, 6 cards</span></div><div><b>${k}</b><span class="dim">copies ticked</span></div>`; };
    out.querySelectorAll('input[type=checkbox]').forEach(b => b.onchange = () => { b.checked ? S.picked.add(+b.value) : S.picked.delete(+b.value); odds(); }); odds();
  }

  /* ---- routing ---- */
  const routes = { rulings, types, type, deck, cards, card, events, event: eventPage, analyze }, parent = { type: 'types', deck: 'types', card: 'cards', event: 'events' };
  function route(moved) {
    const [r, ...rest] = location.hash.slice(1).split('/'), name = Object.hasOwn(routes, r) ? r : 'rulings'; run++;
    document.querySelectorAll('nav a').forEach(a => { if (a.hash === '#' + (parent[name] || name)) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
    let arg = rest.join('/'); try { arg = decodeURIComponent(arg); } catch (_) {}
    routes[name](arg); if (moved) { scrollTo(0, 0); view.focus({ preventScroll: true }); }
  }
  fmtBox.onchange = () => { S.fmt = fmtBox.value; try { localStorage.setItem('decklab-format', S.fmt); } catch (_) {} if (S.cards.length) route(); };

  (async () => {
    try {
      const [c, k] = await Promise.all([json('data/cards.json'), json('data/decks.json')]);
      S.cards = c.cards.map(([id, name, type, race, attribute, level, atk, def, archetype, konami, tcg, ocg, points]) => ({ id, name, type, race, attribute, level, atk, def, archetype, konami, tcg, ocg, points, norm: L.normalizeName(name) }));
      for (const x of S.cards) { S.byId.set(x.id, x); if (!S.byName.has(x.norm)) S.byName.set(x.norm, []); S.byName.get(x.norm).push(x); if (x.konami) S.konami.set(x.konami, x.name); }
      for (const [a, id] of Object.entries(c.aliases)) S.byId.set(+a, S.byId.get(id));
      const map = a => { const m = new Map(); for (let i = 0; i < a.length; i += 2) m.set(a[i], a[i + 1]); return m; };
      S.events = k.events.map(([name, date, format]) => ({ name, date, format }));
      S.decks = k.decks.map(([id, event, archetype, placement, url, m, e, s]) => ({ id, event, archetype, placement, url, main: map(m), extra: map(e), side: map(s) }));
      document.getElementById('snap').textContent = `Browser edition. ${S.cards.length.toLocaleString('en-US')} cards and ${S.decks.length.toLocaleString('en-US')} tournament lists, saved ${date(k.snapshot)}. It doesn't update on its own, so check current ban lists before an event.`;
      addEventListener('hashchange', () => route(true)); route();
    } catch (e) { console.error(e); set('<h2>Deck Lab couldn\'t load</h2><p class="lede">The card data didn\'t download. Check your connection and reload the page.</p>'); }
  })();
})();
