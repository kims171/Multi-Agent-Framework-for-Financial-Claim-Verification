"""Build gold/review.csv: each candidate claim next to evidence from the filing text for a human to confirm.

The evidence comes from the filing text itself (not the XBRL table), so the check is independent of the data the
Verifier uses. Fill the reviewer_verdict column with Y (claim is correct) or N, then run src.apply_review.
"""
import csv
import re

from src.config import FILINGS_DIR
from src.gold import GOLD_DIR
from src.ingest.facts_lookup import growth, lookup
from src.verifier import DATE, FACT_TAG, GROWTH_TAG, METRIC_WORDS, QUOTE, _named_metrics, _norm


def _find(ticker: str, form: str, needle: str, prefer: str = "", limit: int = 3) -> list[str]:
    hits = []
    for path in sorted(FILINGS_DIR.glob(f"{ticker}_{form}_*.txt")):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if needle in line:
                hits.append((path.name, n, line))
    hits.sort(key=lambda h: (not (prefer and re.search(prefer, h[2], re.IGNORECASE)), "|" not in h[2]))
    return [f"{name} L{n}: {line[:170]}" for name, n, line in hits[:limit]]


def _fact_evidence(ticker: str, metric: str, period: str) -> tuple[str, str]:
    f = lookup(ticker, metric, period)
    if not f:
        return "no XBRL fact", ""
    needle = f"{round(f['value'] / 1e6):,}"
    xbrl = f"{f['concept']} = {f['value']:,.0f} for {f['start']}..{f['end']} ({f['accn']})"
    return xbrl, "\n".join(_find(ticker, f["form"], needle, METRIC_WORDS[metric])) or f"'{needle}' not found in text"


def evidence(row: dict) -> tuple[str, str]:
    ticker, text, ctype = row["ticker"], row["claim_text"], row["type"]
    if ctype == "quote":
        quote = _norm(QUOTE.search(text).group(1))
        found = []
        for path in sorted(FILINGS_DIR.glob(f"{ticker}_10-Q_*.txt")):
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if quote in _norm(line):
                    found.append(f"{path.name} L{n}: {_norm(line)[:200]}")
        return "", "\n".join(found[:2]) or "quote not found verbatim"
    if ctype == "growth":
        metric, period, basis = GROWTH_TAG.search(text).groups()
        g = growth(ticker, metric, period, basis)
        if not g:
            return "growth not computable", ""
        cur, prior = g["cur"], g["prior"]
        xbrl = (f"{basis}: {cur['value']:,.0f} ({cur['end']}) vs {prior['value']:,.0f} ({prior['end']}) "
                f"= {g['pct']:.2f}%")
        needle = f"{round(cur['value'] / 1e6):,}"
        return xbrl, "\n".join(_find(ticker, cur["form"], needle, METRIC_WORDS[metric])) or "not found in text"
    if tag := FACT_TAG.search(text):
        return _fact_evidence(ticker, tag.group(1), tag.group(2))
    metric = (_named_metrics(text) or ["revenue"])[0]
    period = "FY" if "fiscal year" in text else "Q"
    return _fact_evidence(ticker, metric, period)


def main() -> None:
    with open(GOLD_DIR / "claims.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = GOLD_DIR / "review.csv"
    kept = {}  # keep verdicts already entered for claims whose text did not change
    if out.exists():
        with open(out, encoding="utf-8-sig") as f:
            kept = {(r["claim_id"], r["claim"]): (r["reviewer_verdict (Y/N)"], r["notes"]) for r in csv.DictReader(f)}
    with open(out, "w", newline="", encoding="utf-8-sig") as f:  # BOM so Excel opens UTF-8 correctly
        w = csv.writer(f)
        w.writerow(["claim_id", "ticker", "type", "claim", "xbrl_evidence", "filing_text_evidence",
                    "reviewer_verdict (Y/N)", "notes"])
        for r in rows:
            xbrl, text = evidence(r)
            verdict, notes = kept.get((r["claim_id"], r["claim_text"]), ("", ""))
            w.writerow([r["claim_id"], r["ticker"], r["type"], r["claim_text"], xbrl, text, verdict, notes])
    print(f"wrote {len(rows)} claims for review -> {out}")


if __name__ == "__main__":
    main()
