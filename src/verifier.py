"""Verifier: extracts claims from a draft and checks each against source data (no LLM involved yet)."""
import difflib
import re
from functools import cache

from src.config import FILINGS_DIR
from src.ingest.facts_lookup import growth, lookup, series

FACT_TAG = re.compile(r"\[fact:(\w+):(Q|FY)\]")
GROWTH_TAG = re.compile(r"\[growth:(\w+):(Q|FY):(yoy|qoq)\]")
AMOUNT = re.compile(r"\$([\d,]+(?:\.(\d+))?)\s*(billion|million)", re.IGNORECASE)
PERCENT = re.compile(r"\d+(?:\.\d+)?%")
QUOTE = re.compile(r'"([^"]{20,})"')
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
SCALE = {"billion": 1e9, "million": 1e6}
METRIC_WORDS = {"revenue": r"revenue|net sales", "net_income": r"net income|net earnings",
                "operating_income": r"operating income"}
GROWTH_WORDS = r"grew|grow|increase|rose|up \d|declin|decreas|fell|down \d"


def _norm(s: str) -> str:
    return " ".join(s.split())


@cache
def _filing_text(ticker: str) -> list[tuple[str, str]]:
    return [(p.name, _norm(p.read_text(encoding="utf-8"))) for p in FILINGS_DIR.glob(f"{ticker}_*.txt")]


@cache
def _sentences(ticker: str) -> list[tuple[str, str, frozenset]]:
    out = []
    for name, text in _filing_text(ticker):
        for s in re.split(r"(?<=[.!?])\s+", text):
            if 20 <= len(s) <= 800:
                out.append((name, s, frozenset(s.lower().split())))
    return out


def extract_claims(draft: str) -> list[dict]:
    claims = []
    for line in draft.splitlines():
        if not line.startswith("- "):
            continue
        if q := QUOTE.search(line):
            claims.append({"type": "quote", "text": line, "quote": q.group(1)})
        elif g := GROWTH_TAG.search(line):
            claims.append({"type": "growth", "text": line, "tag": g})
        elif AMOUNT.search(line) and not FACT_TAG.search(line):
            claims.append({"type": "freeform_amount", "text": line})
        elif PERCENT.search(line) and not AMOUNT.search(line):
            claims.append({"type": "freeform_percent", "text": line})
        elif AMOUNT.search(line):
            claims.append({"type": "numeric", "text": line, "tag": FACT_TAG.search(line)})
    return claims


def _named_metrics(text: str) -> list[str]:
    text = re.sub(r"\[[^\]]*\]", "", text)  # the source tag itself names the metric
    return [k for k, pat in METRIC_WORDS.items() if re.search(pat, text, re.IGNORECASE)]


def _verify_freeform_amount(ticker: str, claim: dict) -> tuple[str, str]:
    """Untagged figure: it must equal some period's XBRL value of the metric the sentence names."""
    text = claim["text"]
    m = AMOUNT.search(text)
    stated, decimals, scale = float(m.group(1).replace(",", "")), len(m.group(2) or ""), SCALE[m.group(3).lower()]
    named = _named_metrics(text)
    if not named:
        return "unverifiable", "no metric named, so the figure cannot be tied to a source fact"
    cands = [f for metric in named for period in ("Q", "FY") for f in series(ticker, metric, period)[:12]]
    if d := DATE.search(text):
        cands = [f for f in cands if f["end"] == d.group(0)]
        if not cands:
            return "unverifiable", f"no XBRL fact for a period ending {d.group(0)}"
    for f in cands:
        if abs(round(f["value"] / scale, decimals) - stated) < 1e-9:
            return "verified", f"matches XBRL {f['concept']} {f['start']}..{f['end']} ({f['accn']})"
    if not cands:
        return "unverifiable", "no XBRL facts for the named metric"
    best = min(cands, key=lambda f: abs(f["value"] / scale - stated))
    return "contradicted", (f"no {'/'.join(named)} fact equals {stated:,.{decimals}f}; closest is "
                            f"{best['value'] / scale:,.{decimals}f} ({best['start']}..{best['end']})")


def _verify_freeform_percent(ticker: str, claim: dict) -> tuple[str, str]:
    """Untagged percentage: only checked when it states growth in a named metric."""
    text = claim["text"]
    named = _named_metrics(text)
    if not named or not re.search(GROWTH_WORDS, text, re.IGNORECASE):
        return "unverifiable", "no growth in a named metric, so the percentage cannot be tied to a source"
    m = PERCENT.search(text)
    stated = float(m.group(0).rstrip("%"))
    decimals = len(m.group(0).rstrip("%").partition(".")[2])
    if re.search(r"declin|decreas|fell|down", text, re.IGNORECASE):
        stated = -stated
    computed = [g["pct"] for metric in named for period, basis in (("Q", "yoy"), ("Q", "qoq"), ("FY", "yoy"))
                if (g := growth(ticker, metric, period, basis))]
    if not computed:
        return "unverifiable", "growth cannot be computed from the XBRL data"
    if any(abs(round(p, decimals) - stated) < 1e-9 for p in computed):
        return "verified", "matches computed growth " + ", ".join(f"{p:.1f}%" for p in computed)
    return "contradicted", f"stated {stated:g}% but computed growth is " + ", ".join(f"{p:.1f}%" for p in computed)


def _label_conflict(text: str, period: str, basis: str | None = None, metric: str | None = None) -> str | None:
    """Wording that contradicts the source tag the claim cites."""
    named = _named_metrics(text)
    if metric and named and metric not in named:
        return f"text names {'/'.join(named)} but the cited fact is {metric}"
    if period == "FY" and re.search(r"for the quarter|latest quarter", text):
        return "text says quarter but the cited fact is a fiscal year"
    if period == "Q" and re.search(r"for the fiscal year|\(fiscal year\)", text):
        return "text says fiscal year but the cited fact is a quarter"
    if basis == "yoy" and "sequentially" in text:
        return "text says sequential but the cited growth is year over year"
    if basis == "qoq" and "year over year" in text:
        return "text says year over year but the cited growth is sequential"
    return None


def _verify_numeric(ticker: str, claim: dict) -> tuple[str, str]:
    tag = claim["tag"]
    if tag is None:
        return "unverifiable", "no source cited for this figure"
    fact = lookup(ticker, tag.group(1), tag.group(2))
    if fact is None:
        return "unverifiable", "no matching XBRL fact"
    src = f"XBRL {fact['concept']} {fact['start']}..{fact['end']} ({fact['accn']})"
    if why := _label_conflict(claim["text"], tag.group(2), metric=tag.group(1)):
        return "contradicted", f"{why}; {src}"
    if (d := DATE.search(claim["text"])) and d.group(0) != fact["end"]:
        return "contradicted", f"period is {fact['end']}, not {d.group(0)}; {src}"
    m = AMOUNT.search(claim["text"])
    stated, decimals, scale = float(m.group(1).replace(",", "")), len(m.group(2) or ""), SCALE[m.group(3).lower()]
    expected = round(fact["value"] / scale, decimals)
    if abs(expected - stated) < 1e-9:
        return "verified", src
    return "contradicted", f"filing reports {expected:,.{decimals}f} (stated {stated:,.{decimals}f}); {src}"


def _verify_growth(ticker: str, claim: dict) -> tuple[str, str]:
    metric, period, basis = claim["tag"].groups()
    g = growth(ticker, metric, period, basis)
    if g is None:
        return "unverifiable", "prior period not available in XBRL data"
    m = PERCENT.search(claim["text"])
    if why := _label_conflict(claim["text"], period, basis, metric):
        return "contradicted", why
    stated = float(m.group(0).rstrip("%"))
    if re.search(r"declin|decreas|fell|down|drop", claim["text"], re.IGNORECASE):
        stated = -stated
    decimals = len(m.group(0).rstrip("%").partition(".")[2])
    expected = round(g["pct"], decimals)
    src = f"{g['cur']['value']:,.0f} (end {g['cur']['end']}) vs {g['prior']['value']:,.0f} (end {g['prior']['end']})"
    if abs(expected - stated) < 1e-9:
        return "verified", f"{basis} growth {g['pct']:.2f}%: {src}"
    return "contradicted", f"{basis} growth is {expected:.{decimals}f}% (stated {stated:.{decimals}f}%): {src}"


def _verify_quote(ticker: str, claim: dict) -> tuple[str, str]:
    quote = _norm(claim["quote"])
    for name, text in _filing_text(ticker):
        if quote in text:
            return "verified", f"exact match in {name}"
    qtok = set(quote.lower().split())
    # Prefilter by length and shared words so the fuzzy match only runs on a few sentences.
    cands = {s: name for name, s, toks in _sentences(ticker)
             if 0.7 * len(quote) <= len(s) <= 1.4 * len(quote) and len(qtok & toks) >= 0.7 * len(qtok)}
    close = difflib.get_close_matches(quote, list(cands), n=1, cutoff=0.9)
    if close:
        return "contradicted", f"quote altered; source reads: \"{close[0]}\" ({cands[close[0]]})"
    return "unverifiable", "no matching text in filings"


def verify(ticker: str, draft: str) -> list[dict]:
    results = []
    for c in extract_claims(draft):
        check = {"quote": _verify_quote, "growth": _verify_growth, "freeform_amount": _verify_freeform_amount,
                 "freeform_percent": _verify_freeform_percent}.get(c["type"], _verify_numeric)
        verdict, detail = check(ticker, c)
        results.append({"type": c["type"], "claim": c["text"], "verdict": verdict, "detail": detail})
    return results
