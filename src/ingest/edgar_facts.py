"""Load XBRL company facts into a flat SQLite table the Verifier can query directly."""
import sqlite3

from src.config import FACTS_DB, load_companies
from src.ingest.sec_client import sec_get

MIN_END_DATE = "2022-01-01"
FORMS = ("10-K", "10-Q")

SCHEMA = """
CREATE TABLE IF NOT EXISTS facts (
    ticker TEXT, concept TEXT, value REAL, unit TEXT,
    start TEXT, end TEXT, fy INTEGER, fp TEXT, form TEXT, filed TEXT, accn TEXT
);
CREATE INDEX IF NOT EXISTS idx_facts ON facts (ticker, concept, end);
"""


def fetch_rows(company: dict) -> list[tuple]:
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{company['cik']}.json"
    data = sec_get(url).json()
    rows = []
    for concept, body in data.get("facts", {}).get("us-gaap", {}).items():
        for unit, entries in body.get("units", {}).items():
            for e in entries:
                if e.get("form") not in FORMS or e["end"] < MIN_END_DATE:
                    continue
                rows.append((
                    company["ticker"], concept, e["val"], unit,
                    e.get("start"), e["end"], e.get("fy"), e.get("fp"),
                    e["form"], e.get("filed"), e.get("accn"),
                ))
    return rows


def main() -> None:
    FACTS_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(FACTS_DB)
    con.executescript(SCHEMA)
    tickers = [c["ticker"] for c in load_companies()]
    con.execute(f"DELETE FROM facts WHERE ticker NOT IN ({','.join('?' * len(tickers))})", tickers)
    for c in load_companies():
        rows = fetch_rows(c)
        con.execute("DELETE FROM facts WHERE ticker = ?", (c["ticker"],))
        con.executemany("INSERT INTO facts VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        con.commit()
        print(f"{c['ticker']}: {len(rows)} facts")
    con.close()


if __name__ == "__main__":
    main()
