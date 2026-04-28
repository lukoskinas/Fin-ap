from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://finap:finap@localhost:5432/finap"
    finnhub_api_key: str = ""
    price_cache_ttl_seconds: int = 300
    news_cache_ttl_seconds: int = 1800
    cors_origins: str = "http://localhost:3000,http://localhost:3001"
    max_positions: int = 10

    model_config = {"env_file": ".env"}


settings = Settings()
