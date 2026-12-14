"""The embedding cache (#1087 step 4): identical chunk text is embedded once.

`embedding_cache` (migration 20261214234902) maps sha256 of a chunk's
PLAINTEXT, plus the model, output dimension and task type, to the vector the
embeddings API returned for it. It stores no text. `rag_service` decides when
the cache is used (flag `embedding_cache`, real model mode only) and treats
every failure here as a miss; this module only reads and writes rows.

The hash is over the plaintext, never the stored `course_chunks.chunk_text`
ciphertext: AES-GCM draws a fresh nonce per seal, so ciphertext is never a
dedup key (ADR 0025).
"""
from __future__ import annotations

import hashlib
import json

from db.connection import pg_quote_value, table

_TABLE = "embedding_cache"
#: Hashes per lookup request. 64-hex keys keep one GET under ~7 KB of query.
_LOOKUP_BATCH = 100


def text_sha256(text: str) -> str:
    """The cache key of one chunk text: sha256 hex of its UTF-8 plaintext."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _vector(value) -> list[float]:
    # PostgREST returns a VECTOR column as its text form, "[0.1,...]".
    if isinstance(value, str):
        value = json.loads(value)
    return [float(x) for x in value]


def lookup(
    hashes: list[str], *, model: str, output_dim: int, task_type: str
) -> dict[str, list[float]]:
    """The cached vectors for `hashes` under exactly this model, dimension and
    task type, keyed by hash. A row whose vector is not `output_dim` long is
    left out (a miss). Raises on a failed read: the caller falls back."""
    unique = list(dict.fromkeys(hashes))
    found: dict[str, list[float]] = {}
    for i in range(0, len(unique), _LOOKUP_BATCH):
        batch = unique[i : i + _LOOKUP_BATCH]
        rows = table(_TABLE).select(
            "text_sha256,embedding",
            filters={
                "text_sha256": f"in.({','.join(pg_quote_value(h) for h in batch)})",
                "model": f"eq.{model}",
                "output_dim": f"eq.{output_dim}",
                "task_type": f"eq.{task_type}",
            },
        ) or []
        for row in rows:
            key, raw = row.get("text_sha256"), row.get("embedding")
            if not key or raw is None:
                continue
            vec = _vector(raw)
            if len(vec) == output_dim:
                found[key] = vec
    return found


def store(
    vectors: dict[str, list[float]], *, model: str, output_dim: int, task_type: str
) -> None:
    """Insert one row per hash; a row that already exists is left as it is
    (two indexers embedding the same text at once both get the same answer).
    Raises on a failed write: the caller logs and moves on."""
    if not vectors:
        return
    rows = [
        {
            "text_sha256": key,
            "model": model,
            "output_dim": output_dim,
            "task_type": task_type,
            "embedding": vec,
        }
        for key, vec in vectors.items()
    ]
    table(_TABLE).upsert(
        rows, on_conflict="text_sha256,model,output_dim,task_type", ignore_duplicates=True
    )
