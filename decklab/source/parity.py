"""Compare engine.js with the original Deck Lab Python modules on the same data.

    python parity.py /path/to/YugiohAI        (needs the app's requirements and Node)
"""
import json
import pathlib
import random
import re
import sqlite3
import subprocess
import sys

project, here = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(project))
import deck_lab as lab  # noqa: E402
from ruling_entities import resolve_card_mentions  # noqa: E402

rng = random.Random(7)
data = json.loads((here.parent / 'data/cards.json').read_text(encoding='utf-8'))
corpus = json.loads((here.parent / 'data/decks.json').read_text(encoding='utf-8'))
catalog = [(str(c[0]), c[1]) for c in data['cards']]
names = [n for _, n in catalog]

questions = [c['question'] for c in json.loads(
    (project / 'tests/fixtures/ruling_cases.json').read_text(encoding='utf-8'))['cases'] if c.get('question')]


def mangle(name):
    words = name.split()
    choice = rng.randrange(5)
    if choice == 1:
        return name.lower()
    if choice == 2 and len(words) > 2:
        return ' '.join(words[:2])
    if choice == 3 and len(words) > 1:
        return ''.join(w[0] for w in words).upper()
    if choice == 4:
        i = rng.randrange(len(words))
        if len(words[i]) > 4:
            words[i] = words[i][:-2] + words[i][-1]
        return ' '.join(words)
    return name


for _ in range(300):
    a, b = rng.sample(names, 2)
    questions.append(rng.choice([
        'If I activate {}, can my opponent chain {}?', 'Does {} stop the effect of {}?',
        'My opponent controls {} and I summon "{}". What happens?']).format(mangle(a), mangle(b)))

decks = lab.load_corpus(project / 'data/yugioh.db', [d[0] for d in corpus['decks']])
groups = {}
for d in decks:
    if d['format'] == 'TCG':
        groups.setdefault(d['archetype'], []).append(d)
tcg = json.loads((project / 'data/format_tcg.json').read_text(encoding='utf-8'))['cards']
restrictions = {int(k): v for k, v in tcg.items()}
archetypes = sorted(groups, key=lambda a: (-len(groups[a]), a))[:60]


def sample(a):
    s = lab.sample_deck(groups[a], restrictions, 'TCG')
    return {sec: {str(c['card_id']): c['quantity'] for c in s['cards'] if c['section'] == sec} for sec in ('main', 'extra')}


probe = [d['id'] for d in rng.sample(decks, 40)]
by_id = {d['id']: d for d in decks}
odds = [(n, k, h) for n in (40, 47, 60) for k in range(0, 22) for h in (5, 6)]
expected = {
    'mentions': [[[m.start, m.end, sorted(c.card_id for c in m.candidates), m.confidence]
                  for m in resolve_card_mentions(q, catalog)] for q in questions],
    'samples': [sample(a) for a in archetypes],
    'matches': [[[r['archetype'], round(r['score'], 9)] for r in lab.match_archetypes(by_id[i]['cards'], decks)[:5]] for i in probe],
    'odds': [round(lab.opening_probability(*o), 9) for o in odds],
}
script = r"""
const fs=require('fs'),L=require(process.argv[1]+'/engine.js'),D=f=>JSON.parse(fs.readFileSync(process.argv[1]+'/data/'+f));
const I=JSON.parse(fs.readFileSync(0)),C=D('cards.json').cards,K=D('decks.json'),r=x=>+x.toFixed(9);
const byId=new Map(C.map(c=>[c[0],c])),ix=L.indexCatalog(C.map(c=>({id:c[0],name:c[1]})));
const M=a=>{const m=new Map();for(let i=0;i<a.length;i+=2)m.set(a[i],a[i+1]);return m};
const decks=K.decks.map(d=>({id:d[0],format:K.events[d[1]][2],archetype:d[2],main:M(d[5]),extra:M(d[6]),side:M(d[7])}));
const find=new Map(decks.map(d=>[d.id,d])),o=m=>Object.fromEntries(m);
const cap=id=>byId.get(id)?.[10]??3,nm=id=>byId.get(id)?.[1]??'Card #'+id;
console.log(JSON.stringify({
 mentions:I.questions.map(q=>L.findMentions(q,ix).map(m=>[m.start,m.end,m.candidates.map(c=>String(c.id)).sort(),m.score])),
 samples:I.archetypes.map(a=>{const s=L.sampleDeck(decks.filter(d=>d.format==='TCG'&&d.archetype===a),cap,nm);return s?{main:o(s.main),extra:o(s.extra)}:{main:{},extra:{}}}),
 matches:I.probe.map(i=>L.matchArchetypes(find.get(i),decks).slice(0,5).map(x=>[x.archetype,r(x.score)])),
 odds:I.odds.map(x=>r(L.openingProbability(...x)))}));
"""
run = subprocess.run(['node', '-e', script, str(here.parent)], text=True, capture_output=True,
                     input=json.dumps({'questions': questions, 'archetypes': archetypes, 'probe': probe, 'odds': odds}))
if run.returncode:
    sys.exit(run.stderr)
actual, failed = json.loads(run.stdout), 0


def same(a, b):
    if isinstance(a, float) or isinstance(b, float):
        return abs(a - b) < 1e-7
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(map(same, a, b))
    return a == b


labels = {'mentions': questions, 'samples': archetypes, 'matches': probe, 'odds': odds}
for key, want in expected.items():
    bad = [i for i, (w, g) in enumerate(zip(want, actual[key])) if not same(w, g)]
    failed += len(bad)
    print(f'{key}: {len(want) - len(bad)}/{len(want)} match')
    for i in bad[:4]:
        print('  ', labels[key][i], '\n    python', str(want[i])[:400], '\n    js    ', str(actual[key][i])[:400])
sys.exit(bool(failed))
