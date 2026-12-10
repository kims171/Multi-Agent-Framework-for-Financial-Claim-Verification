"""Baseline vs. multi-agent pipeline on every company: claim-level metrics, latency and estimated cost."""
import csv
import os
import statistics
import time

from src.baseline import run_baseline
from src.config import REPORTS_DIR, load_companies
from src.estimate_cost import PRICE_IN, PRICE_OUT
from src.graph import build
from src.llm import USAGE, reset_usage
from src.metrics import score_report


def _measure(fn):
    reset_usage()
    start = time.perf_counter()
    result = fn()
    usage = dict(USAGE)
    cost = usage["in_chars"] / 4 / 1e6 * PRICE_IN + usage["out_chars"] / 4 / 1e6 * PRICE_OUT
    return result, {"seconds": time.perf_counter() - start, "llm_calls": usage["calls"], "est_cost_usd": cost}


def main() -> None:
    fake = os.getenv("LLM_BACKEND", "fake").lower() != "claude"
    if fake:
        print("*** FAKE LLM BACKEND: this only checks the harness. The numbers are NOT results. ***\n")
    graph = build()
    rows = []
    for c in load_companies():
        t = c["ticker"]
        report, base_cost = _measure(lambda: run_baseline(t))
        state, pipe_cost = _measure(lambda: graph.invoke({"ticker": t, "revisions": 0, "issues": []}))
        rows.append({"ticker": t, "system": "baseline", "backend": "fake" if fake else "claude",
                     **score_report(t, report), **base_cost})
        rows.append({"ticker": t, "system": "pipeline", "backend": "fake" if fake else "claude",
                     **score_report(t, state["draft"], state["results"]), **pipe_cost})
        print(t, "done", flush=True)

    out = REPORTS_DIR / "comparison.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    metrics = ["claims", "citation_rate", "citation_precision", "factual_accuracy", "contradicted", "unverifiable",
               "seconds", "llm_calls", "est_cost_usd"]
    print(f"\n{'metric (mean per report)':26} {'baseline':>10} {'pipeline':>10}")
    for m in metrics:
        vals = {s: statistics.mean(r[m] for r in rows if r["system"] == s) for s in ("baseline", "pipeline")}
        print(f"{m:26} {vals['baseline']:10.3f} {vals['pipeline']:10.3f}")
    print(f"\nsaved {out}")


if __name__ == "__main__":
    main()
