from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "SaaS RAG Chatbot"
    APP_ENV: str = "development"
    DEBUG: bool = True

    DATABASE_URL: str
    STORAGE_PATH: str = "./storage"

    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # ---- Day 3: documents ----
    MAX_UPLOAD_MB: int = 20
    ALLOWED_EXTENSIONS: str = "pdf,docx,txt"

    # ---- Day 4: ingestion ----
    CHUNK_SIZE: int = 1000          # characters
    CHUNK_OVERLAP: int = 150        # characters
    QDRANT_URL: str = ""            # empty => embedded local mode (no Docker needed)
    QDRANT_API_KEY: str = ""
    QDRANT_COLLECTION: str = "knowledge_base"

    # ---- Day 5: local AI (Ollama) ----
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    LLM_MODEL: str = "qwen2.5:3b"
    EMBEDDING_MODEL: str = "bge-m3"
    EMBEDDING_BATCH_SIZE: int = 16
    EMBEDDING_TIMEOUT_SECONDS: int = 120
    LLM_TIMEOUT_SECONDS: int = 300
    LLM_TEMPERATURE: float = 0.2
    LLM_NUM_CTX: int = 4096

    # ---- Day 6: RAG chat ----
    RETRIEVAL_TOP_K: int = 5
    RETRIEVAL_MIN_SCORE: float = 0.35
    CONTEXT_MAX_CHARS: int = 6000
    CHAT_HISTORY_MESSAGES: int = 6

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def allowed_extensions(self) -> set[str]:
        return {
            e.strip().lower().lstrip(".")
            for e in self.ALLOWED_EXTENSIONS.split(",")
            if e.strip()
        }


settings = Settings()
