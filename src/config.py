import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
FILINGS_DIR = DATA_DIR / "filings"
FACTS_DB = DATA_DIR / "facts.db"
CHROMA_DIR = DATA_DIR / "chroma"
REPORTS_DIR = ROOT / "reports"

SEC_USER_AGENT = os.getenv("SEC_USER_AGENT", "")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-5")

for _d in (FILINGS_DIR, CHROMA_DIR, REPORTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def load_companies() -> list[dict]:
    with open(ROOT / "companies.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)["companies"]
