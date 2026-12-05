from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"
    session_secret: str = "dev-only-secret"
    token_encryption_key: str = ""

    database_url: str = "sqlite:///./jobpilot.db"

    google_client_id: str = ""
    google_client_secret: str = ""

    llm_provider: str = "anthropic"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-haiku-5-5"
    openai_api_key: str = ""
    openai_model: str = "gpt-4.1-mini"

    sync_window: str = "30d"
    sync_max_emails: int = 50

    @property
    def google_redirect_uri(self) -> str:
        return f"{self.backend_url}/auth/google/callback"


@lru_cache
def get_settings() -> Settings:
    return Settings()
