"""Cache the embedding model during the container build for offline startup."""

from app.config import get_settings
from app.llm.embeddings import EmbeddingService


if __name__ == "__main__":
    settings = get_settings()
    EmbeddingService(settings.embedding_model or settings.engine.embeddings.model).warmup()
