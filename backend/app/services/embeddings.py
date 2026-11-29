"""Clause embedding (docs/TRD.md §3 step 4). Loaded once per process —
model loads are not free, and a worker handles many documents over its
lifetime.

Uses fastembed rather than sentence-transformers/torch: importing torch
alone pushes Render's free-tier 512MB web service over its memory limit
before the health check can even succeed (see docs/BUILD_ORDER.md
Milestone 4).

Within fastembed, minishlab/potion-base-8M (a static, Model2Vec-style
embedding — a vocabulary lookup + pooling, no transformer/attention) was
chosen over an ONNX transformer model (e.g. all-MiniLM-L6-v2) after that
one still reliably OOM-killed the process: profiling showed ONNX
Runtime's own warm-up overhead over the first ~25 inference calls holds
steady around 500-580MB RSS regardless of document content (even
truncating clause text to 1000 chars didn't reduce it) — more than the
whole free-tier budget on its own. The static model profiled at ~166MB
peak for the same document. Trade-off: 256-dim output instead of 384,
and likely somewhat lower semantic-similarity quality than a full
transformer encoder — acceptable for this app's single-document clause
retrieval, not for large-corpus search.
"""

from functools import lru_cache

from fastembed import TextEmbedding

from app.core.config import settings


@lru_cache(maxsize=1)
def get_embedding_model() -> TextEmbedding:
    return TextEmbedding(model_name=settings.embedding_model)


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    model = get_embedding_model()
    return [vector.tolist() for vector in model.embed(texts)]
