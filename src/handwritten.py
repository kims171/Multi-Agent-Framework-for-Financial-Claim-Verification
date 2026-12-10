"""Independent, human-written planted errors for the Verifier evaluation (RQ2).

Run `python -m src.handwritten` to create gold/handwritten_errors.csv: a template listing a sample of claims.
For each row you want to use, write a wrong but plausible version of the claim in handwritten_error_text (same
format as claim_text) and describe the mistake. Blank rows are ignored. Then run
`python -m src.eval_verifier --handwritten-only`.
"""
import csv

from src.gold import GOLD_DIR

PATH = GOLD_DIR / "handwritten_errors.csv"
FIELDS = ["claim_id", "ticker", "type", "claim_text", "handwritten_error_text", "how_it_is_wrong"]
PER_COMPANY_TYPES = ("numeric", "growth", "quote", "freeform")


def init() -> None:
    if PATH.exists():
        print(f"{PATH} already exists; not overwriting your edits.")
        return
    with open(GOLD_DIR / "claims.csv", encoding="utf-8") as f:
        claims = list(csv.DictReader(f))
    seen: set[tuple[str, str]] = set()
    rows = []
    for c in claims:
        key = (c["ticker"], c["type"])
        if c["type"] in PER_COMPANY_TYPES and key not in seen:
            seen.add(key)
            rows.append({"claim_id": c["claim_id"], "ticker": c["ticker"], "type": c["type"],
                         "claim_text": c["claim_text"], "handwritten_error_text": "", "how_it_is_wrong": ""})
    with open(PATH, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} template rows -> {PATH}")


def load() -> list[dict]:
    """Rows where the reviewer wrote an error; returns [] when the file is absent."""
    if not PATH.exists():
        return []
    with open(PATH, encoding="utf-8-sig") as f:
        return [r for r in csv.DictReader(f) if r["handwritten_error_text"].strip()]


if __name__ == "__main__":
    init()
