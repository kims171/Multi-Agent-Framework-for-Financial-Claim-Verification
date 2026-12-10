"""Exact-match fact lookup over the XBRL fact table (used by the Verifier for numeric claims)."""
import sqlite3
from datetime import date

from src.config import FACTS_DB

METRICS = {
    "revenue": (
        ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
         "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
         "RevenuesNetOfInterestExpense"),
        "USD",
    ),
    "net_income": (("NetIncomeLoss",), "USD"),
    "operating_income": (("OperatingIncomeLoss",), "USD"),
    "eps_diluted": (("EarningsPerShareDiluted",), "USD/shares"),
}

# Duration in days that identifies a single quarter vs. a full fiscal year.
# FY is limited to 10-K because 10-Qs can also report trailing-twelve-month values.
PERIOD_DAYS = {"Q": (80, 100, "10-Q"), "FY": (350, 380, "10-K")}


def lookup(ticker: str, metric: str, period: str = "Q", con: sqlite3.Connection | None = None):
    """Return the most recent single-quarter ("Q") or full-year ("FY") fact, or None."""
    concepts, unit = METRICS[metric]
    lo, hi, form = PERIOD_DAYS[period]
    own = con is None
    con = con or sqlite3.connect(FACTS_DB)
    marks = ",".join("?" * len(concepts))
    row = con.execute(
        f"SELECT concept, value, unit, start, end, fy, fp, form, accn FROM facts "
        f"WHERE ticker=? AND unit=? AND concept IN ({marks}) AND start IS NOT NULL "
        f"AND form=? AND julianday(end) - julianday(start) BETWEEN ? AND ? "
        f"ORDER BY end DESC, filed DESC LIMIT 1",
        (ticker, unit, *concepts, form, lo, hi),
    ).fetchone()
    if own:
        con.close()
    if row is None:
        return None
    return dict(zip(("concept", "value", "unit", "start", "end", "fy", "fp", "form", "accn"), row))


def _series(ticker: str, metric: str, period: str, con: sqlite3.Connection) -> list[dict]:
    """All single-period facts for a metric, newest first, one row per period end (latest filing wins)."""
    concepts, unit = METRICS[metric]
    lo, hi, form = PERIOD_DAYS[period]
    marks = ",".join("?" * len(concepts))
    rows = con.execute(
        f"SELECT concept, value, unit, start, end, fy, fp, form, accn FROM facts "
        f"WHERE ticker=? AND unit=? AND concept IN ({marks}) AND start IS NOT NULL "
        f"AND form=? AND julianday(end) - julianday(start) BETWEEN ? AND ? "
        f"ORDER BY end DESC, filed DESC",
        (ticker, unit, *concepts, form, lo, hi),
    ).fetchall()
    seen: dict[str, dict] = {}
    for r in rows:
        seen.setdefault(r[4], dict(zip(("concept", "value", "unit", "start", "end", "fy", "fp", "form", "accn"), r)))
    return list(seen.values())


def series(ticker: str, metric: str, period: str = "Q") -> list[dict]:
    """Public wrapper: all single-period facts for a metric, newest first."""
    con = sqlite3.connect(FACTS_DB)
    try:
        return _series(ticker, metric, period, con)
    finally:
        con.close()


def growth(ticker: str, metric: str, period: str = "Q", basis: str = "yoy"):
    """Percent change of the latest period vs. the prior year ("yoy") or the prior quarter ("qoq")."""
    con = sqlite3.connect(FACTS_DB)
    try:
        series = _series(ticker, metric, period, con)
    finally:
        con.close()
    if len(series) < 2 or (basis == "qoq" and period != "Q"):
        return None
    cur = series[0]
    for prior in series[1:]:
        gap = (date.fromisoformat(cur["end"]) - date.fromisoformat(prior["end"])).days
        if (basis == "yoy" and abs(gap - 365) <= 15) or (basis == "qoq" and 70 <= gap <= 110):
            if prior["value"] > 0 and cur["value"] > 0:
                return {"pct": (cur["value"] / prior["value"] - 1) * 100, "cur": cur, "prior": prior}
            return None
    return None


if __name__ == "__main__":
    import sys

    print(lookup(sys.argv[1].upper(), sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "Q"))
