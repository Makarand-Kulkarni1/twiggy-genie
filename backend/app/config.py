from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./twiggy.db"
    jwt_secret: str = "dev-only-secret-change-me-in-production-0123456789"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_thinking_level: str = "medium"   # minimal | low | medium | high. Tool-using agents need medium or high.
    gemini_fallback_models: str = "gemini-3.5-flash-lite,gemini-3.1-flash-lite"   # tried in order if the main model is overloaded
    gemini_timeout_seconds: int = 45        # per request, so a hung call fails over instead of waiting for minutes

    # Token lifetimes (hours). Eval tokens live longer so graders never hit expiry mid-run.
    access_token_hours: int = 24
    eval_token_hours: int = 24 * 7

    # Orders
    confirmation_ttl_minutes: int = 10   # how long a preview's confirmation id stays valid
    sim_speed: float = 10.0              # order simulator: 10 = a 30-minute delivery takes 3 real minutes


settings = Settings()