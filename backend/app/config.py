from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "MyRAG Backend"
    database_url: str = "mysql+pymysql://myrag:myrag@localhost:3306/myrag?charset=utf8mb4"
    algorithm_base_url: str = "http://localhost:8001"
    algorithm_timeout: float = 300.0
    upload_dir: str = "./data/uploads"
    max_file_size_mb: int = 50
    cors_origins: str = "http://localhost:5173"

    @property
    def upload_path(self) -> Path:
        return Path(self.upload_dir).resolve()

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
