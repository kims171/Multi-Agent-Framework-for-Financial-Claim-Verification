"""Report-level metrics. Verdicts come from the automated Verifier, so these are proxies, not human judgments."""
import re

from src.verifier import verify

CITED = re.compile(r"\[(fact|growth):|\[quote\]")


def score_report(ticker: str, report: str, results: list[dict] | None = None) -> dict:
    results = verify(ticker, report) if results is None else results
    n = len(results)
    cited = [r for r in results if CITED.search(r["claim"])]

    def verified(rows: list[dict]) -> int:
        return sum(r["verdict"] == "verified" for r in rows)

    return {
        "claims": n,
        "citation_rate": len(cited) / n if n else float("nan"),
        "citation_precision": verified(cited) / len(cited) if cited else float("nan"),
        "factual_accuracy": verified(results) / n if n else float("nan"),
        "contradicted": sum(r["verdict"] == "contradicted" for r in results),
        "unverifiable": sum(r["verdict"] == "unverifiable" for r in results),
    }
