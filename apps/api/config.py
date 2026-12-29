from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: SecretStr
    redis_url: str = "redis://redis:6379/0"
    qdrant_url: str = "http://qdrant:6333"
    minio_endpoint: str = "minio:9000"
    minio_root_user: str
    minio_root_password: SecretStr
    minio_bucket: str = "documents"
    jwt_secret: SecretStr = Field(min_length=32)
    cookie_secure: bool = False
    web_origin: str = "http://localhost:3000"
    openrouter_api_key: SecretStr = SecretStr("")
    openrouter_embedding_model: str = "openai/text-embedding-3-small"
    openrouter_rerank_model: str = "cohere/rerank-v3.5"
    openrouter_vision_model: str = "google/gemini-3.5-flash"
    openrouter_chat_model: str = "google/gemini-3.5-flash"
    embedding_dimensions: int = Field(default=1536, gt=0)
    require_zdr: bool = False
    ingestion_concurrency_limit: int = Field(default=2, gt=0)
    query_concurrency_limit: int = Field(default=20, gt=0)
    query_daily_budget_microusd: int = Field(default=0, ge=0)
    ingestion_daily_budget_microusd: int = Field(default=0, ge=0)
    embedding_reserve_microusd: int = Field(default=100_000, gt=0)
    rerank_reserve_microusd: int = Field(default=100_000, gt=0)
    vision_reserve_microusd: int = Field(default=250_000, gt=0)
    generation_reserve_microusd: int = Field(default=200_000, gt=0)
    hybrid_search_enabled: bool = False
    rerank_min_score: float = Field(default=0.35, ge=0, le=1)
    dense_min_score: float = Field(default=0.45, ge=0, le=1)
