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
    # Optional: your model's price in USD per million tokens, to show an estimated
    # monthly cost in Settings (leave at 0 to show token counts only).
    llm_price_input_per_m: float = 0.0
    llm_price_output_per_m: float = 0.0

    timezone: str = "Australia/Sydney"  # used for dates in emails and the agenda
    sync_window: str = "30d"
    sync_max_emails: int = 50

    # Follow-ups
    hunter_api_key: str = ""
    followup_days_default: int = 3
    followup_max_per_application: int = 1
    followup_max_per_run: int = 10  # safety cap so a bug can't spam companies
    uploads_dir: str = "./uploads"

    # Background scheduler (auto sync + follow-ups)
    scheduler_enabled: bool = True
    scheduler_interval_minutes: int = 30
    sent_check_interval_minutes: int = 3  # look for follow-ups sent from Gmail

    @property
    def google_redirect_uri(self) -> str:
        return f"{self.backend_url}/auth/google/callback"


@lru_cache
def get_settings() -> Settings:
    return Settings()
