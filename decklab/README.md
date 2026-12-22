# Yu-Gi-Oh! Deck Lab, web edition

[Open Deck Lab](https://x4b4.github.io/decklab/)

Tournament results, deck types, card search and TCGplayer sales rankings for TCG, OCG and Genesys. This is a static version of Deck Lab, a Python and Streamlit app whose source is private.

- `app.js` and `style.css` carry over the app's screens and theme.
- `engine.js` ports the app's sample-deck builder.
- `data/` is a snapshot exported from the app's database. It doesn't update on its own.

[CHANGELOG.md](CHANGELOG.md) lists what changed and how to undo it.

## Refresh the data

```sh
python decklab/source/build_data.py /path/to/YugiohAI decklab/data
python decklab/source/parity.py /path/to/YugiohAI
python decklab/source/stamp.py
```

Run `stamp.py` after any change here, so browsers don't mix old and new files. The other two scripts need the app's requirements, and `parity.py` also needs Node. It checks `engine.js` against the original Python.

Card data, images and deck lists come from YGOPRODeck, news from YGOrganization, and sales rankings from TCGplayer. Unofficial fan project, not affiliated with Konami.
