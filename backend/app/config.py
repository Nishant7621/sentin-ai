"""
Configuration settings for Project Atlas.
Loads settings from environment variables with sensible defaults and fallback options.
"""

import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent

class Settings(BaseSettings):
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    ATLAS_API_KEY: str = ""  # management only
    TENANT_KEYS: dict[str, str] = {}
    EXTERNAL_EMBEDDINGS: bool = False
    DEMO_MODE: bool = False
    REQUEST_TIMEOUT_SECONDS: int = int(os.getenv("REQUEST_TIMEOUT_SECONDS", "30"))

    # Database Configuration (MySQL in Docker, SQLite fallback for local test)
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", 
        f"sqlite:///{BASE_DIR / 'atlas.db'}"
    )
    READONLY_DATABASE_URL: str = os.getenv(
        "READONLY_DATABASE_URL", 
        f"sqlite:///{BASE_DIR / 'atlas.db'}"
    )

    # Local answer generation and optional external embeddings
    LLM_PROVIDER: str = "ollama"
    OLLAMA_URL: str = "http://127.0.0.1:11434"
    OLLAMA_MODEL: str = "mistral:latest"
    OLLAMA_TIMEOUT_SECONDS: int = 90
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")

    # Vector store paths
    REPORTS_DIR: Path = BASE_DIR / "data" / "reports"
    VECTOR_DB_DIR: Path = BASE_DIR / "data" / "vector_db"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
