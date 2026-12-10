"""Measure the Verifier against the planted-error gold claims (RQ2): precision and recall on corrupted claims."""
import csv
import sys
from collections import defaultdict

from src.gold import GOLD_DIR
from src.verifier import verify


def main() -> None:
    with open(GOLD_DIR / "claims.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if "--confirmed-only" in sys.argv:  # only claims a human checked against the filing
        rows = [r for r in rows if r["review_status"] == "confirmed"]
        print(f"using {len(rows)} confirmed claims")
    if "--handwritten-only" in sys.argv:  # independent errors you wrote, scored against every clean claim
        from src.handwritten import load

        by_id = {r["claim_id"]: r for r in rows}
        written = [{**by_id[h["claim_id"]], "planted": "1", "corruption": "handwritten",
                    "planted_text": h["handwritten_error_text"]} for h in load() if h["claim_id"] in by_id]
        rows = [{**r, "planted": "0", "corruption": "", "planted_text": ""} for r in rows] + written
        print(f"{len(written)} hand-written errors against {len(by_id)} clean claims")
    if not rows:
        print("no claims to evaluate")
        return
    out = []
    for r in rows:
        planted = r["planted"] == "1"
        res = verify(r["ticker"], r["planted_text"] if planted else r["claim_text"])
        verdict = res[0]["verdict"] if res else "no_claim_found"
        out.append({**r, "verdict": verdict, "flagged": int(verdict != "verified"),
                    "detail": res[0]["detail"] if res else ""})
    with open(GOLD_DIR / "eval_results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)

    def scores(subset: list[dict]) -> str:
        tp = sum(r["planted"] == "1" and r["flagged"] for r in subset)
        fp = sum(r["planted"] == "0" and r["flagged"] for r in subset)
        fn = sum(r["planted"] == "1" and not r["flagged"] for r in subset)
        p, rec = tp / (tp + fp) if tp + fp else float("nan"), tp / (tp + fn) if tp + fn else float("nan")
        return f"planted={tp + fn:3d} clean={len(subset) - tp - fn:3d}  TP={tp} FP={fp} FN={fn}  precision={p:.2f} recall={rec:.2f}"

    print("ALL     ", scores(out))
    by_type = defaultdict(list)
    for r in out:
        by_type[r["type"]].append(r)
    for t, subset in by_type.items():
        print(f"{t:8}", scores(subset))
    by_kind = defaultdict(list)
    for r in out:
        if r["planted"] == "1":
            by_kind[f"{r['type']}/{r['corruption']}"].append(r)
    print("recall by corruption kind:")
    for k, subset in sorted(by_kind.items()):
        print(f"  {k:28} {sum(r['flagged'] for r in subset)}/{len(subset)} caught")
    for r in out:
        if (r["planted"] == "1") != bool(r["flagged"]):
            print("MISMATCH", r["claim_id"], r["type"], r["corruption"], "->", r["verdict"], "|", r["detail"][:120])


if __name__ == "__main__":
    main()
