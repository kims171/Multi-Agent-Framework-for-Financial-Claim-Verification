"""LLM backends. LLM_BACKEND=fake (default, free, scripted) or claude (needs ANTHROPIC_API_KEY)."""
import json
import os
import re
import time

from src.config import CLAUDE_MODEL

USAGE = {"calls": 0, "in_chars": 0, "out_chars": 0, "seconds": 0.0}


def reset_usage() -> None:
    USAGE.update(calls=0, in_chars=0, out_chars=0, seconds=0.0)


def _block(prompt: str, tag: str):
    m = re.search(rf"<{tag}>(.*?)</{tag}>", prompt, re.DOTALL)
    return json.loads(m.group(1)) if m else None


def _swap_digits(s: str) -> str:
    return s[1] + s[0] + s[2:] if len(s) >= 2 and s[0] != s[1] else str(int(s) + 1)


class FakeLLM:
    """Scripted stand-in for the Drafting Agent: first draft plants errors, revisions repair them."""

    def complete(self, system: str, prompt: str, max_tokens: int = 2000) -> str:
        facts, quotes, issues = _block(prompt, "FACTS"), _block(prompt, "QUOTES"), _block(prompt, "ISSUES")
        growth = _block(prompt, "GROWTH") or {}
        first_draft = not issues
        ticker = _block(prompt, "TICKER")
        out = [f"# {ticker} Equity Research Report (DUMMY LLM DRAFT)", "", "## Financial Highlights"]
        for key, f in facts.items():
            metric, period = key.rsplit("_", 1)
            val = f"{f['value'] / 1e9:.1f}"
            if first_draft and key == "revenue_Q":  # planted transposition error
                val = _swap_digits(val.split(".")[0]) + "." + val.split(".")[1]
            span = "quarter" if period == "Q" else "fiscal year"
            out.append(f"- {metric.replace('_', ' ').title()} for the {span} ended {f['end']} was ${val} billion. "
                       f"[fact:{metric}:{period}]")
        labels = {"yoy": "year over year", "qoq": "sequentially"}
        for key, pct in growth.items():
            metric, period, basis = key.rsplit("_", 2)
            shown = str(round(abs(pct)))
            if first_draft and key == "revenue_Q_qoq":  # planted growth error
                shown = _swap_digits(shown)
            word = "grew" if pct >= 0 else "declined"
            out.append(f"- {metric.replace('_', ' ').title()} {word} {shown}% {labels[basis]} "
                       f"({'latest quarter' if period == 'Q' else 'fiscal year'}). [growth:{metric}:{period}:{basis}]")
        out += ["", "## Qualitative Outlook"]
        if quotes:
            q = quotes[0].replace('"', "'")
            if first_draft:  # planted altered-quote error
                q = re.sub(r"(\d+)%", lambda m: _swap_digits(m.group(1)) + "%", q, count=1)
            out.append(f'- Management commentary: "{q}" [quote]')
        out.append(f"- {ticker} holds roughly 80% of its addressable market. [no source]")  # never repairable
        return "\n".join(out)


class ClaudeLLM:
    def complete(self, system: str, prompt: str, max_tokens: int = 2000) -> str:
        import anthropic

        resp = anthropic.Anthropic().messages.create(
            model=CLAUDE_MODEL, max_tokens=max_tokens, system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        return resp.content[0].text


class _Tracked:
    def __init__(self, inner):
        self.inner = inner

    def complete(self, system: str, prompt: str, max_tokens: int = 2000) -> str:
        start = time.perf_counter()
        out = self.inner.complete(system, prompt, max_tokens)
        USAGE["calls"] += 1
        USAGE["in_chars"] += len(system) + len(prompt)
        USAGE["out_chars"] += len(out)
        USAGE["seconds"] += time.perf_counter() - start
        return out


def get_llm():
    claude = os.getenv("LLM_BACKEND", "fake").lower() == "claude"
    return _Tracked(ClaudeLLM() if claude else FakeLLM())
