"""Compare engine.js with the original Deck Lab sample-deck builder on the published data.

    python parity.py /path/to/YugiohAI        (needs the app's requirements and Node)
"""
import json
import pathlib
import subprocess
import sys

project, here = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(project))
import deck_lab as lab  # noqa: E402

corpus = json.loads((here.parent / 'data/decks.json').read_text(encoding='utf-8'))
groups = {}
for d in lab.load_corpus(project / 'data/yugioh.db', [d[0] for d in corpus['decks']]):
    groups.setdefault((d['format'], (d['archetype'] or '').strip()), []).append(d)
limits = {f: {int(k): v for k, v in json.loads((project / f'data/format_{f.lower()}.json').read_text(encoding='utf-8'))['cards'].items()}
          for f in ('TCG', 'OCG', 'Genesys')}
keys = [k for f in limits for k in sorted((k for k in groups if k[0] == f), key=lambda k: (-len(groups[k]), k))[:60]]
want = []
for f, a in keys:
    s = lab.sample_deck(groups[f, a], limits[f], f)
    want.append({sec: {str(c['card_id']): c['quantity'] for c in s['cards'] if c['section'] == sec} for sec in ('main', 'extra')})
script = r"""
const fs=require('fs'),L=require(process.argv[1]+'/engine.js'),D=f=>JSON.parse(fs.readFileSync(process.argv[1]+'/data/'+f));
const C=D('cards.json'),K=D('decks.json'),by=new Map(C.cards.map(c=>[c[0],c])),o=m=>Object.fromEntries(m);
const M=a=>{const m=new Map();for(let i=0;i<a.length;i+=2){const id=C.aliases[a[i]]??a[i];m.set(id,(m.get(id)||0)+a[i+1])}return m};
const decks=K.decks.map(d=>({format:K.events[d[1]][2],archetype:d[3],main:M(d[8]),extra:M(d[9]),side:M(d[10])}));
const cap=f=>id=>{const c=by.get(id);return f==='Genesys'?(!c||c[11]==null||/Link|Pendulum|Token/.test(c[2])?0:3):c?.[f==='TCG'?9:10]??3};
console.log(JSON.stringify(JSON.parse(fs.readFileSync(0)).map(([f,a])=>{const s=L.sampleDeck(decks.filter(d=>d.format===f&&d.archetype===a),cap(f),id=>by.get(id)?.[1]??'Card #'+id);return s?{main:o(s.main),extra:o(s.extra)}:{main:{},extra:{}}})));
"""
run = subprocess.run(['node', '-e', script, str(here.parent)], text=True, capture_output=True, input=json.dumps(keys))
if run.returncode:
    sys.exit(run.stderr)
bad = [(k, w, g) for k, w, g in zip(keys, want, json.loads(run.stdout)) if w != g]
print(f'sample decks: {len(keys) - len(bad)}/{len(keys)} match')
for item in bad[:3]:
    print(*item, sep='\n  ')
sys.exit(bool(bad))
