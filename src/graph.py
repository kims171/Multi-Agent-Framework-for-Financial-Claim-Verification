"""LangGraph pipeline: (Retrieval | Sentiment) -> Drafting -> Verifier -> [revise up to 2x] -> Final report."""
import json
import os
import sys

from langgraph.graph import END, START, StateGraph

from src.agents import State, drafting, retrieval, route, sentiment, verifier
from src.config import REPORTS_DIR


def finalize(state: State) -> dict:
    lines = [state["draft"], "", "## Verification", "", "| Verdict | Claim | Evidence |", "|---|---|---|"]
    for r in state["results"]:
        lines.append(f"| {r['verdict'].upper()} | {r['claim'][2:]} | {r['detail']} |")
    lines += ["", "## Revision history", ""]
    lines += [f"- Draft {h['draft_round']}: {h['claims']} claims, {h['verified']} verified, "
              f"{h['contradicted']} contradicted, {h['unverifiable']} unverifiable" for h in state["history"]]
    if state["issues"]:
        lines += ["", f"**{len(state['issues'])} claim(s) remain flagged after {state['revisions']} revision(s).**"]
    out = REPORTS_DIR / "multiagent"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{state['ticker']}.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    path.with_suffix(".json").write_text(json.dumps({
        "ticker": state["ticker"], "llm_backend": os.getenv("LLM_BACKEND", "fake").lower(),
        "draft": state["draft"], "results": state["results"], "history": state["history"],
        "revisions": state["revisions"]}, indent=2), encoding="utf-8")
    return {}


def build():
    g = StateGraph(State)
    for name, fn in (("retrieval", retrieval), ("sentiment", sentiment), ("drafting", drafting),
                     ("verifier", verifier), ("finalize", finalize)):
        g.add_node(name, fn)
    g.add_edge(START, "retrieval")
    g.add_edge(START, "sentiment")
    g.add_edge(["retrieval", "sentiment"], "drafting")
    g.add_edge("drafting", "verifier")
    g.add_conditional_edges("verifier", route, {"drafting": "drafting", "finalize": "finalize"})
    g.add_edge("finalize", END)
    return g.compile()


if __name__ == "__main__":
    ticker = (sys.argv[1] if len(sys.argv) > 1 else "NVDA").upper()
    final = build().invoke({"ticker": ticker, "revisions": 0, "issues": []})
    for h in final["history"]:
        print(h)
    print(f"report: {REPORTS_DIR / 'multiagent' / (ticker + '.md')}")
