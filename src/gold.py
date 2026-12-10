"""Generate candidate gold claims per company plus a planted-error subset.

Claims are built from the XBRL table and 10-Q MD&A text and start as 'unreviewed': a human must check each
one against the filing before it counts as gold. Every other claim gets a deliberate corruption.
"""
import csv
import re
from collections import defaultdict
from datetime import date, timedelta

from src.config import FILINGS_DIR, ROOT, load_companies
from src.ingest.build_index import ITEM_RE
from src.ingest.facts_lookup import growth, lookup
from src.verifier import FACT_TAG, GROWTH_TAG, _named_metrics

GOLD_DIR = ROOT / "gold"
KINDS = {
    "numeric": ["digit_swap", "wrong_period", "small_change", "unit_slip", "period_label_swap",
                "off_by_rounding", "metric_label_swap", "other_company_value"],
    "growth": ["digit_swap", "small_change", "sign_flip", "basis_swap", "wrong_basis_value"],
    "quote": ["digit_swap", "word_flip", "paraphrase", "cross_company"],
    "freeform": ["digit_swap", "small_change", "unit_slip", "wrong_period", "off_by_rounding",
                 "metric_label_swap", "other_company_value"],
}
FLIPS = [("increased", "decreased"), ("increase", "decrease"), ("higher", "lower"), ("grew", "declined"),
         ("up ", "down "), ("lower", "higher")]
SYNONYMS = [("driven by", "caused by"), ("primarily", "mainly"), ("increase", "rise"), ("decrease", "fall"),
            ("due to", "because of"), ("higher", "greater"), ("lower", "smaller")]
LABELS = {"revenue": "Revenue", "net_income": "Net income", "operating_income": "Operating income"}
BASIS = {"yoy": "year over year", "qoq": "sequentially"}


def _swap_int(s: str) -> str:
    d = s.replace(",", "")
    new = d[1] + d[0] + d[2:] if len(d) >= 2 and d[0] != d[1] else str(int(d) + 1)
    return f"{int(new):,}" if "," in s else new


def _amount(v: float) -> tuple[str, str]:
    return (f"{v / 1e9:.1f}", "billion") if v >= 1e9 else (f"{v / 1e6:,.0f}", "million")


def numeric_claims(ticker: str) -> list[dict]:
    out = []
    for metric in LABELS:
        for period in ("Q", "FY"):
            f = lookup(ticker, metric, period)
            if not f or f["value"] <= 0:
                continue
            num, unit = _amount(f["value"])
            span = "quarter" if period == "Q" else "fiscal year"
            out.append({"type": "numeric", "ref": f"XBRL {f['concept']} {f['start']}..{f['end']} {f['accn']}",
                        "text": f"- {LABELS[metric]} for the {span} ended {f['end']} was ${num} {unit}. "
                                f"[fact:{metric}:{period}]"})
    return out


def growth_claims(ticker: str) -> list[dict]:
    out = []
    for metric, period, basis in (("revenue", "Q", "yoy"), ("revenue", "Q", "qoq"), ("revenue", "FY", "yoy"),
                                  ("net_income", "FY", "yoy"), ("operating_income", "Q", "yoy")):
        g = growth(ticker, metric, period, basis)
        if not g or round(abs(g["pct"])) == 0:
            continue
        word = "grew" if g["pct"] >= 0 else "declined"
        scope = "latest quarter" if period == "Q" else "fiscal year"
        out.append({"type": "growth", "ref": f"XBRL {g['cur']['end']} vs {g['prior']['end']}",
                    "text": f"- {LABELS[metric]} {word} {round(abs(g['pct']))}% {BASIS[basis]} ({scope}). "
                            f"[growth:{metric}:{period}:{basis}]"})
    return out


def quote_claims(ticker: str, n: int = 8) -> list[dict]:
    sentences, ref = [], ""
    for path in sorted(FILINGS_DIR.glob(f"{ticker}_10-Q_*.txt")):
        ref, item, tagged = path.name, "", []
        for line in path.read_text(encoding="utf-8").splitlines():
            if m := ITEM_RE.match(line):
                item = m.group(1).upper()
            if "|" in line:
                continue
            for s in re.split(r"(?<=[.!?])\s+", " ".join(line.split())):
                if (60 <= len(s) <= 250 and s[0].isupper() and '"' not in s and re.search(r"\d", s)
                        and re.search(r"%|billion|million", s)
                        and re.search(r"increase|decrease|grew|declin|higher|lower|up |down ", s)):
                    tagged.append((item, s))
        mdna = [s for item, s in tagged if item == "2"]
        sentences = list(dict.fromkeys(mdna or [s for _, s in tagged]))
    if not sentences:
        return []
    step = max(len(sentences) // n, 1)
    return [{"type": "quote", "ref": ref, "text": f'- Management commentary: "{s}" [quote]'}
            for s in sentences[::step][:n]]


def freeform_claims(ticker: str) -> list[dict]:
    """Figure claims written as plain sentences with no source tag."""
    return [{**c, "type": "freeform", "text": re.sub(r"\s*\[fact:[^\]]+\]", "", c["text"])}
            for c in numeric_claims(ticker)[:4]]


def _scale_amount(text: str, factor: float) -> str | None:
    m = re.search(r"\$([\d,]+)(?:\.(\d+))?", text)
    if not m:
        return None
    decimals = len(m.group(2) or "")
    new = float(m.group(0)[1:].replace(",", "")) * factor
    shown = f"{new:,.{decimals}f}" if "," in m.group(1) else f"{new:.{decimals}f}"
    return text.replace(m.group(0), "$" + shown, 1)


def _swap_phrases(text: str, pairs: list[tuple[str, str]]) -> str | None:
    for a, b in pairs:
        if a in text:
            return text.replace(a, b, 1)
    return None


def _metric_period(text: str) -> tuple[str, str] | None:
    if tag := FACT_TAG.search(text):
        return tag.group(1), tag.group(2)
    named = _named_metrics(text)
    return (named[0], "FY" if "fiscal year" in text else "Q") if named else None


def _other_company_value(text: str, other: str) -> str | None:
    mp = _metric_period(text)
    f = lookup(other, *mp) if mp else None
    if not f or f["value"] <= 0:
        return None
    num, unit = _amount(f["value"])
    return re.sub(r"\$[\d,]+(?:\.\d+)?\s*(?:billion|million)", f"${num} {unit}", text, count=1)


def _off_by_rounding(text: str) -> str | None:
    m = re.search(r"\$([\d,]+)(?:\.(\d+))?", text)
    if not m:
        return None
    decimals = len(m.group(2) or "")
    new = float(m.group(0)[1:].replace(",", "")) + 10 ** -decimals
    shown = f"{new:,.{decimals}f}" if "," in m.group(1) else f"{new:.{decimals}f}"
    return text.replace(m.group(0), "$" + shown, 1)


def _wrong_basis_value(text: str, ticker: str) -> str | None:
    """Growth stated with the other basis's percentage (e.g. the yoy figure labelled sequential)."""
    tag = GROWTH_TAG.search(text)
    if not tag or tag.group(2) != "Q":
        return None
    metric, period, basis = tag.groups()
    g = growth(ticker, metric, period, "qoq" if basis == "yoy" else "yoy")
    if not g:
        return None
    return re.sub(r"\d+%", f"{round(abs(g['pct']))}%", text, count=1)


def corrupt(ctype: str, text: str, kind: str, ticker: str = "", other: str = "") -> str | None:
    ctype = "numeric" if ctype == "freeform" else ctype
    if kind == "digit_swap":
        if ctype == "numeric":
            return re.sub(r"\$([\d,]+)", lambda m: "$" + _swap_int(m.group(1)), text, count=1)
        if ctype == "growth":
            return re.sub(r"(\d+)%", lambda m: _swap_int(m.group(1)) + "%", text, count=1)
        return re.sub(r"\d+", lambda m: _swap_int(m.group(0)), text, count=1)
    if kind == "small_change":
        if ctype == "growth":
            return re.sub(r"(\d+)%", lambda m: f"{int(m.group(1)) + 2}%", text, count=1)
        for factor in (1.06, 1.15):
            new = _scale_amount(text, factor)
            if new and new != text:
                return new
    if kind == "wrong_period" and (m := re.search(r"\d{4}-\d{2}-\d{2}", text)):
        return text.replace(m.group(0), str(date.fromisoformat(m.group(0)) - timedelta(days=91)), 1)
    if kind == "unit_slip":
        return _swap_phrases(text, [("billion", "million"), ("million", "billion")])
    if kind == "period_label_swap":
        return _swap_phrases(text, [("for the quarter ended", "for the fiscal year ended"),
                                    ("for the fiscal year ended", "for the quarter ended")])
    if kind == "sign_flip":
        return _swap_phrases(text, [(" grew ", " declined "), (" declined ", " grew ")])
    if kind == "basis_swap":
        return _swap_phrases(text, [("year over year", "sequentially"), ("sequentially", "year over year")])
    if kind == "word_flip":
        return _swap_phrases(text, FLIPS)
    if kind == "paraphrase":
        return _swap_phrases(text, SYNONYMS)
    if kind == "off_by_rounding":
        return _off_by_rounding(text)
    if kind == "metric_label_swap":
        return _swap_phrases(text, [("- Revenue", "- Net income"), ("- Net income", "- Revenue"),
                                    ("- Operating income", "- Revenue")])
    if kind == "other_company_value":
        return _other_company_value(text, other)
    if kind == "wrong_basis_value":
        return _wrong_basis_value(text, ticker)
    return None


def main() -> None:
    GOLD_DIR.mkdir(exist_ok=True)
    tickers = [c["ticker"] for c in load_companies()]
    all_claims = {t: numeric_claims(t) + growth_claims(t) + quote_claims(t) + freeform_claims(t) for t in tickers}
    counters: dict[str, int] = defaultdict(int)
    reviewed = {}  # keep human decisions for claims whose text did not change
    if (GOLD_DIR / "claims.csv").exists():
        with open(GOLD_DIR / "claims.csv", encoding="utf-8") as f:
            reviewed = {(r["claim_id"], r["claim_text"]): r["review_status"] for r in csv.DictReader(f)}
    rows = []
    for n, t in enumerate(tickers):
        claims, planted = all_claims[t], 0
        for i, cl in enumerate(claims):
            bad, kind = None, ""
            if i % 2 == 0:
                options = KINDS[cl["type"]]
                for j in range(len(options)):
                    kind = options[(counters[cl["type"]] + j) % len(options)]
                    if kind == "cross_company":  # a real quote from the next company's filing
                        other = all_claims[tickers[(n + 1) % len(tickers)]]
                        bad = next((x["text"] for x in other if x["type"] == "quote"), None)
                    else:
                        bad = corrupt(cl["type"], cl["text"], kind, ticker=t, other=tickers[(n + 1) % len(tickers)])
                    if bad and bad != cl["text"]:
                        counters[cl["type"]] += j + 1
                        planted += 1
                        break
                    bad = None
            rows.append({"claim_id": f"{t}-{i:02d}", "ticker": t, "type": cl["type"], "claim_text": cl["text"],
                         "source_ref": cl["ref"], "review_status": reviewed.get((f"{t}-{i:02d}", cl["text"]), "unreviewed"),
                         "planted": int(bool(bad)),
                         "corruption": kind if bad else "", "planted_text": bad or ""})
        print(f"{t}: {len(claims)} claims, {planted} planted")
    out = GOLD_DIR / "claims.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"saved {len(rows)} claims -> {out}")


if __name__ == "__main__":
    main()
