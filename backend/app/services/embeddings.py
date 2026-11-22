"""Clause embedding (docs/TRD.md §3 step 4). Loaded once per process —
model loads are not free, and a worker handles many documents over its
lifetime.

Uses fastembed (ONNX Runtime) rather than sentence-transformers/torch:
importing torch alone pushes Render's free-tier 512MB web service over its
memory limit before the health check can even succeed (see
docs/BUILD_ORDER.md Milestone 4). fastembed runs the same
all-MiniLM-L6-v2 weights through ONNX Runtime instead, with a far smaller
memory footprint, and its output is already mean-pooled and L2-normalized.
"""

from functools import lru_cache

from fastembed import TextEmbedding

from app.core.config import settings


@lru_cache(maxsize=1)
def get_embedding_model() -> TextEmbedding:
    return TextEmbedding(model_name=f"sentence-transformers/{settings.embedding_model}")


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    model = get_embedding_model()
    return [vector.tolist() for vector in model.embed(texts)]
