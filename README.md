# PureCart

PureCart is a small grocery helper. It scores packaged foods from an Open Food Facts extract, checks a product you are curious about, and suggests simpler orders at fast food places.

The score is computed in Python from the ingredient list and the nutrition numbers we actually have. Grok writes the grocery list, the short explanations, the fast-food estimates, and optional recipes. It does not get to invent the score.

## How PureCart works

- **Scoring is deterministic.** The PureCart score and the Certified flag are calculated in Python from the ingredient list, additives, NOVA group, sugar, and macros. Grok never invents or changes a score.
- **Grok handles language.** A short tool-calling agent on the xAI API writes grocery lists, explanations, fast-food suggestions, meal plans, and recipes. It searches the local catalog through tools and returns structured JSON. If that call times out or comes back empty, the app still shows certified products from the dataset, a meal plan arranged from that list, and a known packaged product from the dataset.
- **Data sources.** Packaged products come from an Open Food Facts extract. Fast-food custom orders prefer the local ingredient database in `data/fast_food.json`, summed in Python. Otherwise the agent uses web search for published numbers.
- **Dietary filters.** Sidebar preferences are applied in the agent prompt and again as post-filters on the catalog results.
- **UI.** Streamlit, with a custom theme. Cards show where the numbers came from: Open Food Facts, a chain's published nutrition, a web source, or an estimate.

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

## Dietary preferences

The sidebar lets you select filters (vegan, vegetarian, gluten-free, dairy-free, nut-free, low sugar, high protein). These are applied when building a Smart Cart: the agent is told about them, and products that fail the heuristic checks in `purecart/preferences.py` are dropped. The checks use ingredient text, category, and item type because the Open Food Facts extract does not carry reliable diet or allergen tags. Text mentions of "vegan" or "vegetarian" in the chat still work as before.

## Fast food nutrition

Custom orders use a local ingredient database in `data/fast_food.json`. Matching ingredients are summed in Python and labeled as published by the chain. The live web-search lookup remains as a fallback, and pure Grok estimates are used only when neither source has numbers.

Currently seeded for:
- Chipotle (ingredient-level for bowls/salads)
- Chick-fil-A
- McDonald's
- Wendy's
- Subway
- KFC
- Culver's
- Jersey Mike's
- Jimmy John's

More chains or items can be added the same way.

When Grok is unavailable, Fast Food Finder still shows orders for Chipotle, McDonald's, Chick-fil-A, Wendy's, Burger King, Taco Bell, Subway, Starbucks, Panera, and Dunkin'. Chipotle, McDonald's, Chick-fil-A, Wendy's, and Subway are summed from `data/fast_food.json`. The other five are labeled Estimate.

## Recipes

After a Smart Cart list is built, **Generate recipes from this list** asks Grok for a few simple recipes that use only items on that list. My Cart has its own **Recipes from this cart** button for the saved cart.

## What is from a source, and what is an estimate

Packaged products, ingredient lists, NOVA group, and sugars per 100 g come from the Open Food Facts extract in `data/products.csv`. Calories, protein, carbs, fat, fiber, sugar, and sodium for those barcodes are filled from the Open Food Facts product API into `data/nutrition.json` by `scripts/backfill_nutrition.py`. The copy in the repo is a partial run of that script (it resumes, and it stays under about one request a second so Open Food Facts does not rate-limit it). The app reads the file first. A barcode that is not in it is looked up live, cached under `.cache/off/` (gitignored), and estimated only if that lookup misses or the numbers fail the sanity check.

Each card says where the numbers came from: **Open Food Facts**, **Published by** the chain, **Web source**, or **Estimate**. An estimate never gets a source link. Numbers that are negative or that do not roughly match the 4 / 4 / 9 calorie rule are not shown as sourced.

Fast food is not in the extract. Those orders use Grok's server-side web search (`web_search` on the Responses API, model `grok-4.7` unless `XAI_MODEL` is set) and keep the cited URL. A known chain is searched on its own site first. Local ingredient data is preferred when available.

Daily meal-plan totals add the per-serving numbers up in Python.

```bash
python scripts/backfill_nutrition.py
python scripts/smoke_test.py   # needs XAI_API_KEY; does not print it
```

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
- `data/fast_food.json` holds local ingredient nutrition for supported chains
- `knowledge/` is the RAG notes on additives and the score. See `knowledge/README.md`
- `tests/` covers the score, the certification rules, search, and a mocked Grok reply
