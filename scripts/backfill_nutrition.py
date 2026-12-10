"""Pull Open Food Facts nutriments for every barcode in the extract.

Raw responses stay in .cache/off (gitignored) so a rerun can resume.
data/nutrition.json is the compact table the app loads. Re-run this after
the extract changes. It is polite: a small pool, a custom User-Agent, and
short timeouts.

    python scripts/backfill_nutrition.py
"""

import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from purecart.nutrition import NUTRITION_FILE, OffClient, facts_from_off_payload  # noqa: E402
from purecart.paths import PRODUCTS_CSV  # noqa: E402

WORKERS = 1
PAUSE = 0.45

# Barcodes the screenshots and the smoke test ask about, fetched first.
PRIORITY = {
    "0037600106740",
    "0037600223324",
    "0078742082752",
    "0078742061993",
    "0078742237329",
    "0078742371047",
    "0078742352060",
    "0078742016856",
    "0194346197453",
    "0078742131641",
    "0041508800082",
}


def codes_in_extract() -> list[str]:
    with PRODUCTS_CSV.open(newline="", encoding="utf-8") as handle:
        return [row["code"].strip() for row in csv.DictReader(handle) if row.get("code")]


def main() -> None:
    client = OffClient()
    wanted = codes_in_extract()
    table = {}
    if NUTRITION_FILE.exists():
        table = json.loads(NUTRITION_FILE.read_text(encoding="utf-8"))
    pending = [code for code in wanted if code not in table and not client._path(code).exists()]
    pending.sort(key=lambda code: (code not in PRIORITY, code))
    cached = [code for code in wanted if code not in table and client._path(code).exists()]
    print(f"{len(wanted)} products, {len(table)} already saved, {len(cached)} in the cache, {len(pending)} to fetch")

    for code in cached:
        payload = client._read_cache(code)
        facts = facts_from_off_payload(payload or {})
        if facts is not None:
            table[code] = facts.as_dict()

    done = 0
    started = time.time()
    for code in pending:
        done += 1
        try:
            facts = client.by_code(code)
        except Exception as exc:
            print(f"skip {code}: {exc.__class__.__name__}")
            facts = None
        if facts is not None:
            table[code] = facts.as_dict()
        if done % 25 == 0 or done == len(pending):
            _write(table)
            rate = done / max(time.time() - started, 0.1)
            print(f"{done}/{len(pending)} fetched, {len(table)} usable, {rate:.1f}/s")
        time.sleep(PAUSE)
    _write(table)
    print(f"wrote {len(table)} products to {NUTRITION_FILE.name}")


def _write(table: dict) -> None:
    NUTRITION_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = NUTRITION_FILE.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(table, indent=0, sort_keys=True), encoding="utf-8")
    temporary.replace(NUTRITION_FILE)


if __name__ == "__main__":
    main()
