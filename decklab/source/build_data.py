"""Export Deck Lab's catalog, tournament results, market and news for the web edition.

    python build_data.py /path/to/YugiohAI ../data        (needs the app's requirements)

Card identity and artwork choices use the app's own modules.
"""
import datetime
import hashlib
import json
import pathlib
import sqlite3
import sys

project, out = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2])
sys.path.insert(0, str(project))
from artwork_selection import select_artwork  # noqa: E402
from card_identity import catalog_from_connection, identity_index  # noqa: E402
from format_data import archetype_art, archetype_candidates  # noqa: E402
from market_feed import safe_download_url, safe_report_url  # noqa: E402
from news_feed import safe_url  # noqa: E402

out.mkdir(parents=True, exist_ok=True)
conn = sqlite3.connect((project / 'data/yugioh.db').as_uri() + '?mode=ro', uri=True)
conn.row_factory = sqlite3.Row
load = lambda name: json.loads((project / 'data' / name).read_text(encoding='utf-8'))
formats = {f: load(f'format_{f}.json') for f in ('tcg', 'ocg', 'genesys')}
CODES = {'Unlimited': 3, 'Semi-Limited': 2, 'Limited': 1, 'Banned': 0, 'Forbidden': 0}
SEED = hashlib.sha256(b'deck-lab-web').digest()


def dump(name, value):
    (out / name).write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


# id, name, type, race, attribute, level/rank/link, atk, def, TCGplayer price,
# TCG copies allowed, OCG copies allowed, Genesys points (null = not in that pool)
catalog = catalog_from_connection(conn)
cards, texts = [], {}
for card in sorted(catalog, key=lambda c: int(c['id'])):
    raw, key = json.loads(card['raw_json'] or '{}'), str(card['id'])
    try:
        price = float((raw.get('card_prices') or [{}])[0].get('tcgplayer_price'))
    except (TypeError, ValueError):
        price = None
    limit = lambda f: CODES.get(formats[f]['cards'].get(key))
    cards.append([int(card['id']), card['name'], card['type'], raw.get('race'), raw.get('attribute'),
                  raw.get('linkval') or raw.get('level'), raw.get('atk'), raw.get('def'), price,
                  limit('tcg'), limit('ocg'), formats['genesys']['cards'].get(key)])
    texts[card['id']] = (card.get('description') or '').replace('\r\n', '\n')
identity = identity_index(catalog)
known = {c[0] for c in cards}

rows_by_deck = {}
for row in conn.execute("SELECT deck_id,card_id,section,quantity FROM tournament_deck_cards WHERE quantity>0 ORDER BY rowid"):
    if row['section'] in ('main', 'extra', 'side'):
        rows_by_deck.setdefault(row['deck_id'], []).append(row)

events, event_index, decks, aliases = [], {}, [], {}
pools, by_event = {}, {}
for d in conn.execute(
        "SELECT d.id,d.player_name,d.archetype,d.placement,d.source_url,t.name,t.event_date,t.format "
        "FROM tournament_decks d JOIN tournaments t ON t.id=d.tournament_id "
        "WHERE t.event_date IS NOT NULL AND t.format IN ('TCG','OCG','Genesys') ORDER BY d.id"):
    if d['id'] not in rows_by_deck:
        continue
    key = (d['name'].strip(), d['event_date'], d['format'])
    if key not in event_index:
        event_index[key] = len(events)
        events.append(list(key))
    resolved, sections = [], {'main': [], 'extra': [], 'side': []}
    for row in rows_by_deck[d['id']]:
        cid, card = row['card_id'], identity.get(row['card_id'])
        if card and cid not in known:
            aliases[cid] = int(card['id'])
        sections[row['section']] += [cid, row['quantity']]
        if card and row['section'] != 'side':
            resolved.append({**card, 'card_id': int(card['id']), 'section': row['section'], 'quantity': row['quantity']})
    name = (d['archetype'] or '').strip()
    pool = set()
    for card in archetype_candidates(resolved, name):
        pool.add(card['card_id'])
        pool.update(int(i['id']) for i in json.loads(card['raw_json'] or '{}').get('card_images', []) if int(i['id']) > 0)
    pools[d['id']] = sorted(pool)
    by_event.setdefault(event_index[key], []).append((d['id'], name))
    url = d['source_url'] if (d['source_url'] or '').startswith('https://ygoprodeck.com/deck/') else None
    player = d['player_name'] if d['player_name'] not in (None, '', 'Unknown') else None
    decks.append([d['id'], event_index[key], player, name or 'Unknown', d['placement'], url,
                  archetype_art(resolved, name), None, sections['main'], sections['extra'], sections['side']])
art = {}
for group in by_event.values():
    art.update(select_artwork(pools, group, seed=SEED, avoid_adjacent=True))
for deck in decks:
    deck[7] = art.get(deck[0])

market = load('market_feed.json')
market = {'period': market['period'], 'report': safe_report_url(market['source_url']), 'bands': [
    {'label': b['label'], 'csv': safe_download_url(b['source_url']),
     'cards': [[c['rank'], c['name'], c['set_name'], c['average_sale_price']] for c in market['cards'][b['id']][:20]]}
    for b in market['bands'] if market['cards'].get(b['id'])]}
news = [[a['title'], safe_url(a['url']), a['summary'], safe_url(a.get('image'), images=True), a['published'][:10]]
        for a in load('news_feed.json')['articles']]
day = lambda t: datetime.date.fromtimestamp(t).isoformat()
dump('cards.json', {'cards': cards, 'aliases': aliases})
dump('text.json', texts)
dump('decks.json', {'snapshot': day(formats['tcg']['saved_at']), 'events': events, 'decks': decks})
dump('home.json', {'news': news, 'market': market})
print(f'{len(cards)} cards, {len(aliases)} alternate artworks, {len(decks)} decks, {len(events)} events, '
      f'{sum(d[7] is None for d in decks)} decks without artwork, {len(news)} articles')
