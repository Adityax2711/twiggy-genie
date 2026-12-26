from functools import lru_cache
from urllib.parse import quote

from pydantic import Field, field_validator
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

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def sanitize_database_url(cls, value: str) -> str:
        """Normalize postgres:// URLs for psycopg3 and percent-encode '@' in password."""
        if not isinstance(value, str) or "://" not in value:
            return value
        scheme, rest = value.split("://", 1)
        if scheme in ("postgres", "postgresql"):
            scheme = "postgresql+psycopg"
        if rest.count("@") > 1:
            creds, hostpart = rest.rsplit("@", 1)
            if ":" in creds:
                user, pwd = creds.split(":", 1)
                return f"{scheme}://{user}:{quote(pwd, safe='')}@{hostpart}"
        return f"{scheme}://{rest}"
    JWT_SECRET_KEY: str = Field(..., min_length=16)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=60, gt=0)
    ORDER_CONFIRMATION_EXPIRE_MINUTES: int = Field(default=5, gt=0)

    # Module 4: LLM Provider (Gemini / Groq) & MCP Client configuration
    LLM_PROVIDER: str = "gemini"  # "gemini" or "groq"
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-3.5-flash"
    GROQ_API_KEY: str | None = None
    GROQ_MODEL: str = "openai/gpt-oss-20b"
    MCP_SERVER_URL: str = "http://127.0.0.1:8000/mcp"
    MCP_REQUEST_TIMEOUT_SECONDS: float = Field(default=15.0, gt=0)
    AGENT_MAX_TOOL_ROUNDS: int = Field(default=8, ge=1, le=20)

    # Module 5: Guardrail configuration
    HIGH_VALUE_ORDER_THRESHOLD: int = Field(default=2000, gt=0)

    # Phone OTP Authentication & SMS Provider
    APP_ENV: str = "development"
    SMS_PROVIDER: str = "dev"  # "dev" or "msg91"
    OTP_EXPIRE_MINUTES: int = Field(default=5, gt=0)
    OTP_RESEND_COOLDOWN_SECONDS: int = Field(default=30, ge=0)
    OTP_RATE_LIMIT_MAX_REQUESTS: int = Field(default=5, gt=0)
    OTP_RATE_LIMIT_WINDOW_MINUTES: int = Field(default=15, gt=0)
    OTP_MAX_ATTEMPTS: int = Field(default=5, gt=0)
    OTP_DEV_EXPOSE_CODE: bool = True

    # CORS configuration (comma-separated origins + regex for Vercel preview/prod domains)
    CORS_ORIGINS: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:4173,http://127.0.0.1:4173"
    )
    CORS_ORIGIN_REGEX: str = r"^https://.*\.vercel\.app$"

    # MSG91 OTP Widget & SMS Provider credentials (backend only — never expose in frontend)
    MSG91_AUTH_KEY: str | None = None
    MSG91_WIDGET_ID: str | None = None
    MSG91_TEMPLATE_ID: str | None = None
    MSG91_SENDER_ID: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
