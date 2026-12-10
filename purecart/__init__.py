"""PureCart: score packaged food, check a product, and compare fast food orders."""

import os

# FAISS and the embedding runtime can both ship OpenMP. On macOS that
# sometimes aborts with "OMP: Error #15" before the app finishes importing.
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")
