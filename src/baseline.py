"""Single-prompt baseline: one LLM call over the same retrieved material as the pipeline, with no verification."""
import sys

from src.agents import DRAFT_SYSTEM, State, draft_prompt, retrieval, sentiment
from src.config import REPORTS_DIR
from src.llm import get_llm


def run_baseline(ticker: str) -> str:
    state: State = {"ticker": ticker}
    state.update(retrieval(state))
    state.update(sentiment(state))
    report = get_llm().complete(DRAFT_SYSTEM, draft_prompt(state))
    out = REPORTS_DIR / "baseline"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{ticker}.md").write_text(report, encoding="utf-8")
    return report


if __name__ == "__main__":
    print(run_baseline((sys.argv[1] if len(sys.argv) > 1 else "NVDA").upper()))
