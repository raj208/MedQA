"""Central configuration. Reads from .env so we don't hardcode secrets."""
from pydantic_settings import BaseSettings
from pathlib import Path


class Settings(BaseSettings):
    # Project paths
    project_root: Path = Path(__file__).resolve().parent.parent.parent
    data_raw_dir: Path = project_root / "data" / "raw"
    data_processed_dir: Path = project_root / "data" / "processed"
    chroma_dir: Path = project_root / ".chroma"

    # API metadata
    app_name: str = "MedQA"
    app_version: str = "0.1.0"

    # Embedding model
    embedding_model: str = "BAAI/bge-small-en-v1.5"

    # Chunking parameters
    chunk_size_tokens: int = 350
    chunk_overlap_tokens: int = 50

    # ChromaDB collection name
    collection_name: str = "medical_articles"

    # OpenAI / LLM settings
    openai_api_key: str = ""
    llm_model: str = "gpt-4o-mini"           # cheap + fast for the prototype
    llm_temperature: float = 0.0             # deterministic — no creativity
    llm_max_tokens: int = 600                # concise answers; doctors don't want walls of text

    # Synthesis behaviour
    synthesis_top_k: int = 6                 # how many chunks we feed to GPT-4

    abstain_score_floor: float = 0.55
    nli_entailment_threshold: float = 0.5
    max_unsupported_fraction: float = 0.4
    nli_model: str = "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli"


    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()