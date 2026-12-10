"""Download the latest 10-K and 10-Q per company as plain text."""
import re

from bs4 import BeautifulSoup

from src.config import FILINGS_DIR, load_companies
from src.ingest.sec_client import sec_get

BLOCK_TAGS = ["p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6"]
_ATTACH_LEFT = ("%", ")", "%)")
_ATTACH_RIGHT = ("$", "(", "$(")


def latest_filings(cik: str) -> dict[str, dict]:
    recent = sec_get(f"https://data.sec.gov/submissions/CIK{cik}.json").json()["filings"]["recent"]
    found: dict[str, dict] = {}
    for i, form in enumerate(recent["form"]):
        if form in ("10-K", "10-Q") and form not in found:  # list is newest-first
            found[form] = {k: recent[k][i] for k in ("accessionNumber", "primaryDocument", "filingDate")}
    return found


def _row_text(cells: list[str]) -> str:
    out: list[str] = []
    for t in cells:
        if not t:
            continue
        if out and t in _ATTACH_LEFT:
            out[-1] += t
        elif out and out[-1] in _ATTACH_RIGHT:
            out[-1] += t
        else:
            out.append(t)
    return " | ".join(out)


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "ix:header"]):
        tag.decompose()
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = [" ".join(td.get_text(" ", strip=True).split()) for td in tr.find_all(["td", "th"])]
            if text := _row_text(cells):
                rows.append(text)
        table.replace_with("\n" + "\n".join(rows) + "\n")
    for tag in soup.find_all(BLOCK_TAGS):
        tag.insert_after("\n")
    lines = (re.sub(r"[ \t\xa0]+", " ", ln).strip() for ln in soup.get_text().splitlines())
    return "\n".join(ln for ln in lines if ln)


def main() -> None:
    universe = {c["ticker"] for c in load_companies()}
    for old in FILINGS_DIR.glob("*.txt"):
        if old.name.split("_")[0] not in universe:
            old.unlink()
            print(f"removed {old.name} (not in universe)")
    for c in load_companies():
        for form, f in latest_filings(c["cik"]).items():
            out = FILINGS_DIR / f"{c['ticker']}_{form}_{f['filingDate']}_{f['accessionNumber']}.txt"
            for old in FILINGS_DIR.glob(f"{c['ticker']}_{form}_*.txt"):
                if old != out:  # keep only the latest filing per form
                    old.unlink()
                    print(f"removed superseded {old.name}")
            if out.exists():
                continue
            url = (
                f"https://www.sec.gov/Archives/edgar/data/{int(c['cik'])}/"
                f"{f['accessionNumber'].replace('-', '')}/{f['primaryDocument']}"
            )
            out.write_text(html_to_text(sec_get(url).text), encoding="utf-8")
            print(f"saved {out.name}")


if __name__ == "__main__":
    main()
