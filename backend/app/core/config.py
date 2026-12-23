"""Application configuration settings via pydantic-settings."""

from ipaddress import ip_address
from typing import Literal, Self
from urllib.parse import urlsplit

from email_validator import EmailNotValidError, validate_email
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.security import validate_fernet_key


class MailSettings(BaseSettings):
    """Envelope and delivery configuration shared by the API and mail worker."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    ENVIRONMENT: str = "prod"
    RESET_TOKEN_EXPIRE_MINUTES: int = Field(default=30, ge=5, le=60)

    MAIL_PROVIDER: Literal["disabled", "console", "resend"] = "disabled"
    MAIL_FROM: str | None = None
    MAIL_REPLY_TO: str | None = None
    MAIL_OUTBOX_KEY: str | None = Field(default=None, repr=False, exclude=True)
    KUNDALI_FRONTEND_ORIGIN: str | None = None
    MAIL_TIMEOUT_SECONDS: float = Field(default=5, ge=0.1, le=15)
    MAIL_MAX_ATTEMPTS: int = Field(default=3, ge=1, le=5)
    MAIL_RETRY_BASE_SECONDS: int = Field(default=30, ge=1, le=300)
    MAIL_SEND_INTERVAL_SECONDS: float = Field(default=1, ge=0.1, le=60)
    MAIL_DRAIN_LIMIT: int = Field(default=20, ge=1, le=100)
    TRANSIT_EMAIL_ENABLED: bool = False
    TRANSIT_EMAIL_ACCOUNT_DAILY_LIMIT: int = Field(default=3, ge=1, le=20)
    TRANSIT_EMAIL_DAILY_LIMIT: int = Field(default=30, ge=1, le=100)
    TRANSIT_EMAIL_PENDING_LIMIT: int = Field(default=3, ge=1, le=10)
    TRANSIT_EMAIL_MAX_AGE_HOURS: int = Field(default=12, ge=1, le=24)
    TRANSIT_EMAIL_DRAIN_LIMIT: int = Field(default=2, ge=0, le=10)

    @property
    def transit_email_simulation(self) -> bool:
        return (
            self.TRANSIT_EMAIL_ENABLED
            and self.ENVIRONMENT in {"dev", "test"}
            and self.MAIL_PROVIDER == "console"
        )

    @model_validator(mode="after")
    def validate_mail_configuration(self) -> Self:
        local = self.ENVIRONMENT in {"dev", "test"}
        origin = self.KUNDALI_FRONTEND_ORIGIN
        if origin is not None:
            self.KUNDALI_FRONTEND_ORIGIN = _validate_frontend_origin(origin, local=local)
        if self.MAIL_PROVIDER == "console" and not local:
            raise ValueError("Console email is limited to development and testing")
        if self.MAIL_PROVIDER != "disabled":
            if not self.KUNDALI_FRONTEND_ORIGIN or not self.MAIL_OUTBOX_KEY:
                raise ValueError("Email requires a canonical frontend origin and an outbox key")
            self.MAIL_OUTBOX_KEY = validate_fernet_key(self.MAIL_OUTBOX_KEY)
        if self.MAIL_PROVIDER == "resend":
            self.MAIL_FROM = _mail_address(self.MAIL_FROM)
            self.MAIL_REPLY_TO = _mail_address(self.MAIL_REPLY_TO) if self.MAIL_REPLY_TO else None
        return self


class EmailWorkerSettings(MailSettings):
    KUNDALI_MAIL_DATABASE_URL: str | None = Field(default=None, repr=False, exclude=True)
    KUNDALI_DB_CA_FILE: str | None = None
    RESEND_API_KEY: str | None = Field(default=None, repr=False, exclude=True)

    @model_validator(mode="after")
    def validate_provider_credentials(self) -> Self:
        key = self.RESEND_API_KEY
        if self.MAIL_PROVIDER != "disabled" and not self.KUNDALI_MAIL_DATABASE_URL:
            raise ValueError("Email worker requires a dedicated database connection")
        if self.MAIL_PROVIDER == "resend" and (
            not key
            or not key.startswith("re_")
            or any(not (33 <= ord(char) <= 126) for char in key)
        ):
            raise ValueError("Resend requires a sending API key")
        return self


class Settings(MailSettings):
    REVIEW_AGREEMENT_ENABLED: bool = False
    QUALITY_TELEMETRY_ENABLED: bool = False
    QUALITY_SYNTHETIC_DATA: bool = False
    """Application settings with environment variable overrides."""

    JWT_SECRET: str = Field(repr=False, exclude=True)
    DATABASE_URL: str = Field(repr=False, exclude=True)
    KUNDALI_EDITORIAL_DATABASE_URL: str | None = Field(default=None, repr=False, exclude=True)
    KUNDALI_DB_CA_FILE: str | None = None
    ENCRYPTION_KEY: str = Field(repr=False, exclude=True)
    CONVERSATION_RETENTION_DAYS: int = Field(default=30, ge=1, le=90)
    MODERATION_RETENTION_DAYS: int = Field(default=30, ge=1, le=30)
    CALCULATION_QUALITY_REPORT_DIR: str | None = Field(default=None, repr=False, exclude=True)
    AI_QUALITY_REPORT_DIR: str | None = Field(default=None, repr=False, exclude=True)
    CORS_ALLOWED_ORIGINS: list[str] = []
    UNIFIED_V2_DEMO: bool = False
    GROWTH_DEMO: bool = False
    ANALYTICS_DEMO: bool = False
    MARKETPLACE_DEMO: bool = False
    BILLING_SANDBOX: bool = False
    ESEWA_SANDBOX_KEY: str | None = Field(default=None, repr=False, exclude=True)
    KHALTI_SANDBOX_KEY: str | None = Field(default=None, repr=False, exclude=True)
    SUBSCRIPTION_DEMO: bool = False
    PLUS_DEMO_NPR: int = Field(default=299, ge=0, le=999999)
    PROFESSIONAL_DEMO_NPR: int = Field(default=999, ge=0, le=999999)
    MILAN_ACADEMIC_DEMO_ENABLED: bool = False
    PANCHANG_ACADEMIC_DEMO_ENABLED: bool = False
    HOSTED_ASSISTANT_DEMO_ENABLED: bool = False
    ASSISTANT_PROTOTYPE_ENABLED: bool = False
    ASSISTANT_MOCK_COMPOSITION_ENABLED: bool = False
    ASSISTANT_SEMANTIC_FALLBACK_ENABLED: bool = False
    TIER1_ACADEMIC_DEMO_DATABASE: str | None = None
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    RESET_REQUEST_ACCOUNT_COOLDOWN_SECONDS: int = Field(default=300, ge=1, le=3600)
    RESET_REQUEST_PEER_PER_MINUTE: int = Field(default=30, ge=1, le=600)
    RESET_REQUEST_PROCESS_PER_MINUTE: int = Field(default=120, ge=1, le=2000)
    LOCKOUT_THRESHOLD: int = Field(default=5, ge=1)
    LOCKOUT_MINUTES: int = Field(default=15, ge=1)
    TRANSIT_SCHEDULER_ENABLED: bool = False
    TRANSIT_SCHEDULER_INTERVAL_SECONDS: int = Field(default=300, ge=30, le=3600)
    TRANSIT_SCHEDULER_CATCH_UP_HOURS: int = Field(default=48, ge=1, le=168)

    @model_validator(mode="after")
    def validate_separate_outbox_key(self) -> Self:
        if self.ENVIRONMENT not in {"dev", "test"}:
            self.CORS_ALLOWED_ORIGINS = [
                _validate_frontend_origin(origin, local=False)
                for origin in self.CORS_ALLOWED_ORIGINS
            ]
        if self.UNIFIED_V2_DEMO or "kundali_test_v2k" in self.DATABASE_URL:
            from app.db.connection import database_url, editorial_postgres_url

            if not self.UNIFIED_V2_DEMO or self.ENVIRONMENT != "test":
                raise ValueError("Unified fixture requires explicit test mode")

            editorial = editorial_postgres_url(
                self.DATABASE_URL,
                self.KUNDALI_EDITORIAL_DATABASE_URL or "",
                self.KUNDALI_DB_CA_FILE,
            )
            if not (
                self.ENVIRONMENT == "test"
                and self.GROWTH_DEMO
                and self.BILLING_SANDBOX
                and self.SUBSCRIPTION_DEMO
                and self.MARKETPLACE_DEMO
                and self.ANALYTICS_DEMO
                and self.MAIL_PROVIDER == "disabled"
                and not any(
                    (
                        self.TRANSIT_EMAIL_ENABLED,
                        self.HOSTED_ASSISTANT_DEMO_ENABLED,
                        self.ASSISTANT_SEMANTIC_FALLBACK_ENABLED,
                        self.ASSISTANT_MOCK_COMPOSITION_ENABLED,
                        self.ESEWA_SANDBOX_KEY,
                        self.KHALTI_SANDBOX_KEY,
                        self.TIER1_ACADEMIC_DEMO_DATABASE,
                    )
                )
                and database_url(self.DATABASE_URL).username == "kundali_dev_app"
                and editorial.host == "127.0.0.1"
                and editorial.database == "kundali_test_v2k"
                and editorial.username == "kundali_dev_editorial"
                and self.KUNDALI_FRONTEND_ORIGIN == "http://127.0.0.1:3271"
                and self.CORS_ALLOWED_ORIGINS == [self.KUNDALI_FRONTEND_ORIGIN]
            ):
                raise ValueError("Invalid unified fixture scope")
        if self.JWT_SECRET in (self.ENCRYPTION_KEY, self.MAIL_OUTBOX_KEY):
            raise ValueError("Use a separate JWT signing secret")
        if self.MAIL_OUTBOX_KEY == self.ENCRYPTION_KEY:
            raise ValueError("Use a separate email outbox key")
        return self

    @field_validator("JWT_SECRET")
    @classmethod
    def validate_jwt_secret(cls, v: str) -> str:
        """Validate that JWT_SECRET is provided and at least 32 characters long."""
        if not v or len(v.strip()) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters long")
        return v.strip()

    @field_validator("ENCRYPTION_KEY")
    @classmethod
    def validate_encryption_key(cls, v: str) -> str:
        """Validate that ENCRYPTION_KEY is a valid Fernet key in every environment."""
        return validate_fernet_key(v)

    @field_validator("KUNDALI_EDITORIAL_DATABASE_URL", mode="before")
    @classmethod
    def validate_editorial_database_url(cls, v: object) -> str | None:
        """Preserve raw malformed values so ordinary runtime startup never fails.

        Strict URL, role, target-parity, and control-character checks run lazily inside
        ``get_editorial_engine()`` so editorial endpoints fail closed with HTTP 503 while
        ordinary runtime endpoints remain unaffected.
        """
        if v is None:
            return None
        if not isinstance(v, str):
            return "\x00"
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in v):
            return v
        stripped = v.strip()
        return stripped or None


def _validate_frontend_origin(value: str, *, local: bool) -> str:
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        port = parsed.port
        ip = ip_address(host) if host and (":" in host or host.replace(".", "").isdigit()) else None
        loopback = host == "localhost" or (ip is not None and ip.is_loopback)
    except ValueError:
        raise ValueError("Invalid canonical frontend origin") from None
    if (
        not host
        or any(not (33 <= ord(char) <= 126) or char in "\\?#%" for char in value)
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or (port is not None and not 1 <= port <= 65535)
        or (
            ip is None
            and not all(
                label
                and not label.startswith("-")
                and not label.endswith("-")
                and all(char.isalnum() or char == "-" for char in label)
                for label in host.split(".")
            )
        )
        or parsed.netloc.lower()
        != ((f"[{host}]" if ip and ip.version == 6 else host) + (f":{port}" if port else ""))
        or (parsed.scheme != "https" and not (local and loopback and parsed.scheme == "http"))
    ):
        raise ValueError("Use an HTTPS frontend origin or local loopback HTTP in development/test")
    return f"{parsed.scheme}://{parsed.netloc.lower()}"


def _mail_address(address: str | None) -> str:
    try:
        return validate_email(
            address or "", check_deliverability=False, allow_smtputf8=False
        ).normalized
    except EmailNotValidError:
        raise ValueError("Configure a valid sender or reply-to mailbox") from None


# Global settings instance placeholder (can be initialized with environment or overridden)
_settings: Settings | None = None


def get_settings() -> Settings:
    """Retrieve global settings instance or initialize from environment."""
    global _settings
    if _settings is None:
        _settings = Settings()  # type: ignore[call-arg]
    return _settings


def set_settings(settings: Settings) -> None:
    """Set the global settings instance (useful for testing)."""
    global _settings
    _settings = settings
