# Yu-Gi-Oh! Deck Lab, web edition

[Open Deck Lab](https://x4b4.github.io/decklab/)

Tournament results, deck types, card search and TCGplayer sales rankings for TCG, OCG and Genesys. This is a static version of Deck Lab, a Python and Streamlit app whose source is private.

- `app.js` and `style.css` carry over the app's screens and theme.
- `engine.js` ports the app's sample-deck builder.
- Most `data/` files are snapshots exported from the app's database. The separate `market_prices.json` contains a daily TCGplayer price snapshot for exact ranked products.

[CHANGELOG.md](CHANGELOG.md) lists what changed and how to undo it.

## Card Search

**Rising** and **Falling** sort cards by how much their share of decks moved between the last 30 days and the 30 before. Test it with `node decklab/source/test_card_trends.cjs`. Choose a TCG/OCG restriction or a Genesys maximum points value to narrow card searches. Missing values never qualify; excluded card types do not match a Genesys cap.

## Refresh the data

```sh
python decklab/source/build_data.py /path/to/YugiohAI decklab/data
python decklab/source/parity.py /path/to/YugiohAI
python decklab/source/stamp.py
```

Run `stamp.py` after any change here, so browsers don't mix old and new files. The other two scripts need the app's requirements, and `parity.py` also needs Node. It checks `engine.js` against the original Python.

## Tournaments

Search Events by player, deck, event or included card (name, card ID or artwork ID). Matching events retain their real winner and total deck count. Open a matching tournament to continue the same search; placement groups and Back are preserved. Test the search with `node decklab/source/test_deck_search.cjs`.

## Tournament deck downloads

Open an individual tournament deck and select **Download .ydk**. Back returns to the list you opened it from, keeping the deck type’s order and page. The downloaded file preserves the original recorded Main, Extra and Side sections, copies and artwork IDs verified by the public catalog or its alias table. If a recorded ID or quantity cannot be verified, the button explains that the download is unavailable. This is the recorded list, not a legality check for the current format.

**Compare with my deck** on a verified tournament list compares copy counts with a saved deck of the same format, separately for Main, Extra and Side. Neither deck is changed. Test it with `node decklab/source/test_saved_comparison.cjs`.

The YDK format follows the [EDOPro deck writer](https://github.com/edo9300/edopro/blob/master/gframe/deck_manager.cpp). Test the formatter against the public snapshots with `node decklab/source/test_ydk.cjs`; the browser regression below also tests the actual download.

## Build or check a deck

`#check` reads a pasted .ydk file, ydke:// link or card list in the browser, or starts from nothing. **Edit cards** adds and removes copies and suggests cards from similar tournament decks, **Remove** and **Move** fix a problem with one card, **See what's different** compares your Main and Extra Deck with the closest tournament decks, and **Edit a copy** on a tournament deck brings it here. **Save** keeps named decks under **My decks**. In your current draft, **Compare with saved deck** shows exact copy differences by Main, Extra and Side Deck against another saved list of the same format, without editing either. It is shown outside editing when the current list is recognized and exportable and another saved list is available. A saved deck’s download arrow exports a recognized .ydk directly, without opening it over your current draft. Everything is saved in `localStorage` only. **Copy link** puts the deck itself after the `#`, which browsers don't send to the server. Download a complete recognized list as a .ydk: numeric imports retain each original ID and copy order, while names use canonical card IDs. Incomplete or invalid data is never downloaded. This is format conversion, not a legality guarantee. Test it with `node decklab/source/test_check_deck.cjs`, `node decklab/source/test_edit_deck.cjs`, `node decklab/source/test_suggest_cards.cjs`, `node decklab/source/test_share_deck.cjs`, `node decklab/source/test_fix_deck.cjs` and `node decklab/source/test_my_decks.cjs`.

## Decks you can build

`#owned` compares the cards you list with recent tournament decks, one per deck type, and sorts them by how many Main and Extra Deck cards you still need, or the lowest estimated cost of those remaining copies. Lists without a complete missing-card price come last in price sort. Choose a budget in USD to show only complete estimated missing-card costs within that limit; the best matching list in each deck type is chosen after applying the budget. Adding a deck keeps the larger count of each card, because it may be the same copies. The list stays in `localStorage`. Open a result to download a plain text list of missing Main and Extra Deck cards; downloads require a verified tournament list. Test it with `node decklab/source/test_owned.cjs`.

## Deck types

Choose **Period** on Deck Types to rank archetypes by the last 30 days, last 90 days, or all recorded tournament lists. Counts and wins match the displayed date range. Price estimates and price sort are only offered for the recent 30-day window because older decks may no longer be legal. The period, query and page stay when returning.

A deck type page shows a typical list and the share of recorded 40–60 card lists that play each card, once there are five. Search its tournament decks by player, event or included card across Main, Extra and Side Deck. Back keeps the search and sort. Test it with `node decklab/source/test_card_shares.cjs`.

**What’s changing** lists cards whose share moved by 20 points or more between the newest lists and the same number before them (10 to 20 each). Test it with `node decklab/source/test_card_changes.cjs`.

Deck type and card pages show the share of recorded decks for each of the last six months. On a card, choose TCG, OCG or Genesys to see only that format’s usage, related cards and deck types. Section counts distinguish Main, Extra and Side Deck use; select a section to filter related cards, deck types and monthly usage. A deck with the card in two sections counts once in All. Open **Tournament lists** for the actual matching decklists, newest first, with recorded copies by section. The selected format, section and page remain when returning from a deck. A month with fewer than 10 decks shows a dash. Test it with `node decklab/source/test_use_by_month.cjs`.

Deck prices add up the catalog price of every card, Side Deck included. A list with an unpriced card has no price. Test it with `node decklab/source/test_deck_price.cjs`.

Wins count recorded first places in the dates shown. Test them with `node decklab/source/test_deck_wins.cjs`.

**Print list** on a deck prints names and counts on plain paper. Test it with `node decklab/source/test_paper_list.cjs`.

The bar above each Main Deck counts its monsters, spells and traps. Test it with `node decklab/source/test_type_mix.cjs`.

**Follow** keeps a deck type on Home, in `localStorage` only, with a count of lists added since you last opened it. Test it with `node decklab/source/test_follows.cjs`.

## Refresh Market prices

Run the operator script at most once per 24 hours, with its cache outside the public repository:

```sh
python decklab/source/refresh_market_prices.py --cache-dir /path/to/persistent/tcgcsv-cache --refresh
python decklab/source/stamp.py
python decklab/source/test_market_export.py
python decklab/source/test_market_browser.py
```

The script checks the TCGCSV build timestamp before fetching each exact ranked set, stores raw responses locally, and emits only verified matched products and their separate editions/market prices. Run without `--refresh` to regenerate offline from the cached build. Do not commit the raw cache. TCGCSV is free but updated once a day; clients must not request it directly. See [TCGCSV usage guidelines](https://tcgcsv.com/docs).

Search Market rankings across all report bands by card, set, rarity or known set number. Results retain their original rank and historical price band. Market shows the published TCGplayer market price and build date; after 48 hours it is labeled stale, and failed or unverified quotes are unavailable. Product links point to TCGplayer for up-to-the-minute prices. The historical bestseller ranking, price bands and average sale belong to the older monthly report, not the daily prices.

Card data, images and deck lists come from YGOPRODeck, news from YGOrganization, and sales rankings from TCGplayer. Unofficial fan project, not affiliated with Konami.

## Refresh card catalog and news from the cloud

The daily operator uses YGOPRODeck's documented [v7 public API](https://api.ygoprodeck.com/api-guide/) and YGOrganization's public RSS, not private app files or unofficial tournament scraping. Run at most once per 24 hours with a persistent cache outside this repository:

```sh
python decklab/source/refresh_public_data.py --cache-dir /path/to/persistent/public-data-cache
python decklab/source/test_public_refresh.py
python decklab/source/stamp.py
```

The lightweight version check avoids full catalog requests when unchanged; RSS uses conditional requests. New or changed cards/text and verified restriction fields become an additive generated `catalog_delta.json` overlay. Existing aliases, unverified restrictions, absent cards, tournament lists, and market ranking data are retained. Use `--rebuild-cached VERSION` to regenerate from already downloaded API responses without any network calls after a failed publish. The footer describes separate content update dates, not live availability. Tournament results still require a verified authorized source or a fresh local export; no automated scraping of undocumented endpoints. Raw caches never belong in Git.

## Refresh ban and point lists

The new Lists page uses a generated `format_lists.json` snapshot of explicit restrictions and positive point entries. TCG and OCG use [YAML Yugi's published JSON API](https://github.com/DawnbrandBots/yaml-yugi-limit-regulation), while Genesys uses the already-cached documented YGOPRODeck feed. All 256 TCG, 202 OCG and 803 Genesys entries in the initial snapshot were independently checked against Konami's effective lists and December 21 Genesys changes. No official HTML or pipeline source code is copied.

Run after the daily public catalog operation, using persistent caches outside this repository:

```sh
python decklab/source/refresh_format_lists.py --cache-dir /path/to/persistent/format-list-cache --provider-cache /path/to/persistent/public-data-cache --refresh
python decklab/source/test_format_lists.py
python decklab/source/stamp.py
```

Only YAML Yugi TCG and OCG vectors are fetched (at most once per 24 hours); Genesys and card identity use the existing provider cache. Future-effective vectors, incomplete or unmapped lists, and malformed data fail closed and preserve the previous valid snapshot. `--genesys-effective YYYY-MM-DD --verified-on YYYY-MM-DD` is for an independently verified official effective date; unchanged Genesys entries retain the previous verified date, and changed entries without verification show the provider snapshot date and explicitly mark the effective date unverified. Unlisted cards are not inferred as unlimited or zero-point entries.
