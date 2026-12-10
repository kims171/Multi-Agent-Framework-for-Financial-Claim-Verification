"""Build reports/ARP_Progress_Report.docx: status, gaps, remaining work and plan, with charts."""
import csv
import sqlite3

import chromadb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from src.config import CHROMA_DIR, FACTS_DB, FILINGS_DIR, REPORTS_DIR, ROOT, load_companies

FIG = ROOT / "figures"
NAVY, BLUE = "1F3864", "2E75B6"
GREEN, AMBER, RED, GREY = "#5aa469", "#e8b94a", "#d9694f", "#d5d5d5"
STATUS_FILL = {"Working": "E2EFDA", "Partial": "FFF2CC", "Stand-in": "FFF2CC", "Not started": "F8CBAD"}


def gather_numbers() -> dict:
    con = sqlite3.connect(FACTS_DB)
    facts = con.execute("SELECT COUNT(*) FROM facts").fetchone()[0]
    con.close()
    chunks = chromadb.PersistentClient(path=str(CHROMA_DIR)).get_collection("filings").count()
    with open(ROOT / "gold" / "claims.csv", encoding="utf-8") as f:
        claims = list(csv.DictReader(f))
    return {"companies": len(load_companies()), "facts": facts, "filings": len(list(FILINGS_DIR.glob("*.txt"))),
            "chunks": chunks, "claims": len(claims), "planted": sum(c["planted"] == "1" for c in claims),
            "reviewed": sum(c["review_status"] != "unreviewed" for c in claims)}


def make_charts() -> None:
    phases = [("Foundation", 15, 13), ("Multi-agent build", 25, 9), ("Verification layer", 20, 18),
              ("Gold-standard set", 10, 6), ("Evaluation", 15, 6), ("Demo (optional)", 5, 2), ("Write-up", 10, 1)]
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    names = [p[0] for p in phases][::-1]
    weights = [p[1] for p in phases][::-1]
    done = [p[2] for p in phases][::-1]
    ax.barh(names, weights, color=GREY, label="Remaining")
    ax.barh(names, done, color=GREEN, label="Complete")
    for i, (w, d) in enumerate(zip(weights, done)):
        ax.text(w + 0.4, i, f"{d} of {w} points", va="center", fontsize=8.5)
    ax.set_xlim(0, 33)
    ax.set_xlabel("Points of the 100-point plan (weights follow the proposal timeline)")
    ax.legend(loc="lower right", frameon=False)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.set_title("Completion by phase: about 55 of 100 points", fontsize=11, weight="bold")
    fig.tight_layout()
    fig.savefig(FIG / "progress_by_phase.png", dpi=200)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(5.6, 3.4))
    sizes = [25, 8, 12]
    labels = ["Needs the Claude API\n(25 points)", "Needs my own time\n(8 points)", "Write-up, demo refresh\n(12 points)"]
    ax.pie(sizes, labels=labels, colors=[RED, AMBER, "#7fa8d6"], startangle=90, counterclock=False,
           wedgeprops={"width": 0.42, "edgecolor": "white"}, textprops={"fontsize": 8.5})
    ax.text(0, 0, "45 points\nremaining", ha="center", va="center", fontsize=10, weight="bold")
    ax.set_title("What the remaining work depends on", fontsize=11, weight="bold")
    fig.tight_layout()
    fig.savefig(FIG / "remaining_work.png", dpi=200)
    plt.close(fig)

    stages = [("Blunt scripted\nerrors", 57, 57), ("Harder errors,\nbefore fixes", 94, 105),
              ("Harder errors,\nafter fixes", 105, 105), ("Subtler errors,\nbefore fixes", 100, 103),
              ("Subtler errors,\nafter fixes", 103, 103)]
    fig, ax = plt.subplots(figsize=(7.5, 3.4))
    recalls = [c / n for _, c, n in stages]
    colors = [GREEN if r == 1 else AMBER for r in recalls]
    ax.bar([s[0] for s in stages], recalls, color=colors)
    for i, (_, c, n) in enumerate(stages):
        ax.text(i, c / n + 0.01, f"{c} of {n}", ha="center", fontsize=8.5)
    ax.set_ylim(0.8, 1.06)
    ax.set_ylabel("Recall on planted errors")
    ax.tick_params(axis="x", labelsize=8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.set_title("Each round of harder errors exposed gaps in the Verifier", fontsize=11, weight="bold")
    fig.tight_layout()
    fig.savefig(FIG / "verifier_iterations.png", dpi=200)
    plt.close(fig)


# ---------- document helpers ----------

def shade(cell, hex_fill: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    tcPr.append(shd)


def heading(doc, text: str, level: int = 1) -> None:
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.color.rgb = RGBColor.from_string(NAVY if level == 1 else BLUE)
        run.font.name = "Calibri"


def para(doc, text: str, bold_lead: str = "", italic: bool = False, space_after: int = 6):
    p = doc.add_paragraph()
    if bold_lead:
        p.add_run(bold_lead).bold = True
    run = p.add_run(text)
    run.italic = italic
    p.paragraph_format.space_after = Pt(space_after)
    return p


def bullets(doc, items: list, style: str = "List Bullet") -> None:
    for it in items:
        lead, _, rest = it.partition("|")
        p = doc.add_paragraph(style=style)
        if rest:
            p.add_run(lead).bold = True
            p.add_run(rest)
        else:
            p.add_run(lead)
        p.paragraph_format.space_after = Pt(2)


def table(doc, header: list, rows: list, widths: list, status_col: int | None = None) -> None:
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(h)
        r.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        r.font.size = Pt(9.5)
        shade(c, NAVY)
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = ""
            run = cells[i].paragraphs[0].add_run(str(val))
            run.font.size = Pt(9.5)
            if status_col is not None and i == status_col:
                run.bold = True
                shade(cells[i], STATUS_FILL.get(str(val), "FFFFFF"))
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Inches(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def callout(doc, title: str, text: str, fill: str = "DEEAF6") -> None:
    t = doc.add_table(rows=1, cols=1)
    t.style = "Table Grid"
    c = t.rows[0].cells[0]
    shade(c, fill)
    c.text = ""
    p = c.paragraphs[0]
    p.add_run(title + " ").bold = True
    p.add_run(text)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def figure(doc, path, width: float, caption: str) -> None:
    doc.add_picture(str(path), width=Inches(width))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap = doc.add_paragraph(caption)
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.runs[0].italic = True
    cap.runs[0].font.size = Pt(9)
    cap.paragraph_format.space_after = Pt(10)


def add_page_number(section) -> None:
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("ARP progress report | Page ")
    run.font.size = Pt(8.5)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    r = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = "1"
    r.append(t)
    fld.append(r)
    p._p.append(fld)


def build() -> None:
    n = gather_numbers()
    make_charts()
    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Inches(1)
    sec.top_margin = sec.bottom_margin = Inches(0.9)
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    add_page_number(sec)

    title = doc.add_paragraph()
    r = title.add_run("Multi-Agent Framework for Financial Claim Verification")
    r.bold = True
    r.font.size = Pt(22)
    r.font.color.rgb = RGBColor.from_string(NAVY)
    sub = doc.add_paragraph()
    r = sub.add_run("Project progress report: what exists, what does not, and the plan from here")
    r.font.size = Pt(13)
    r.font.color.rgb = RGBColor.from_string(BLUE)
    para(doc, "", bold_lead="Student: ", space_after=0).add_run("Shini Kim")
    para(doc, "", bold_lead="Date: ", space_after=10).add_run("December 10, 2026")

    heading(doc, "1. Summary")
    para(doc, "This project builds a team of cooperating AI agents that write equity research reports and then "
         "check their own claims against the original SEC filings before anything is published. The core idea is "
         "that a verifier working from the source data, separate from the writer, should catch the kinds of "
         "mistakes language models make with numbers and quotations.")
    para(doc, f"Where things stand: the data foundation, the verification logic and the orchestration are built "
         f"and tested. About {n['facts']:,} structured facts and {n['filings']} filings across {n['companies']} "
         f"companies are loaded, and the Verifier checks figures, growth rates, quotations and free-form "
         f"statements without using a language model. The writing agent, however, is still a scripted stand-in, "
         f"and no real model has produced a report yet. That means the central research question, whether "
         f"independent verification measurably improves trustworthiness, has not been answered.")
    callout(doc, "Completion estimate.",
            "Roughly 55 of 100 points when weighted by the phases in the original proposal. Weighted by research "
            "value the figure is closer to 35 percent, because the real model results, the human-reviewed "
            "gold set and the final comparison are all still ahead. I have used the second, more cautious number "
            "when deciding priorities.")
    para(doc, "The single biggest blocker is access to a Claude API key (a small prepaid balance covers the "
         "whole project). About half of the remaining work depends on it. The second is my own time, since the "
         "reference claims need to be checked by hand against the filings.")

    heading(doc, "2. The project in brief")
    para(doc, "The framework has four agents, shown in the architecture figure below. The Retrieval Agent pulls "
         "structured facts and filing text from SEC EDGAR. The Sentiment Agent gathers qualitative commentary. "
         "The Drafting Agent writes the report with a source tag on every claim. The Verifier Agent re-checks "
         "each claim against the source and sends anything contradicted or unsupported back for revision, up to "
         "two rounds. Whatever is still flagged after that is shown to the reader instead of hidden.")
    figure(doc, FIG / "architecture.png", 6.3, "Figure 1. The implemented pipeline. Yellow boxes are stand-ins "
           "or partial pieces that still need the language model API or transcript data.")
    para(doc, "The proposal poses three research questions:")
    bullets(doc, ["RQ1|: Does independent, data-grounded verification reduce unsupported or contradicted claims "
                  "compared with a strong single-prompt baseline?",
                  "RQ2|: How precisely does the Verifier catch deliberately planted errors (precision and recall)?",
                  "RQ3|: Are the extra latency and API cost of the multi-agent pipeline practical?"])

    heading(doc, "3. Progress at a glance")
    figure(doc, FIG / "progress_by_phase.png", 6.3, "Figure 2. Completion by phase, using the weights from the "
           "proposal timeline.")
    para(doc, "The foundation and verification phases are close to done. The multi-agent build is only about a "
         "third complete because its two language-model agents are stand-ins. The evaluation and gold-standard "
         "phases have working tooling but no real data to run it on.")

    heading(doc, "4. What exists today")
    heading(doc, "4.1 Data foundation", 2)
    bullets(doc, [f"A fixed universe of {n['companies']} large companies across eight sectors|, chosen for "
                  "complete filings. Exxon Mobil was replaced by Chevron after I found its structured data lagged "
                  "its filings by a quarter.",
                  f"A structured fact table|with about {n['facts']:,} rows (company, metric, value, period, unit) "
                  "taken from the SEC XBRL feed. This is the source of truth for numeric checks.",
                  f"{n['filings']} filings (latest 10-K and 10-Q per company)|converted to clean text, with "
                  f"tables kept readable, and split into {n['chunks']:,} searchable chunks tagged by filing section.",
                  "Automatic cleanup|when a newer filing appears, so facts, text and the search index stay in step "
                  "(a mismatch here caused one of my own test failures, which I fixed)."])
    heading(doc, "4.2 Verification layer", 2)
    para(doc, "This is the strongest part of the project and the heart of the contribution. It uses no language "
         "model and checks four kinds of claim:")
    bullets(doc, ["Figures|are compared with the filed value at the stated rounding, and the period and wording "
                  "(quarter or year, metric name) must agree with the source tag.",
                  "Growth rates|are recomputed from two periods, so a claim like \"up 106 percent year over year\" "
                  "is checked arithmetically, including the basis and direction.",
                  "Quotations|must appear in the filing text; a near match is reported as an altered quote together "
                  "with the original wording.",
                  "Free-form sentences|with no source tag are matched against the facts of the metric they name, "
                  "so the Verifier can still judge text written without the strict format."])
    heading(doc, "4.3 Orchestration, measurement and demo", 2)
    bullets(doc, ["Pipeline|built as a state graph: Retrieval and Sentiment run in parallel, then Drafting and "
                  "Verifier, with a revision loop capped at two rounds and unresolved flags shown in the final report.",
                  "Comparison harness|that runs the single-prompt baseline and the pipeline on every company and "
                  "records citation rate, citation precision, factual accuracy, latency, number of model calls and "
                  "estimated cost.",
                  "Cost estimate|of roughly $2.50 for one full evaluation run and about $13 with five development "
                  "runs, based on assumed Sonnet-class pricing that should be rechecked before spending.",
                  "A web demo|that shows each company's verified claims next to the unverified baseline, the "
                  "comparison metrics and the Verifier evaluation.",
                  "31 automated tests|covering the Verifier, routing, error generation, metrics and the demo."])

    heading(doc, "5. What does not exist yet")
    para(doc, "I want to be direct about the gaps, because several of the numbers I can currently produce look "
         "better than they are.")
    rows = [
        ("Company universe and data ingestion", "Working", "10 companies, facts, filings, search index."),
        ("Retrieval Agent", "Working", "Deterministic lookups and search; no model call needed."),
        ("Verifier Agent", "Working", "Figures, growth, quotes, free-form. Claim extraction is rule-based."),
        ("LangGraph orchestration", "Working", "Parallel start, verify and revise loop capped at two rounds."),
        ("Sentiment Agent", "Partial", "Uses MD&A sentences only. No transcripts, news or model extraction."),
        ("Drafting Agent", "Stand-in", "Scripted. A Claude path is wired in but has never run."),
        ("Single-prompt baseline", "Partial", "Harness and prompt are ready; the real model call is pending."),
        ("Gold-standard reference set", "Partial", f"{n['claims']} candidate claims, {n['reviewed']} human-reviewed."),
        ("Planted-error evaluation", "Partial", "Errors are scripted and tuned to the Verifier, so results are "
                                                 "optimistic."),
        ("Independent hand-written errors", "Not started", "Template with 40 rows is ready for me to fill."),
        ("LLM claim extraction", "Not started", "Needed for free-form model output; needs the API."),
        ("LLM-as-judge quality scoring", "Not started", "Rubric scoring of report quality; needs the API."),
        ("Transcripts and news data", "Not started", "Needs a data source or free-tier signup."),
        ("Real baseline vs. pipeline results", "Not started", "Cannot be run until the real agents exist."),
        ("Final write-up", "Not started", "Two figures drafted; text and results to come."),
    ]
    table(doc, ["Component", "Status", "Notes"], rows, [2.3, 1.0, 3.2], status_col=1)

    heading(doc, "5.1 How much to trust the current numbers", 2)
    para(doc, "Two caveats matter most. First, the comparison between the baseline and the pipeline currently "
         "runs on a scripted stand-in, so the pipeline \"wins\" by construction. Those numbers test the machinery "
         "and say nothing about real model behavior. The demo labels them that way.")
    para(doc, "Second, the Verifier scores perfectly on my planted errors, but I tuned it after seeing which "
         "errors it missed. The chart below shows the pattern: every time I made the errors harder, recall dropped, "
         "and I fixed the cause. That process was useful, because it found real gaps (for example, it originally "
         "ignored a sentence that said \"net income\" next to a revenue source tag). But a score earned on the same "
         "errors used for tuning is not independent evidence.")
    figure(doc, FIG / "verifier_iterations.png", 6.1, "Figure 3. Recall on planted errors across rounds. Dips "
           "show gaps found by harder errors; the following bar shows the fix.")
    table(doc, ["Gap found", "How it showed up", "Fix"], [
        ("Wording ignored", "\"Quarter\" vs. \"fiscal year\" and \"year over year\" vs. \"sequential\" swaps "
                           "passed unchecked", "Compare sentence wording with the source tag"),
        ("Untagged text", "Plain sentences with figures were all marked unverifiable",
         "Match figures to the facts of the metric the sentence names"),
        ("Wrong metric name", "\"Net income\" beside a revenue tag passed",
         "Ignore the tag text itself when naming metrics, then compare"),
    ], [1.4, 3.0, 2.1])

    heading(doc, "6. What still needs to be implemented")
    figure(doc, FIG / "remaining_work.png", 4.6, "Figure 4. The remaining 45 points, grouped by what they "
           "depend on.")
    heading(doc, "Depends on the Claude API", 2)
    bullets(doc, ["Real Drafting Agent|with a prompt tuned on actual model output (the format rules are drafted "
                  "but untested).",
                  "LLM claim extraction|so the Verifier can handle free-form text a real model writes, replacing "
                  "the current rule-based extractor.",
                  "Sentiment extraction|of qualitative signal and quotations, plus transcripts or news if a source "
                  "is available.",
                  "Real single-prompt baseline|over the same material, followed by the baseline-versus-pipeline "
                  "run that answers RQ1 and RQ3.",
                  "LLM-as-judge rubric scoring|for overall report quality."])
    heading(doc, "Depends on me", 2)
    bullets(doc, [f"Review the {n['claims']} candidate claims|against the filings (the review sheet shows the "
                  "filing text beside each claim) and mark each correct or incorrect.",
                  "Write 30 to 50 independent errors|by hand, designed without reference to how the Verifier "
                  "works. These give a fair answer to RQ2.",
                  "Run the confirmed-only evaluation|once review is done."])
    heading(doc, "Smaller engineering items", 2)
    bullets(doc, ["Broader metric coverage|(gross margin, EPS, balance sheet items) and sequential growth for "
                  "fiscal fourth quarters, which the quarterly data cannot supply.",
                  "Refresh the demo|with real reports once they exist."])

    heading(doc, "7. Plan moving forward")
    para(doc, "The order below follows dependencies rather than dates. Steps 1 and 2 can start immediately and run "
         "in parallel.")
    table(doc, ["Step", "Work", "Needs", "Done when"], [
        ("1", "Review gold claims; write independent errors", "My time", "Claims marked; 30 or more hand-written errors"),
        ("2", "Add a small API balance and spending cap", "Funding", "Key in place; cap set"),
        ("3", "Connect and tune the Drafting Agent; add LLM claim extraction", "API", "Real draft passes through the Verifier"),
        ("4", "Upgrade the Sentiment Agent; find a transcript or news source", "API, data", "Quotes from model extraction verify"),
        ("5", "Run the real baseline and pipeline on all companies", "API", "Comparison file with real numbers"),
        ("6", "Run RQ2 evaluation on confirmed claims and my errors", "Steps 1, 3", "Precision and recall per error kind"),
        ("7", "Add LLM-as-judge scoring; measure latency and cost", "API", "Quality, latency, cost per report"),
        ("8", "Analyze results, refresh demo, write final report", "Steps 5 to 7", "Draft ready for review"),
    ], [0.5, 2.7, 1.2, 2.1])
    para(doc, "If time becomes the constraint, the proposal's fallback remains available: a two-agent version "
         "with one Drafting Agent and one Verifier Agent, with retrieval folded into the drafting step. It still "
         "answers RQ1 and RQ2 and is a complete project. The current code makes that switch straightforward, since "
         "the Verifier does not depend on the other agents.")
    figure(doc, FIG / "evaluation_design.png", 6.1, "Figure 5. Planned evaluation design. Yellow boxes depend on "
           "the API or on manual work.")

    heading(doc, "8. Risks and how I am handling them")
    table(doc, ["Risk", "Why it matters", "Mitigation"], [
        ("Real model output is messier than the scripted format",
         "The Verifier may miss or misparse claims", "LLM claim extraction; test on real drafts early"),
        ("Evaluation looks better than it is", "Scripted errors are tuned to the Verifier",
         "Independent hand-written errors and human-confirmed claims"),
        ("Data gaps", "Structured data can lag filings; transcripts vary by company",
         "Consistency checks on ingest; MD&A fallback; the universe can be adjusted (already done once)"),
        ("API cost", "Repeated runs add up", "Estimate of about $2.50 per full run; spending cap; cache outputs"),
        ("Scope", "Orchestration can absorb time", "Two-agent fallback from the proposal"),
    ], [2.0, 2.2, 2.3])

    heading(doc, "9. Support I need")
    bullets(doc, ["Guidance on funding|a prepaid API balance of roughly $15 to $20, ideally with a monthly cap.",
                  "A view on transcripts|whether a specific source is acceptable, or whether the filing MD&A "
                  "fallback in the proposal is sufficient for the Sentiment Agent.",
                  "Feedback on the evaluation design|in particular whether hand-written errors plus "
                  "human-confirmed claims are a convincing basis for RQ2."])

    heading(doc, "Appendix: where things live in the project")
    table(doc, ["Path", "Purpose"], [
        ("companies.yaml", "The company universe"),
        ("src/ingest/", "SEC facts, filing download, search index, fact lookups and growth"),
        ("src/verifier.py", "Claim extraction and verification"),
        ("src/agents.py, src/graph.py", "Agent nodes and the LangGraph pipeline"),
        ("src/baseline.py, src/compare.py, src/metrics.py", "Single-prompt baseline and comparison harness"),
        ("src/gold.py, src/review_sheet.py, src/handwritten.py", "Gold claims, review sheet, hand-written errors"),
        ("src/eval_verifier.py", "Precision and recall on planted errors"),
        ("app.py", "Web demo (cached data, no API calls)"),
        ("tests/", "31 automated tests"),
        ("figures/", "Architecture, evaluation and progress charts"),
    ], [2.8, 3.7])

    out = REPORTS_DIR / "ARP_Progress_Report.docx"
    doc.save(out)
    print(f"saved {out}")


if __name__ == "__main__":
    build()
