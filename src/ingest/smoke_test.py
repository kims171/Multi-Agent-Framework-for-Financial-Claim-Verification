"""Print latest-quarter and latest-year figures per company from the fact table."""
import sqlite3

from src.config import FACTS_DB, load_companies
from src.ingest.facts_lookup import lookup


def fmt(f: dict | None) -> str:
    return "None" if f is None else f"{f['value']:,.2f} ({f['start']}..{f['end']}, {f['form']})"


def main() -> None:
    con = sqlite3.connect(FACTS_DB)
    for c in load_companies():
        for metric in ("revenue", "net_income"):
            for period in ("Q", "FY"):
                print(f"{c['ticker']:5} {metric:10} {period:2}", fmt(lookup(c["ticker"], metric, period, con)))


if __name__ == "__main__":
    main()
