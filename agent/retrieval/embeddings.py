import os
import math
import hashlib
from typing import List
from agent.llm import _client, _get_config

EMBEDDING_DIM = 768


def _deterministic_embedding(text: str, dim: int = EMBEDDING_DIM) -> List[float]:
    vec = [0.0] * dim
    clean_text = text.strip()
    if not clean_text:
        vec[0] = 1.0
        return vec

    tokens = clean_text.lower().split()
    for token in tokens:
        h1 = int(hashlib.md5(token.encode("utf-8")).hexdigest()[:8], 16)
        h2 = int(hashlib.sha256(token.encode("utf-8")).hexdigest()[:8], 16)
        idx1 = h1 % dim
        idx2 = h2 % dim
        sign1 = 1.0 if (h1 & 1) else -1.0
        sign2 = 1.0 if (h2 & 1) else -1.0
        vec[idx1] += sign1 * 1.5
        vec[idx2] += sign2 * 1.0

    for n in (3, 4):
        for i in range(max(0, len(clean_text) - n + 1)):
            ngram = clean_text[i : i + n].lower()
            h = int(hashlib.sha1(ngram.encode("utf-8")).hexdigest()[:8], 16)
            idx = h % dim
            sign = 1.0 if (h & 1) else -1.0
            vec[idx] += sign * 0.4

    norm = math.sqrt(sum(x * x for x in vec))
    if norm < 1e-12:
        vec[0] = 1.0
        return vec

    return [round(x / norm, 6) for x in vec]


def get_embeddings_batch(texts: List[str]) -> List[List[float]]:
    if not texts:
        return []

    embed_model = os.getenv("EMBEDDING_MODEL") or os.getenv("GEMINI_EMBEDDING_MODEL")
    if embed_model:
        try:
            client = _client()
            resp = client.embeddings.create(model=embed_model, input=texts, timeout=10.0)
            res = []
            for item in resp.data:
                emb = item.embedding
                if len(emb) == EMBEDDING_DIM:
                    res.append(emb)
                elif len(emb) > EMBEDDING_DIM:
                    sub = emb[:EMBEDDING_DIM]
                    norm = math.sqrt(sum(x * x for x in sub)) or 1.0
                    res.append([x / norm for x in sub])
                else:
                    padded = emb + [0.0] * (EMBEDDING_DIM - len(emb))
                    res.append(padded)
            return res
        except Exception:
            pass

    return [_deterministic_embedding(t, EMBEDDING_DIM) for t in texts]


def get_embedding(text: str) -> List[float]:
    return get_embeddings_batch([text])[0]
