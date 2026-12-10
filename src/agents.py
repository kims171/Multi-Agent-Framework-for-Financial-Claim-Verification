"""Agent nodes for the LangGraph pipeline."""
import json
import re
from typing import TypedDict

from src.ingest.facts_lookup import growth, lookup
from src.llm import get_llm
from src.retrieval import search
from src.verifier import verify

MAX_REVISIONS = 2
DRAFT_SYSTEM = "You are an equity research analyst. Use only the supplied facts, growth figures and quotes."
FORMAT_RULES = (
    "Write a short equity research report in markdown with sections 'Financial Highlights' and "
    "'Qualitative Outlook'. Put every factual claim on its own line starting with '- '. "
    "Cite figures with [fact:<metric>:<Q|FY>] and growth rates with [growth:<metric>:<Q|FY>:<yoy|qoq>]. "
    "Quote management only verbatim from <QUOTES>, in straight double quotes, followed by [quote]. "
    "State amounts as '$X.X billion' and give the period end date. Do not state any figure you cannot cite."
)


class State(TypedDict, total=False):
    ticker: str
    facts: dict
    growth: dict
    quotes: list
    draft: str
    results: list
    issues: list
    revisions: int
    history: list


def retrieval(state: State) -> dict:
    """Structured XBRL facts as (metric, value, period) lookups."""
    facts = {}
    for metric in ("revenue", "net_income"):
        for period in ("Q", "FY"):
            if f := lookup(state["ticker"], metric, period):
                facts[f"{metric}_{period}"] = f
    growths = {}
    for period, basis in (("Q", "yoy"), ("Q", "qoq"), ("FY", "yoy")):
        if g := growth(state["ticker"], "revenue", period, basis):
            growths[f"revenue_{period}_{basis}"] = g["pct"]
    return {"facts": facts, "growth": growths}


def sentiment(state: State) -> dict:
    """Qualitative text; uses the 10-Q MD&A as the source (the proposal's fallback to transcripts)."""
    hits = search("revenue growth drivers", ticker=state["ticker"], form="10-Q", item="2", k=3)
    if not hits:  # some filings use Item headings the indexer did not tag
        hits = search("revenue growth drivers", ticker=state["ticker"], form="10-Q", k=3)
    prose = [ln for h in hits for ln in h["text"].splitlines() if "|" not in ln]  # skip table rows
    sentences = [s for ln in prose for s in re.split(r"(?<=[.!?])\s+", " ".join(ln.split()))]
    quotes = [s for s in sentences if "%" in s and "revenue" in s.lower() and 40 < len(s) < 300 and s[0].isupper()]
    return {"quotes": list(dict.fromkeys(quotes))}


def draft_prompt(state: State, issues: list | None = None) -> str:
    """Prompt used by both the Drafting Agent and the single-prompt baseline (identical inputs)."""
    issues = issues or []
    facts = {k: {"value": v["value"], "end": v["end"]} for k, v in state["facts"].items()}
    return (f"<TICKER>{json.dumps(state['ticker'])}</TICKER><FACTS>{json.dumps(facts)}</FACTS>"
            f"<GROWTH>{json.dumps(state['growth'])}</GROWTH>"
            f"<QUOTES>{json.dumps(state['quotes'])}</QUOTES>"
            f"<ISSUES>{json.dumps([i['claim'] + ' -> ' + i['detail'] for i in issues])}</ISSUES>\n"
            + FORMAT_RULES + ("\nFix the listed issues and keep everything else." if issues else ""))


def drafting(state: State) -> dict:
    issues = state.get("issues", [])
    draft = get_llm().complete(DRAFT_SYSTEM, draft_prompt(state, issues))
    return {"draft": draft, "revisions": state.get("revisions", 0) + (1 if issues else 0)}


def verifier(state: State) -> dict:
    results = verify(state["ticker"], state["draft"])
    counts = {v: sum(r["verdict"] == v for r in results) for v in ("verified", "contradicted", "unverifiable")}
    entry = {"draft_round": state.get("revisions", 0), "claims": len(results), **counts}
    return {"results": results, "issues": [r for r in results if r["verdict"] != "verified"],
            "history": state.get("history", []) + [entry]}


def route(state: State) -> str:
    return "drafting" if state["issues"] and state["revisions"] < MAX_REVISIONS else "finalize"
