"""
Application configuration
"""
from pydantic_settings import BaseSettings
from typing import List
import os


class Settings(BaseSettings):
    """Application settings"""

    PROJECT_NAME: str = "Fund Performance Analysis System"
    VERSION: str = "1.0.0"

    API_V1_STR: str = "/api"

    ALLOWED_ORIGINS: List[str] = ["http://localhost:3001"]
    CORS_ORIGINS: str = "http://localhost:3001"

    DATABASE_URL: str = "postgresql://user:password@localhost:5432/funddb"

    AGNO_DB_URL: str = "postgresql://user:password@localhost:5432/funddb"

    OPENAI_API_KEY: str = ""

    LIGHTRAG_API_URL: str = "http://lightrag:9621"
    LIGHTRAG_WORKING_DIR: str = "./rag_storage"
    LIGHTRAG_EMBEDDING_MODEL: str = "text-embedding-3-small"
    LIGHTRAG_LLM_MODEL: str = "gpt-5-mini"

    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE: int = 52428800
    MAX_FILE_SIZE: str = "52428800"

    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    DEBUG: bool = True

    SECRET_KEY: str = "your-secret-key-change-in-production-min-32-chars"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    RATE_LIMIT_PER_MINUTE: int = 60
    RATE_LIMIT_UPLOAD_PER_HOUR: int = 10
    RATE_LIMIT_CHAT_PER_MINUTE: int = 20

    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "allow"


settings = Settings()
