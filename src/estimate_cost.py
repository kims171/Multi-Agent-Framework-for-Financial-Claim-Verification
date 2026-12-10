"""Estimate Claude API cost for the baseline and the multi-agent pipeline from the real retrieved context sizes."""
from src.config import load_companies
from src.retrieval import search

# Assumed Sonnet-class pricing in USD per million tokens; check the current price list before relying on this.
PRICE_IN, PRICE_OUT = 3.0, 15.0
CHARS_PER_TOKEN = 4
DEV_RUNS = 5  # full re-runs while developing and debugging
MAX_DRAFTS = 3  # initial draft plus two revisions

CONTEXT_QUERIES = [
    ("revenue growth drivers", "10-Q", "2", 6), ("liquidity and capital resources", "10-Q", "2", 4),
    ("risk factors", "10-K", "1A", 6), ("business overview and strategy", "10-K", "1", 4),
]


def tokens(chars: int) -> int:
    return chars // CHARS_PER_TOKEN


def cost(tok_in: int, tok_out: int) -> float:
    return tok_in / 1e6 * PRICE_IN + tok_out / 1e6 * PRICE_OUT


def main() -> None:
    DRAFT_OUT, REPORT_TOK = 1800, 1800
    totals = {"baseline": 0.0, "pipeline": 0.0, "judge": 0.0}
    print(f"{'ticker':6} {'context tok':>11} {'baseline $':>11} {'pipeline $':>11} {'judge $':>8}")
    for c in load_companies():
        ctx_chars = sum(len(h["text"]) for q, form, item, k in CONTEXT_QUERIES
                        for h in search(q, ticker=c["ticker"], form=form, item=item, k=k))
        ctx = tokens(ctx_chars) + 400  # plus instructions and facts
        mdna = tokens(sum(len(h["text"]) for h in search("revenue growth drivers", ticker=c["ticker"],
                                                         form="10-Q", item="2", k=6)))
        baseline = cost(ctx, DRAFT_OUT)
        pipeline = (cost(mdna + 300, 400)  # sentiment extraction
                    + MAX_DRAFTS * (cost(ctx + 300, DRAFT_OUT)  # drafting and revisions
                                    + cost(REPORT_TOK + 300, 800)))  # LLM claim extraction per draft
        judge = 2 * cost(REPORT_TOK + 1200, 400)  # rubric scoring of baseline and pipeline reports
        for k, v in zip(totals, (baseline, pipeline, judge)):
            totals[k] += v
        print(f"{c['ticker']:6} {ctx:11,d} {baseline:11.3f} {pipeline:11.3f} {judge:8.3f}")
    one_run = sum(totals.values())
    print(f"\nOne full evaluation run (10 companies): ${one_run:.2f}  "
          f"(baseline ${totals['baseline']:.2f}, pipeline ${totals['pipeline']:.2f}, judge ${totals['judge']:.2f})")
    print(f"With {DEV_RUNS} development runs: ${one_run * DEV_RUNS:.2f}")
    print(f"Assumptions: ${PRICE_IN}/M input, ${PRICE_OUT}/M output, {CHARS_PER_TOKEN} chars/token, "
          f"worst case {MAX_DRAFTS} drafts per report.")


if __name__ == "__main__":
    main()
