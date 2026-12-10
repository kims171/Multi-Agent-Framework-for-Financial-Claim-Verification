"""Chunk filing text on line boundaries and embed it into a local Chroma store."""
import re

import chromadb

from src.config import CHROMA_DIR, FILINGS_DIR

CHUNK_CHARS = 800
BATCH = 256
ITEM_RE = re.compile(r"^Item\s+(\d+[A-C]?)\.", re.IGNORECASE)


def chunk(text: str) -> list[tuple[str, str]]:
    """Pack whole lines into ~CHUNK_CHARS chunks (one-line overlap), tagged with the current Item."""
    chunks: list[tuple[str, str]] = []
    buf: list[str] = []
    size, item = 0, ""
    for line in text.splitlines():
        if m := ITEM_RE.match(line):
            item = m.group(1).upper()
        if buf and size + len(line) > CHUNK_CHARS:
            chunks.append(("\n".join(buf), item))
            buf, size = buf[-1:], len(buf[-1])
        buf.append(line)
        size += len(line) + 1
    if buf:
        chunks.append(("\n".join(buf), item))
    return chunks


def main() -> None:
    col = chromadb.PersistentClient(path=str(CHROMA_DIR)).get_or_create_collection("filings")
    current = {p.stem.split("_", 3)[3] for p in FILINGS_DIR.glob("*.txt")}
    for accn in {m["accn"] for m in col.get(include=["metadatas"])["metadatas"]} - current:
        col.delete(where={"accn": accn})
        print(f"pruned stale filing {accn}")
    for path in sorted(FILINGS_DIR.glob("*.txt")):
        ticker, form, filed, accn = path.stem.split("_", 3)
        if col.get(where={"accn": accn}, limit=1)["ids"]:
            continue
        chunks = chunk(path.read_text(encoding="utf-8"))
        for i in range(0, len(chunks), BATCH):
            part = chunks[i:i + BATCH]
            col.add(
                ids=[f"{accn}_{i + j}" for j in range(len(part))],
                documents=[c for c, _ in part],
                metadatas=[{"ticker": ticker, "form": form, "filed": filed, "accn": accn,
                            "chunk": i + j, "item": item} for j, (_, item) in enumerate(part)],
            )
        print(f"indexed {path.name}: {len(chunks)} chunks")


if __name__ == "__main__":
    main()
