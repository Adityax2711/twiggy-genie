from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    APP_NAME: str = "Twiggy Genie API"
    APP_VERSION: str = "0.1.0"

    DATABASE_URL: str = Field(..., min_length=1)
    JWT_SECRET_KEY: str = Field(..., min_length=16)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=60, gt=0)
    ORDER_CONFIRMATION_EXPIRE_MINUTES: int = Field(default=5, gt=0)

    # Module 4: Gemini & MCP Client configuration
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-3.5-flash"
    MCP_SERVER_URL: str = "http://127.0.0.1:8000/mcp"
    MCP_REQUEST_TIMEOUT_SECONDS: float = Field(default=15.0, gt=0)
    AGENT_MAX_TOOL_ROUNDS: int = Field(default=8, ge=1, le=20)

    # Module 5: Guardrail configuration
    HIGH_VALUE_ORDER_THRESHOLD: int = Field(default=2000, gt=0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
