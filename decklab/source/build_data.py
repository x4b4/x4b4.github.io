"""Export the Deck Lab SQLite catalog and tournament corpus for the browser edition.

    python build_data.py /path/to/YugiohAI ../data

Player names are deliberately left out of the public export.
"""
import datetime
import json
import pathlib
import sqlite3
import sys

project, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
conn = sqlite3.connect((project / 'data/yugioh.db').resolve().as_uri() + '?mode=ro', uri=True)
formats = {f: json.loads((project / f'data/format_{f}.json').read_text(encoding='utf-8'))
           for f in ('tcg', 'ocg', 'genesys')}
CODES = {'Unlimited': 3, 'Semi-Limited': 2, 'Limited': 1, 'Banned': 0, 'Forbidden': 0}


def dump(name, value):
    (out / name).write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


# id, name, type, race, attribute, level/rank/link, atk, def, archetype, konami id,
# TCG copies allowed, OCG copies allowed, Genesys points (null = not in that pool)
cards, texts, owners, images = [], {}, {}, {}
for cid, name, kind, archetype, desc, raw, konami in conn.execute(
        'SELECT id,name,type,archetype,description,raw_json,konami_id FROM cards ORDER BY id'):
    raw = json.loads(raw or '{}')
    for image in raw.get('card_images', []):
        images.setdefault(int(image['id']), set()).add(cid)
    key = str(cid)
    limit = lambda f: CODES.get(formats[f]['cards'].get(key))
    cards.append([cid, name, kind, raw.get('race'), raw.get('attribute'),
                  raw.get('linkval') or raw.get('level'), raw.get('atk'), raw.get('def'),
                  archetype, konami, limit('tcg'), limit('ocg'), formats['genesys']['cards'].get(key)])
    texts[cid] = (desc or '').replace('\r\n', '\n')
known = {c[0] for c in cards}
aliases = {i: next(iter(o)) for i, o in images.items() if i not in known and len(o) == 1}
dump('cards.json', {'cards': cards, 'aliases': aliases})
dump('text.json', texts)

events, index = [], {}
for tid, name, date, fmt in conn.execute(
        "SELECT id,name,event_date,format FROM tournaments WHERE event_date IS NOT NULL "
        "AND format IN ('TCG','OCG','Genesys') ORDER BY event_date DESC, name"):
    index[tid] = len(events)
    events.append([name, date, fmt])
contents = {}
for did, cid, section, qty in conn.execute(
        'SELECT deck_id,card_id,section,quantity FROM tournament_deck_cards WHERE quantity>0 ORDER BY rowid'):
    if section in ('main', 'extra', 'side'):
        contents.setdefault(did, {'main': {}, 'extra': {}, 'side': {}})
        cid = aliases.get(cid, cid)
        part = contents[did][section]
        part[cid] = part.get(cid, 0) + qty
decks = []
for did, tid, archetype, placement, url in conn.execute(
        'SELECT id,tournament_id,archetype,placement,source_url FROM tournament_decks ORDER BY id'):
    if tid in index and did in contents:
        url = url if (url or '').startswith('https://ygoprodeck.com/deck/') else None
        decks.append([did, index[tid], archetype or 'Unknown', placement, url,
                      *([n for pair in contents[did][s].items() for n in pair] for s in ('main', 'extra', 'side'))])
used = {d[1] for d in decks}
snapshot = datetime.date.fromtimestamp(formats['tcg']['saved_at']).isoformat()
dump('decks.json', {'snapshot': snapshot, 'events': events, 'decks': decks})
print(len(cards), 'cards', len(aliases), 'aliases', len(decks), 'decks', len(used), 'events with lists', snapshot)
