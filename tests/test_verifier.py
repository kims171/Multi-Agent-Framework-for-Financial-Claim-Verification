"""Unit tests for the Verifier. Run: python -m pytest tests -q"""
from src.ingest.facts_lookup import lookup
from src.verifier import extract_claims, verify

T = "NVDA"
Q, FY = lookup(T, "revenue", "Q"), lookup(T, "revenue", "FY")
QV = f"{Q['value'] / 1e9:.1f}"
GOOD_Q = f"- Revenue for the quarter ended {Q['end']} was ${QV} billion. [fact:revenue:Q]"


def wrong(v: str) -> str:
    return f"{float(v) * 1.5:.1f}"


def verdict(line: str) -> str:
    return verify(T, line)[0]["verdict"]


def test_correct_figure_verified():
    assert verdict(GOOD_Q) == "verified"


def test_wrong_figure_contradicted():
    assert verdict(GOOD_Q.replace(QV, wrong(QV))) == "contradicted"


def test_wrong_period_date_contradicted():
    assert verdict(GOOD_Q.replace(Q["end"], "2020-01-26")) == "contradicted"


def test_quarter_label_on_fiscal_year_fact_contradicted():
    line = f"- Revenue for the quarter ended {FY['end']} was ${FY['value'] / 1e9:.1f} billion. [fact:revenue:FY]"
    assert verdict(line) == "contradicted"


def test_metric_name_conflicting_with_tag_contradicted():
    assert verdict(GOOD_Q.replace("- Revenue", "- Net income")) == "contradicted"


def test_growth_wrong_basis_contradicted():
    line = "- Revenue grew 106% sequentially (latest quarter). [growth:revenue:Q:yoy]"
    assert verdict(line) == "contradicted"


def test_untagged_figure_without_metric_unverifiable():
    assert verdict("- NVDA holds roughly 80% of its addressable market. [no source]") == "unverifiable"


def test_freeform_correct_and_wrong_figure():
    line = f"- Revenue for the quarter ended {Q['end']} was ${QV} billion."
    assert verdict(line) == "verified"
    assert verdict(line.replace(QV, wrong(QV))) == "contradicted"


def test_fabricated_quote_unverifiable():
    line = '- Management said: "We expect demand to double every single quarter forever." [quote]'
    assert verdict(line) == "unverifiable"


def test_non_claim_lines_ignored():
    assert extract_claims("# Title\n\n## Heading\nplain text with $5 billion") == []
