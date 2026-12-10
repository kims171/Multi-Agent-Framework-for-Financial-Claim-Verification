"""Semantic search over the indexed filing text."""
import argparse
from functools import cache

import chromadb

from src.config import CHROMA_DIR


@cache
def _collection():
    return chromadb.PersistentClient(path=str(CHROMA_DIR)).get_collection("filings")


def search(query: str, ticker: str | None = None, form: str | None = None,
           item: str | None = None, k: int = 5) -> list[dict]:
    """item is a 10-K/10-Q Item number such as '1A' (risks) or '7' (10-K MD&A) / '2' (10-Q MD&A)."""
    conds = [{key: val} for key, val in (("ticker", ticker), ("form", form), ("item", item)) if val]
    where = None if not conds else conds[0] if len(conds) == 1 else {"$and": conds}
    res = _collection().query(query_texts=[query], n_results=k, where=where)
    return [{"text": d, **m} for d, m in zip(res["documents"][0], res["metadatas"][0])]


def show(query: str, k: int = 3, **filters) -> None:
    for hit in search(query, k=k, **filters):
        print(f"[{hit['ticker']} {hit['form']} filed {hit['filed']} Item {hit['item']} chunk {hit['chunk']}]")
        print(hit["text"][:700], "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("ticker")
    p.add_argument("query", nargs="*")
    p.add_argument("--form")
    p.add_argument("--item")
    a = p.parse_args()
    filters = {"ticker": a.ticker.upper(), "form": a.form, "item": a.item}
    if a.query:
        show(" ".join(a.query), **filters)
    else:
        # Interactive mode: the embedding model loads once, then each query is fast.
        while (q := input(f"{a.ticker.upper()}> ").strip()) not in ("", "q", "quit"):
            show(q, **filters)
