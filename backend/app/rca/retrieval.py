from rank_bm25 import BM25Okapi


def chunk_text(text: str, size: int = 800, overlap: int = 120) -> list[str]:
    text = " ".join((text or "").split())
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        chunks.append(text[start : start + size])
        start += max(1, size - overlap)
    return chunks


def retrieve(query: str, docs, k: int = 3) -> list[dict]:
    """BM25 retrieval over runbook chunks. docs: objects with id, name, text."""
    chunks = []
    for doc in docs:
        for chunk in chunk_text(doc.text):
            chunks.append((doc, chunk))
    if not chunks or not query.strip():
        return []

    tokenized = [chunk.lower().split() for _, chunk in chunks]
    bm25 = BM25Okapi(tokenized)
    scores = bm25.get_scores(query.lower().split())
    order = sorted(range(len(chunks)), key=lambda i: scores[i], reverse=True)

    results = []
    for i in order[:k]:
        if scores[i] <= 0:
            continue
        doc, chunk = chunks[i]
        results.append(
            {
                "doc_id": doc.id,
                "name": doc.name,
                "text": chunk,
                "score": round(float(scores[i]), 3),
            }
        )
    return results
