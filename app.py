"""Demo: browse cached pipeline reports, baseline vs. pipeline metrics and the Verifier evaluation.

Run: streamlit run app.py   (cached data only; no API calls)
"""
import csv
import json
from collections import defaultdict

import pandas as pd
import streamlit as st

from src.config import REPORTS_DIR, ROOT, load_companies
from src.verifier import verify

GOLD = ROOT / "gold"


def esc(text: str) -> str:
    return text.replace("$", "\\$")


VERDICTS = ["verified", "contradicted", "unverifiable"]


def show_claims(results: list[dict], shown: list[str] | None = None) -> None:
    counts = {v: sum(r["verdict"] == v for r in results) for v in VERDICTS}
    st.caption(" · ".join(f"{v}: {n}" for v, n in counts.items()))
    for r in results:
        if shown is not None and r["verdict"] not in shown:
            continue
        body = esc(r["claim"].removeprefix("- "))
        {"verified": st.success, "contradicted": st.error, "unverifiable": st.warning}[r["verdict"]](
            f"**{r['verdict'].upper()}** — {body}")
        st.caption(esc(r["detail"]))


st.set_page_config(page_title="Verified equity research", layout="wide")
st.title("Multi-agent equity research with claim verification")
tab_report, tab_compare, tab_eval = st.tabs(["Company report", "Baseline vs. pipeline", "Verifier evaluation"])

with tab_report:
    ticker = st.selectbox("Company", [c["ticker"] for c in load_companies()])
    path = REPORTS_DIR / "multiagent" / f"{ticker}.json"
    if not path.exists():
        st.warning("No cached report. Run `python -m src.run_all` first.")
    else:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["llm_backend"] != "claude":
            st.info("This report was written by a scripted stand-in for the Drafting Agent. The XBRL lookups, "
                    "filing text and Verifier are real; the drafting errors are planted to exercise the Verifier.")
        shown = st.multiselect("Show verdicts", VERDICTS, default=VERDICTS)
        left, right = st.columns(2)
        with left:
            st.subheader("Multi-agent pipeline (final draft)")
            show_claims(data["results"], shown)
            st.markdown("**Revision history**")
            st.dataframe(pd.DataFrame(data["history"]), hide_index=True)
        with right:
            st.subheader("Single-prompt baseline (no verification)")
            base = REPORTS_DIR / "baseline" / f"{ticker}.md"
            if base.exists():
                show_claims(verify(ticker, base.read_text(encoding="utf-8")), shown)
            else:
                st.caption("No baseline report cached.")
        with st.expander("Raw draft"):
            st.code(data["draft"], language="markdown")

with tab_compare:
    path = REPORTS_DIR / "comparison.csv"
    if not path.exists():
        st.warning("Run `python -m src.compare` first.")
    else:
        df = pd.read_csv(path)
        if (df["backend"] != "claude").any():
            st.warning("These numbers come from the scripted stand-in LLM. They test the harness only and are not "
                       "results.")
        metrics = ["claims", "citation_rate", "citation_precision", "factual_accuracy", "contradicted",
                   "unverifiable", "seconds", "llm_calls", "est_cost_usd"]
        st.dataframe(df.groupby("system")[metrics].mean().T.round(3))
        st.caption("Mean per report over the company universe. Accuracy and precision are Verifier-based proxies.")
        st.markdown("**Factual accuracy by company**")
        st.dataframe(df.pivot(index="ticker", columns="system", values="factual_accuracy").round(2))
        st.download_button("Download comparison.csv", df.to_csv(index=False), "comparison.csv", "text/csv")

with tab_eval:
    path = GOLD / "eval_results.csv"
    if not path.exists():
        st.warning("Run `python -m src.gold` then `python -m src.eval_verifier` first.")
    else:
        with open(path, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        status = defaultdict(int)
        for r in rows:
            status[r["review_status"]] += 1
        reviewed = status["confirmed"] + status["rejected"]
        st.progress(reviewed / len(rows), text=f"{reviewed} of {len(rows)} claims human-reviewed "
                                               f"({status['confirmed']} confirmed, {status['rejected']} rejected)")
        st.caption("Planted errors are scripted, so recall here is optimistic. Use human-confirmed claims plus "
                   "independently written errors for the real RQ2 numbers.")
        types = sorted({r["type"] for r in rows})
        c1, c2 = st.columns(2)
        chosen = c1.multiselect("Claim types", types, default=types)
        review = c2.selectbox("Review status", ["all", "confirmed", "rejected", "unreviewed"])
        rows = [r for r in rows if r["type"] in chosen and review in ("all", r["review_status"])]
        tp = sum(r["planted"] == "1" and r["flagged"] == "1" for r in rows)
        fp = sum(r["planted"] == "0" and r["flagged"] == "1" for r in rows)
        fn = sum(r["planted"] == "1" and r["flagged"] == "0" for r in rows)
        m1, m2, m3 = st.columns(3)
        m1.metric("Precision", f"{tp / (tp + fp):.2f}" if tp + fp else "n/a")
        m2.metric("Recall", f"{tp / (tp + fn):.2f}" if tp + fn else "n/a")
        m3.metric("Claims in view", len(rows))
        by_kind: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for r in rows:
            if r["planted"] == "1":
                k = f"{r['type']}/{r['corruption']}"
                by_kind[k][0] += int(r["flagged"])
                by_kind[k][1] += 1
        st.dataframe(pd.DataFrame([{"corruption": k, "caught": c, "planted": n, "recall": round(c / n, 2)}
                                   for k, (c, n) in sorted(by_kind.items())]), hide_index=True)
        misses = [{"claim_id": r["claim_id"], "type": r["type"], "corruption": r["corruption"],
                   "verdict": r["verdict"], "detail": r["detail"][:140]}
                  for r in rows if (r["planted"] == "1") != (r["flagged"] == "1")]
        st.markdown(f"**Misses and false alarms ({len(misses)})**")
        st.dataframe(pd.DataFrame(misses), hide_index=True)
