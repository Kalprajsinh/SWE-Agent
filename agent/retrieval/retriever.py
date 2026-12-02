from typing import List, Dict, Any
from agent.retrieval.embeddings import get_embedding
from agent.retrieval.vector_store import (
    get_chunk_count,
    search_vectors,
    search_keywords,
)

RRF_K = 60.0


def hybrid_search(repo_name: str, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
    clean_q = query.strip()
    if not clean_q:
        return []

    count = get_chunk_count(repo_name)
    if count == 0:
        return []

    query_vec = get_embedding(clean_q)
    vector_results = search_vectors(repo_name, query_vec, limit=20)

    keyword_results = search_keywords(repo_name, clean_q, limit=20)

    scores: Dict[int, float] = {}
    doc_map: Dict[int, Dict[str, Any]] = {}

    for rank, doc in enumerate(vector_results, 1):
        doc_id = doc["id"]
        doc_map[doc_id] = doc
        scores[doc_id] = scores.get(doc_id, 0.0) + (1.0 / (RRF_K + rank))

    for rank, doc in enumerate(keyword_results, 1):
        doc_id = doc["id"]
        if doc_id not in doc_map:
            doc_map[doc_id] = doc
        scores[doc_id] = scores.get(doc_id, 0.0) + (1.0 / (RRF_K + rank))

    sorted_ids = sorted(scores.keys(), key=lambda did: scores[did], reverse=True)

    results = []
    for did in sorted_ids[:top_k]:
        item = dict(doc_map[did])
        item["rrf_score"] = round(scores[did], 6)
        item["span"] = f"{item['path']}:{item['start_line']}-{item['end_line']}"
        results.append(item)

    return results


def search_repository(repo_name: str, query: str, top_k: int = 5) -> str:
    count = get_chunk_count(repo_name)
    if count == 0:
        return f"Repository '{repo_name}' is not indexed. Please index it first."

    matches = hybrid_search(repo_name, query, top_k=top_k)
    if not matches:
        return f"No relevant code found for query '{query}' in repository '{repo_name}'."

    output = [f"Found {len(matches)} relevant code spans for '{query}' in '{repo_name}':\n"]

    for i, m in enumerate(matches, 1):
        kind_label = f" [{m['kind']}: {m['symbol']}]" if m.get("symbol") else f" [{m['kind']}]"
        output.append(f"--- MATCH {i} | {m['span']}{kind_label} (score: {m['rrf_score']}) ---")
        output.append(m["content"].rstrip("\n"))
        output.append("")

    return "\n".join(output)
