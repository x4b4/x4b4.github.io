# Yu-Gi-Oh! Deck Lab

[Open Deck Lab](https://x4b4.github.io/decklab/)

A standalone, read-only research site for TCG, OCG and Genesys. Explore cards, ban and point lists, recorded tournament decks, and ranked product prices. No account or personal deck builder.

- **Tournament research:** recorded results, card usage, deck comparisons and original decklist downloads. Tournament data is a dated snapshot, not a live feed.
- **Card research:** search names or effects, filter printed stats and restrictions, and share a filtered view.
- **Market:** separate daily TCGplayer market-price snapshots from older sales rankings.

The public site is the active project: `app.js` and `style.css` build the interface, `engine.js` contains research logic, and `data/` holds generated snapshots. Card catalog, news, format lists and market prices have separate daily refresh checks and visible source dates. Missing prices are marked unavailable; unverified restrictions are not treated as legal.

[CHANGELOG.md](CHANGELOG.md) records changes.

## Card Search

Home links to a format with matching catalog cards; mixed results label the format subset. Cards without a known format can still be opened directly. A name that matches nothing offers the closest ones. Test it with `node decklab/source/test_closest_names.cjs`.

**Played in** ranks cards by how many recorded decks play them in the Main, Extra or Side Deck, and leaves out the rest. Test it with `node decklab/source/test_most_played.cjs`.

**Card type** narrows to one kind, such as Tuners or Counter Traps. Test it with `node decklab/source/test_monster_filters.cjs`. **Monster filters** match exact, minimum or maximum printed ATK and DEF, including 0 (Link Monsters have no DEF). Unknown values stay excluded.

**Most played · 30 days** ranks cards in the latest 30 calendar days of recorded decks for the chosen format, with the dates and sample size. It includes catalog cards played in that period and follows the selected deck section. Recorded use never implies a restriction status.

**Most deck types** sorts cards by how many different decks play them, so staples come before cards from one popular deck.

**Rising** and **Falling** sort cards by how much their share of decks moved between the last 30 days and the 30 before. The two exact ranges and their deck counts follow the selected format and stay visible when searching; section filters use the same recorded-list denominators. Test it with `node decklab/source/test_card_trends.cjs`. Choose a TCG/OCG restriction or a Genesys maximum points value to narrow card searches. **OCG only** finds cards not released in the TCG. **Copy link** shares a filtered search or a non-default format, even without other filters. Test it with `node decklab/source/test_card_search_link.cjs`. Missing values never qualify; excluded card types do not match a Genesys cap.

On a card page, tap a copy count to filter its recorded tournament lists without changing the usage statistics. **Copy link** shares the chosen usage filters.

**New in decks** lists cards first recorded in the format’s latest 30 recorded calendar days, most played first. It shows the exact dates and deck count; cards seen earlier in any section are not new. Test it with `node decklab/source/test_new_cards.cjs`. **Cards to watch** on Home shows the top eight rising, new or OCG-only cards.

**Searched by** and **Can search** on a card page come from card text, including compound names like Geargiarmor and Evilswarm. **Searches** on a deck type page does the same within one deck; test it with `node decklab/source/test_deck_searches.cjs`. Wording the parser can't fully follow is left out; these are text matches, not rulings. Named cards come first, then the most played. Test it with `node decklab/source/test_card_finder.cjs`.

## Optional legacy data export

Development and routine public refreshes happen here. Use these existing scripts only for an authorized, verified data export from the retired app; never publish its private source. Do not edit generated data by hand.

```sh
python decklab/source/build_data.py /path/to/YugiohAI decklab/data
python decklab/source/parity.py /path/to/YugiohAI
python decklab/source/stamp.py
```

Run `stamp.py` after code or data changes, so browsers don't mix old and new files. The export scripts need the legacy app's requirements; `parity.py` also needs Node. Its comparison is a diagnostic, not a requirement to undo intentional public-site improvements. Explain intentional differences in the pull request.

## Tournaments

Search Events by player, deck, event or included card (name, card ID or artwork ID). Matching events retain their real winner and total deck count. Open a matching tournament to continue the same search; placement groups and Back are preserved. **Event** sorts tournaments into YCS, championships, regionals and other by name. A big tournament shows its five most played deck types as bars and folds the rest away. **Most played cards** on a tournament with eight or more decks follows the matching search results, chosen finish and deck section. Show more cards to browse the full ranked list; Back keeps the expanded depth for that visit. **Copy link** shares the current event search, finish and open card-usage section. Back and Forward restore each tournament visit’s own filters and scroll position. Test with `node decklab/source/test_deck_search.cjs`, `test_event_kinds.cjs` and `test_event_result_link.cjs`.

## Tournament deck downloads

Open an individual tournament deck and select **Download .ydk**. The arrows go through that tournament's decks, best finish first. When opened from filtered tournament results, they stay within those matches. Back returns to the list you opened it from, keeping the deck type’s order and page. The downloaded file preserves the original recorded Main, Extra and Side sections, copies and artwork IDs verified by the public catalog or its alias table. If a recorded ID or quantity cannot be verified, the button explains that the download is unavailable. This is the recorded list, even when it's no longer legal.

**Saved checks** use the dated ban/point list, saved catalog, deck sizes and copy limits. Cards with unknown limits are counted as unchecked, even when other violations are found. A passing check is not confirmation of live legality. **Closest list passing saved checks** compares verified recorded lists of the same type. **Hide known violations** filters out recorded failures without treating unknown cards as legal.

The YDK format follows the [EDOPro deck writer](https://github.com/edo9300/edopro/blob/master/gframe/deck_manager.cpp). Test the formatter against the public snapshots with `node decklab/source/test_ydk.cjs`; the browser regression below also tests the actual download.

Recorded tournament lists can be copied, printed, compared with other recorded lists, and used to test opening-hand odds. Deck Lab is research-only; it does not read, edit or delete old personal decks or owned-card lists.

## Deck types

Home shows recent TCG tournaments and the top four deck types from TCG’s latest 30 recorded calendar days, with the exact dates and recorded deck count. The All links still open the broad research views.

The magnifier in the menu, or Ctrl K, searches cards, deck types and tournaments from any page. Home search shows up to four matching deck types. If there are more, **See … deck types** opens all matches across the recorded dates and formats, keeping the query.

Choose **Period** on Deck Types to rank archetypes by the last 30 days, last 90 days, since the format's current ban list, or all recorded tournament lists. Counts and wins match the displayed date range. Price estimates and price sort are only offered for the recent 30-day window because older decks may no longer be legal. The period, query and page stay when returning.

A deck type page shows a typical list and the share of recorded 40–60 card lists that play each card, once there are five. **Copies** shows how they split between three, two, one and none. **Price** adds up the typical Main and Extra Deck, with its priciest cards; test it with `node decklab/source/test_deck_price.cjs`. Search its tournament decks by player, event or included card across Main, Extra and Side Deck. Back keeps the search and sort. Test it with `node decklab/source/test_card_shares.cjs`.

A deck type page counts how its lists finished, best first. Each list counts once, under its recorded finish. Choose one to filter them. Test it with `node decklab/source/test_finishes.cjs`.

**Rising** and **Falling** sort deck types whose share of recorded decks moved by a point or more between the last 30 days and the 30 before. The two exact date ranges follow the selected format, with recorded deck counts; All uses one shared date range and each format’s own denominator. Test it with `node decklab/source/test_deck_trends.cjs`.

**New** marks a deck type first recorded in its own format’s latest 30 recorded calendar days, with the dates on the badge. **New first** sorts by it. Test it with `node decklab/source/test_new_types.cjs`.

**Top decks by month** on Deck Types shows the five most played decks of the last six months and their share of each. A month with fewer than 10 decks shows a dash. Test it with `node decklab/source/test_top_by_month.cjs`.

**Top decks by format** shows what TCG, OCG and Genesys play most, side by side, when the format is All. Test it with `node decklab/source/test_top_by_format.cjs`.

**Played as a set** lists groups of three or more optional cards that the newest lists (10 to 50) add together, such as a small engine. Test it with `node decklab/source/test_card_sets.cjs`.

**What’s changing** lists cards whose share moved by 20 points or more between the newest lists and the same number before them (10 to 20 each). Test it with `node decklab/source/test_card_changes.cjs`.

**Rare picks that did well** lists Main Deck cards that 5% of a deck type’s lists or fewer play, in two or three copies, from a Top 4 finish or better. It needs 20 lists. Test it with `node decklab/source/test_rare_picks.cjs`.

**Similar decks** lists up to four deck types in the same format that share the most key cards, the ones at least half of their lists play. Cards that are key in a fifth of deck types are staples and don’t count. Test it with `node decklab/source/test_similar_decks.cjs`.

**Compare** on a deck type page puts two deck types side by side: decks, wins, price, share by month and key cards. It starts with the most similar one. Choose **Period** for the same exact recorded dates on both sides, and see the full-list count behind each key-card share. Key cards need five full lists on each side; recent prices and six-month history are separate context. The link keeps the selected types and period. Test it with `node decklab/source/test_compare_types.cjs`.

Deck type and card pages show the share of recorded decks for each of the last six months. On a card, choose TCG, OCG or Genesys to see only that format’s usage, related cards and deck types. Opening a card from format-specific research keeps that format; Back and Forward keep each visit’s choices. Section counts distinguish Main, Extra and Side Deck use; select a section to filter related cards, deck types and monthly usage. A deck with the card in two sections counts once in All. The copy distribution shows the recorded counts and proportions among matching lists, summing across sections in All and using only the selected section otherwise. It does not imply current legality. Open **Tournament lists** for the actual matching decklists, with recorded copies by section. Sort by Recent or Best finish (recorded cutoff, then newest). Previous and Next on an opened list follow that exact search and ordering, even across tournaments. Back restores the original filters and page. A month with fewer than 10 decks shows a dash. Test it with `node decklab/source/test_use_by_month.cjs`.

Deck prices add up the catalog price of every card, Side Deck included. A list with an unpriced card has no price. **Most expensive cards** on a deck shows the five that cost the most. Test it with `node decklab/source/test_deck_price.cjs`.

Wins count recorded first places in the dates shown. Test them with `node decklab/source/test_deck_wins.cjs`.

**Closest lists** on a deck finds the five verified full lists in its format that differ by the fewest copies, counting every section. Incomplete or unverified lists are excluded, regardless of current legality. Test it with `node decklab/source/test_closest_lists.cjs`.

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

Search Market rankings across all report bands by card, set, rarity or known set number. Results retain their original rank and historical price band. Market shows the published TCGplayer market price and build date; after 48 hours it is labeled stale, and failed or unverified quotes are unavailable. Product links point to TCGplayer for up-to-the-minute prices. Opening a ranked product puts its exact product-and-set matches first on the card page, including each matched edition. Other printings stay separate; if no verified match exists, the selected printing is marked unavailable. The historical bestseller ranking, price bands and average sale belong to the older monthly report, not the daily prices.

Card data, images and deck lists come from YGOPRODeck, news from YGOrganization, and sales rankings from TCGplayer. Unofficial fan project, not affiliated with Konami.

## Refresh card catalog and news from the cloud

The daily operator uses YGOPRODeck's documented [v7 public API](https://api.ygoprodeck.com/api-guide/) and YGOrganization's public RSS, not private app files or unofficial tournament scraping. Run at most once per 24 hours with a persistent cache outside this repository:

```sh
python decklab/source/refresh_public_data.py --cache-dir /path/to/persistent/public-data-cache
python decklab/source/test_public_refresh.py
python decklab/source/stamp.py
```

The lightweight version check avoids full catalog requests when unchanged and the raw cache is intact. If the cache is lost, the next eligible daily check restores only missing version files (at most one request per missing endpoint); it leaves the published catalog and its dates alone. The Lists operator requires the latest check to verify matching raw cards and Genesys data; a failed refill keeps the prior published Lists and waits until the next daily check. RSS uses conditional requests. New or changed cards/text and verified restriction fields become an additive generated `catalog_delta.json` overlay. Existing aliases, unverified restrictions, absent cards, tournament lists, and market ranking data are retained. Use `--rebuild-cached VERSION` to regenerate from already downloaded API responses without any network calls after a failed publish. The footer describes separate content update dates, not live availability. Tournament results still require a verified authorized source or a fresh local export; no automated scraping of undocumented endpoints. Raw caches never belong in Git.

## Refresh ban and point lists

**Format differences** on Ban Lists compares every explicit TCG/OCG difference, including cards listed in only one format. Not listed is not confirmed legal. **Copy link** shares the selected format, sort and card search; Back restores the original visit. **Most played** on Ban Lists ranks listed cards by the same format-specific 30-day recorded sample as Card Search, with exact dates and deck count. Searching a list does not change the sample. **What changed** compares the 60 days before and after the list began: deck types that moved by 2 points or more, then listed cards that fell by 5. It shows the recorded sample counts on both sides, not proof that the list caused a change. Test it with `node decklab/source/test_list_drops.cjs` and `test_list_moves.cjs`.

The new Lists page uses a generated `format_lists.json` snapshot of explicit restrictions and positive point entries. TCG and OCG use [YAML Yugi's published JSON API](https://github.com/DawnbrandBots/yaml-yugi-limit-regulation), while Genesys uses the already-cached documented YGOPRODeck feed. All 256 TCG, 202 OCG and 803 Genesys entries in the initial snapshot were independently checked against Konami's effective lists and December 21 Genesys changes. No official HTML or pipeline source code is copied.

Run after the daily public catalog operation, using persistent caches outside this repository:

```sh
python decklab/source/refresh_format_lists.py --cache-dir /path/to/persistent/format-list-cache --provider-cache /path/to/persistent/public-data-cache --refresh
python decklab/source/test_format_lists.py
python decklab/source/stamp.py
```

Only YAML Yugi TCG and OCG vectors are fetched (at most once per 24 hours); Genesys and card identity use the existing provider cache. Future-effective vectors, incomplete or unmapped lists, and malformed data fail closed and preserve the previous valid snapshot. `--genesys-effective YYYY-MM-DD --verified-on YYYY-MM-DD` is for an independently verified official effective date; unchanged Genesys entries retain the previous verified date, and changed entries without verification show the provider snapshot date and explicitly mark the effective date unverified. Unlisted cards are not inferred as unlimited or zero-point entries. For a new effective TCG or OCG list, `--release-effective YYYY-MM-DD --verified-release OCG:PUBLIC_ID` (repeatable) records an independently confirmed unrestricted card; the script checks the prior and current lists and keeps that explicit status until a restriction returns. The January 1 OCG update matches [Konami’s official list](https://www.yugioh-card.com/japan/event/limitregulation/?list=202701), including its four explicit releases.
