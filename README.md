# PureCart

PureCart is a small grocery helper. It scores packaged foods from an Open Food Facts extract, checks a product you are curious about, and suggests simpler orders at fast food places.

The score is computed in Python from the ingredient list and the nutrition numbers we actually have. Grok writes the grocery list, the short explanations, and the fast-food estimates. It does not get to invent the score.

## Run it locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export XAI_API_KEY=your-key
streamlit run app.py
```

The key can also live in `.streamlit/secrets.toml`. Copy `.streamlit/secrets.toml.example` and paste your key there. Without a key the app still opens. You can look up packaged foods. Anything that needs Grok asks you to connect a key instead of crashing.

Optional: `XAI_MODEL` overrides the model. The default is `grok-4.7`.

The first search downloads a small embedding model (`all-MiniLM-L6-v2`, via ONNX, so PyTorch is not required) and builds a FAISS index under `.cache/`. That folder is gitignored. Later launches reuse it.

To preview the three pages without spending API calls, open `http://localhost:8501/?example=1`. That loads a saved reply. Scores on that screen are still computed from the ingredients.

## Deploy on Streamlit Community Cloud

1. Push this repo to GitHub.
2. In Streamlit Community Cloud, create an app from the repo. The main file is `app.py`.
3. Open the app's settings, then Secrets, and add:

```toml
XAI_API_KEY = "your-key"
```

4. Save. Cloud restarts the app. The first visitor waits while the search index builds. It is cached on that machine after that.

`requirements.txt` sticks to CPU wheels: `faiss-cpu` and `fastembed`. No GPU packages.

## How a score works

Four pieces, always computed in Python:

- ingredient quality and additives, 40%
- added sugar, 20%
- processing (NOVA group and ultra-processed markers), 20%
- macro balance for the kind of food, 20%

80 and above is green, 50 to 79 is yellow, under 50 is red.

PureCart Certified means 80 or above, a readable ingredient list, and none of the additives in `purecart/config.py`: aspartame, sucralose, acesulfame K, Red 40, Yellow 5, Yellow 6, Blue 1, hydrogenated oils, high fructose corn syrup, added nitrites or nitrates in meats, BHA, BHT, TBHQ, potassium bromate, and carrageenan. Synonyms and E-numbers, including bare numbers like `955` on a label, are in that same file.

Fast food uses a looser rubric so orders can be compared inside one restaurant. Processing counts less, and the plate's protein, sugar, and sodium count more. The page says so. The same additive list still blocks certification.

## What is from the dataset, and what is estimated

Packaged products, ingredient lists, NOVA group, and sugars per 100 g come from Open Food Facts. The extract does not include calories, protein, fat, fiber, or sodium, so those per-serving numbers are Grok estimates when a key is set, and the card says so. Daily meal-plan totals add those per-serving numbers up in Python.

If a search does not match anything in the index, the whole card is an estimate and labeled that way. Fast food is not in the dataset, so those orders are estimates too.

The short "why" notes pull from the markdown notes in `knowledge/` (chunked, embedded, retrieved) plus the flags from the ingredient rules. With no API key, the note is a template built from those flags.

Smart Cart only puts Certified products on the list. House brands such as Great Value or Kirkland are nudged up when you name a store. They are not the only products allowed.

## Tests

```bash
pytest
```

They do not call the API. Grok is replaced with a scripted client. `tests/test_app.py` opens the app headlessly and checks that a missing key is a message, not a crash.

## Data

Product rows are a US subset of [Open Food Facts](https://world.openfoodfacts.org/), about 7,900 packaged foods. The database is © Open Food Facts contributors and is used here under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/). Ingredient lists and sugar values marked "from Open Food Facts" come from that extract.

## If the index crashes on macOS

FAISS and the embedding runtime sometimes both ship OpenMP and abort with `OMP: Error #15`, especially under Anaconda. The app sets `KMP_DUPLICATE_LIB_OK` and `OMP_NUM_THREADS` before those imports. If you still see the error, export the same two variables in the shell before `streamlit run`.

## Layout

- `app.py` is the Streamlit entry, with the three pages in the sidebar
- `purecart/` holds scoring, search, the Grok client, and the tool-calling loop
- `data/products.csv` is the grocery extract
- `knowledge/` is the short notes on additives and the score
- `tests/` covers the score, the certification rules, search, and a mocked Grok reply
