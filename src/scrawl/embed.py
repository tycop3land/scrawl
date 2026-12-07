from scrawl.config import EMBEDDING_MODEL

_model = None


def _get_model():
    """Load the embedding model on first use (keeps imports fast; torch loads only when needed)."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(EMBEDDING_MODEL)
    return _model


def embed_text(text: str) -> list[float]:
    return _get_model().encode(text).tolist()


def embed_texts(texts: list[str]) -> list[list[float]]:
    return _get_model().encode(texts).tolist()
