# RAG knowledge base

Two indexes sit behind the explanations. Both use the same local embedding model, `sentence-transformers/all-MiniLM-L6-v2`, through fastembed (ONNX, no PyTorch). Vectors are L2-normalized and stored in a FAISS `IndexFlatIP` index, so the search is cosine similarity. The product vectors are cached under `.cache/` and are not committed.

## Notes that get retrieved

These files are the RAG sources. Each one starts with a `> RAG source:` line so that is obvious in the repo. That line is stripped before chunking, so it never shows up in a retrieved passage. `knowledge/README.md` is not embedded.

| File | What it covers |
| --- | --- |
| `knowledge/additives.md` | Each certification blocker, plus the markers that lower the score |
| `knowledge/scoring.md` | The four parts of the score, the colors, and the fast-food rubric |
| `knowledge/certification.md` | What PureCart Certified means, and what it does not mean |

`get_additive_info` embeds a question and returns the closest chunks. Those chunks are what Grok is allowed to lean on when it writes the short "why" on a card. With no API key, the same flags drive a plain template instead.

## How the notes are chunked

Implemented in `purecart/knowledge.py`:

- Split on `##` headings. The heading is the chunk title, and it stays with the text under it.
- Inside a section, paragraphs are packed until the next one would push the chunk past **700 characters**.
- There is **no overlap** between chunks.
- The `> RAG source:` label is dropped first.

## Product retrieval

Grocery search is a second index, over `data/products.csv`, not over these notes. Each product is embedded as its name, brand, category, and the first 240 characters of the ingredient list. At query time that vector is mixed with a plain keyword match on the name and brand, so "Skippy peanut butter" still finds Skippy. Smart Cart and Product Check call this index before they ask Grok for anything.
