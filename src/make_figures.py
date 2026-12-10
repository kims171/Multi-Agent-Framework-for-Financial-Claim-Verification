"""Render the architecture and evaluation-design figures to figures/*.png."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

from src.config import ROOT

COLORS = {"data": "#dde7f5", "agent": "#e6dcf3", "verify": "#fbe0d0", "out": "#e0eed8", "note": "#f4f4f4",
          "stub": "#fff3c4"}
BLUE, ORANGE = "#6a8ac0", "#b5541c"


def box(ax, x, y, w, h, title, sub="", kind="agent"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=COLORS[kind], ec="#444", lw=1.2))
    ax.text(x + w / 2, y + h * (0.66 if sub else 0.5), title, ha="center", va="center", fontsize=10, weight="bold")
    if sub:
        ax.text(x + w / 2, y + h * 0.3, sub, ha="center", va="center", fontsize=7.5, color="#333")


def arrow(ax, p1, p2, label="", label_xy=None, rad=0.0, color="#333", ha="left"):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=14, lw=1.3, color=color,
                                 connectionstyle=f"arc3,rad={rad}", shrinkA=0, shrinkB=0))
    if label:
        x, y = label_xy or ((p1[0] + p2[0]) / 2 + 0.15, (p1[1] + p2[1]) / 2)
        ax.text(x, y, label, ha=ha, va="center", fontsize=7.5, color=color)


def canvas(w, h, title):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    ax.set_title(title, fontsize=13, weight="bold", pad=10)
    return fig, ax


def architecture() -> None:
    fig, ax = canvas(13, 8.6, "Implemented pipeline: multi-agent equity research with independent verification")
    box(ax, 0.4, 7.2, 4.2, 0.9, "XBRL fact table", "SQLite, ~72k facts, 10 companies", "data")
    box(ax, 5.0, 7.2, 4.2, 0.9, "Filing text + vector index", "10-K / 10-Q chunks, Item-tagged", "data")
    box(ax, 0.4, 5.6, 4.2, 1.0, "Retrieval Agent", "XBRL fact lookups, growth rates", "agent")
    box(ax, 5.0, 5.6, 4.2, 1.0, "Sentiment Agent", "10-Q MD&A quotes (transcripts: later)", "stub")
    box(ax, 2.7, 3.9, 4.2, 1.1, "Drafting Agent", "LLM draft with source tags\n(scripted stand-in until API)", "stub")
    box(ax, 2.7, 2.3, 4.2, 1.0, "Verifier Agent", "no LLM: re-queries sources per claim", "verify")
    box(ax, 2.7, 0.7, 4.2, 1.0, "Final report", "verified claims, any flags shown", "out")
    box(ax, 8.0, 1.95, 4.8, 1.7, "Verifier checks", "figure vs XBRL value, period and wording\n"
        "growth recomputed from two periods\nquote vs filing text (exact, then fuzzy)\n"
        "free-form figure vs facts of the named metric", "note")
    arrow(ax, (2.5, 7.2), (2.5, 6.6), color=BLUE)
    arrow(ax, (7.1, 7.2), (7.1, 6.6), color=BLUE)
    arrow(ax, (2.5, 5.6), (3.9, 5.0))
    arrow(ax, (7.1, 5.6), (5.7, 5.0))
    arrow(ax, (4.8, 3.9), (4.8, 3.3), "draft")
    arrow(ax, (4.8, 2.3), (4.8, 1.7), "final", )
    arrow(ax, (8.0, 2.8), (6.9, 2.8), color=ORANGE)
    arrow(ax, (2.7, 2.9), (2.7, 4.3), "flagged claims:\nrevise\n(max 2 rounds)", label_xy=(1.2, 3.6),
          rad=-0.55, color=ORANGE, ha="center")
    ax.text(0.4, 0.2, "Yellow = stand-in or partial (needs the LLM API or transcripts)", fontsize=8, color="#7a6a00")
    fig.savefig(ROOT / "figures" / "architecture.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def evaluation() -> None:
    fig, ax = canvas(12.5, 7.2, "Evaluation design: isolating the effect of independent verification")
    box(ax, 0.3, 5.6, 3.4, 1.0, "Gold claim candidates", "figures, growth, quotes per company", "data")
    box(ax, 0.3, 4.1, 3.4, 1.0, "Human review", "confirm each claim against the filing", "stub")
    box(ax, 0.3, 2.6, 3.4, 1.0, "Planted errors", "scripted + hand-written corruptions", "stub")
    box(ax, 0.3, 1.1, 3.4, 1.0, "Verifier on claims", "flagged vs planted", "verify")
    box(ax, 4.5, 1.1, 3.2, 1.0, "RQ2", "precision / recall per error kind", "out")
    box(ax, 6.3, 5.6, 3.4, 1.0, "Same retrieved material", "facts + filing text per company", "data")
    box(ax, 5.0, 4.1, 3.0, 1.0, "Single-prompt baseline", "one LLM call, no verification", "stub")
    box(ax, 8.6, 4.1, 3.0, 1.0, "Multi-agent pipeline", "draft, verify, revise (max 2)", "stub")
    box(ax, 5.0, 2.6, 6.6, 1.0, "Report metrics", "citation rate, citation precision, factual accuracy, "
        "hallucination rate", "verify")
    box(ax, 8.6, 1.1, 3.0, 1.0, "RQ1 and RQ3", "accuracy gain vs latency and cost", "out")
    for x, y1, y2 in ((2.0, 5.6, 5.1), (2.0, 4.1, 3.6), (2.0, 2.6, 2.1)):
        arrow(ax, (x, y1), (x, y2))
    arrow(ax, (3.7, 1.6), (4.5, 1.6))
    arrow(ax, (7.0, 5.6), (6.5, 5.1))
    arrow(ax, (9.0, 5.6), (10.1, 5.1))
    arrow(ax, (6.5, 4.1), (6.5, 3.6))
    arrow(ax, (10.1, 4.1), (10.1, 3.6))
    arrow(ax, (10.1, 2.6), (10.1, 2.1))
    ax.text(0.3, 0.4, "Yellow = depends on the LLM API or manual work. RQ2 numbers need independent, human-written errors.",
            fontsize=8, color="#7a6a00")
    fig.savefig(ROOT / "figures" / "evaluation_design.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    (ROOT / "figures").mkdir(exist_ok=True)
    architecture()
    evaluation()
    print("saved figures/architecture.png and figures/evaluation_design.png")
