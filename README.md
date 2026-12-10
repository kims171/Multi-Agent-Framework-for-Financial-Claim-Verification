# Multi-agent financial claim verification

A pipeline that drafts equity research reports from SEC filings and checks every claim against the source data
before publication. A Retrieval Agent and a Sentiment Agent gather material, a Drafting Agent writes the report
with source tags, and a Verifier Agent re-checks each claim (figures, growth rates, quotations) and sends flagged
claims back for up to two revisions. Anything still flagged is shown in the final report.

## Status

- Working: data ingestion, XBRL fact lookups, filing search, the Verifier, the LangGraph pipeline, the
  baseline-vs-pipeline harness, the demo app and the tests.
- Stand-in: the Drafting Agent is a scripted fake LLM (the default backend), so reports and comparison numbers
  from it are not research results. The Claude backend is wired in but untested.
- Not started: real LLM runs, transcripts and news, human-reviewed gold set, LLM-as-judge scoring.

See `reports/ARP_Progress_Report.docx` for the full progress report.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
```

Edit `.env` and set `SEC_USER_AGENT` to your name and email (SEC requires it). Set `ANTHROPIC_API_KEY` only if
you want to use the Claude backend (`LLM_BACKEND=claude`). The default `fake` backend needs no key.

## Build the data (not included in the repo)

```powershell
.\.venv\Scripts\python.exe -m src.ingest.edgar_facts      # XBRL facts into data/facts.db
.\.venv\Scripts\python.exe -m src.ingest.edgar_filings    # latest 10-K and 10-Q text
.\.venv\Scripts\python.exe -m src.ingest.build_index      # vector index (first run downloads a small model)
```

## Run

```powershell
.\.venv\Scripts\python.exe -m src.graph NVDA              # one company, writes reports/multiagent/NVDA.md
.\.venv\Scripts\python.exe -m src.run_all                 # all companies
.\.venv\Scripts\python.exe -m src.compare                 # baseline vs. pipeline metrics
.\.venv\Scripts\python.exe -m src.gold                    # candidate gold claims with planted errors
.\.venv\Scripts\python.exe -m src.eval_verifier           # Verifier precision and recall
.\.venv\Scripts\python.exe -m streamlit run app.py        # demo app
.\.venv\Scripts\python.exe -m pytest tests -q             # tests
```

Quick lookups:

```powershell
.\.venv\Scripts\python.exe -m src.ingest.facts_lookup nvda revenue Q
.\.venv\Scripts\python.exe -m src.retrieval NVDA gross margin outlook --form 10-Q --item 2
```

## Gold-standard review

`python -m src.review_sheet` writes `gold/review.csv` with filing evidence beside each claim. Mark each row Y or N,
then run `python -m src.apply_review`. Write independent errors in `gold/handwritten_errors.csv` (created by
`python -m src.handwritten`) and evaluate with `python -m src.eval_verifier --handwritten-only`.

## Layout

| Path | Purpose |
|---|---|
| `companies.yaml` | Company universe |
| `src/ingest/` | SEC facts, filings, search index, fact lookup and growth |
| `src/verifier.py` | Claim extraction and verification |
| `src/agents.py`, `src/graph.py` | Agent nodes and LangGraph pipeline |
| `src/llm.py` | Fake and Claude backends with usage tracking |
| `src/baseline.py`, `src/compare.py`, `src/metrics.py` | Baseline and comparison |
| `src/gold.py`, `src/review_sheet.py`, `src/handwritten.py` | Gold claims and review tooling |
| `app.py` | Demo app (cached data, no API calls) |
| `tests/` | Automated tests |
| `figures/`, `reports/` | Diagrams, charts and the progress report |
