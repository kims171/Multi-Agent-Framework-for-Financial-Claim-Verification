"""Run the pipeline for every company in companies.yaml and print a summary table."""
import csv
import time
import traceback

from src.config import REPORTS_DIR, load_companies
from src.graph import build


def main() -> None:
    graph = build()
    rows = []
    for c in load_companies():
        t0 = time.time()
        try:
            s = graph.invoke({"ticker": c["ticker"], "revisions": 0, "issues": []})
            first, last = s["history"][0], s["history"][-1]
            row = {"ticker": c["ticker"], "claims": last["claims"],
                   "draft0_flagged": first["contradicted"] + first["unverifiable"],
                   "final_verified": last["verified"], "final_contradicted": last["contradicted"],
                   "final_unverifiable": last["unverifiable"], "revisions": s["revisions"],
                   "seconds": round(time.time() - t0, 1)}
        except Exception:
            traceback.print_exc()
            row = {"ticker": c["ticker"], "claims": "ERROR"}
        rows.append(row)
        print(row, flush=True)
    out = REPORTS_DIR / "multiagent" / "summary.csv"
    keys = sorted({k for r in rows for k in r}, key=lambda k: list(rows[0]).index(k) if k in rows[0] else 99)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    print(f"saved {out}")


if __name__ == "__main__":
    main()
