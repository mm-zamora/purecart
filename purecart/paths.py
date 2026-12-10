"""Folders the rest of the app can find without hard-coding a machine path."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
KNOWLEDGE_DIR = ROOT / "knowledge"
CACHE_DIR = ROOT / ".cache"
PRODUCTS_CSV = DATA_DIR / "products.csv"
