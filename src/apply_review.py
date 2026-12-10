"""Merge reviewer verdicts from gold/review.csv back into gold/claims.csv (review_status)."""
import csv
from collections import Counter

from src.gold import GOLD_DIR

STATUS = {"y": "confirmed", "n": "rejected"}


def main() -> None:
    with open(GOLD_DIR / "review.csv", encoding="utf-8-sig") as f:
        verdicts = {r["claim_id"]: r["reviewer_verdict (Y/N)"].strip().lower() for r in csv.DictReader(f)}
    with open(GOLD_DIR / "claims.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["review_status"] = STATUS.get(verdicts.get(r["claim_id"], ""), "unreviewed")
    with open(GOLD_DIR / "claims.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(dict(Counter(r["review_status"] for r in rows)))


if __name__ == "__main__":
    main()
