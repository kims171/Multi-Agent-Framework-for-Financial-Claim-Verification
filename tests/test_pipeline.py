"""Tests for the pipeline pieces around the Verifier: routing, gold-error generation, fake LLM, metrics, loaders."""
import csv
import json

import pytest

from src import handwritten
from src.agents import MAX_REVISIONS, route
from src.gold import corrupt
from src.ingest.facts_lookup import growth
from src.llm import FakeLLM
from src.metrics import score_report
from src.verifier import extract_claims

NUMERIC = "- Revenue for the quarter ended 2026-07-26 was $96.2 billion. [fact:revenue:Q]"
GROWTH = "- Revenue grew 106% year over year (latest quarter). [growth:revenue:Q:yoy]"
QUOTE = '- Management commentary: "Revenue was $96.2 billion, up 106% from a year ago driven by demand." [quote]'


def test_route_revises_until_the_cap():
    assert route({"issues": [{}], "revisions": 0}) == "drafting"
    assert route({"issues": [{}], "revisions": MAX_REVISIONS}) == "finalize"
    assert route({"issues": [], "revisions": 0}) == "finalize"


@pytest.mark.parametrize("ctype,text,kind", [
    *[("numeric", NUMERIC, k) for k in ("digit_swap", "wrong_period", "small_change", "unit_slip",
                                        "period_label_swap", "off_by_rounding", "metric_label_swap")],
    *[("growth", GROWTH, k) for k in ("digit_swap", "small_change", "sign_flip", "basis_swap")],
    *[("quote", QUOTE, k) for k in ("digit_swap", "word_flip", "paraphrase")],
])
def test_each_corruption_changes_the_claim(ctype, text, kind):
    bad = corrupt(ctype, text, kind)
    assert bad and bad != text


def _prompt(issues: list) -> str:
    facts = {"revenue_Q": {"value": 96221000000.0, "end": "2026-07-26"}}
    return (f'<TICKER>"NVDA"</TICKER><FACTS>{json.dumps(facts)}</FACTS><GROWTH>{{}}</GROWTH>'
            f"<QUOTES>[]</QUOTES><ISSUES>{json.dumps(issues)}</ISSUES>")


def test_fake_llm_plants_an_error_then_repairs_it():
    assert "$69.2 billion" in FakeLLM().complete("", _prompt([]))
    assert "$96.2 billion" in FakeLLM().complete("", _prompt(["revenue is wrong"]))


def test_score_report_rates():
    results = [{"claim": "- a [fact:revenue:Q]", "verdict": "verified"},
               {"claim": "- b [growth:revenue:Q:yoy]", "verdict": "contradicted"},
               {"claim": "- c", "verdict": "unverifiable"}]
    s = score_report("NVDA", "", results)
    assert s["claims"] == 3
    assert s["citation_rate"] == pytest.approx(2 / 3)
    assert s["citation_precision"] == pytest.approx(1 / 2)
    assert s["factual_accuracy"] == pytest.approx(1 / 3)
    assert (s["contradicted"], s["unverifiable"]) == (1, 1)


def test_growth_matches_the_underlying_values():
    g = growth("NVDA", "revenue", "Q", "yoy")
    assert g["pct"] == pytest.approx((g["cur"]["value"] / g["prior"]["value"] - 1) * 100)


def test_claim_types_are_classified():
    draft = "\n".join([
        "- Revenue was $1.0 billion. [fact:revenue:Q]",
        "- Revenue grew 5% year over year. [growth:revenue:Q:yoy]",
        '- The CEO said "we will grow fast and far this year." [quote]',
        "- Revenue was $1.0 billion.",
        "- Margin improved 3%.",
    ])
    assert [c["type"] for c in extract_claims(draft)] == [
        "numeric", "growth", "quote", "freeform_amount", "freeform_percent"]


def test_handwritten_loader_skips_blank_rows(tmp_path, monkeypatch):
    path = tmp_path / "handwritten_errors.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=handwritten.FIELDS)
        w.writeheader()
        w.writerow({"claim_id": "NVDA-00", "handwritten_error_text": "- wrong claim"})
        w.writerow({"claim_id": "NVDA-01", "handwritten_error_text": "  "})
    monkeypatch.setattr(handwritten, "PATH", path)
    assert [r["claim_id"] for r in handwritten.load()] == ["NVDA-00"]
