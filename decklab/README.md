# Yu-Gi-Oh! Deck Lab, browser edition

[Open Deck Lab](https://x4b4.github.io/decklab/)

A static version of Deck Lab, a Python and Streamlit app that runs on the desktop with a local Ollama model. The desktop app's source is private.

- `engine.js` ports card recognition, deck parsing, sample lists, archetype matching and opening odds from Python.
- `app.js` is the interface. Ruling evidence is fetched live from YGOResources.
- `data/` is a snapshot of the app's catalog and tournament lists, without player names.

The browser edition doesn't run a language model, so it shows ruling evidence and never a verdict.

## Refresh the data

```sh
python decklab/source/build_data.py /path/to/YugiohAI decklab/data
python decklab/source/parity.py /path/to/YugiohAI
```

`parity.py` checks `engine.js` against the original Python modules. It needs Node and the desktop app's requirements.

Card and tournament data come from YGOPRODeck, and Q&A records from YGOResources. Unofficial fan project, not affiliated with Konami.
