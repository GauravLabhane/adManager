from pathlib import Path

from pydantic_settings import BaseSettings

# Resolve .env path from this file: backend/app/core/config.py -> backend/.env
_BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent
_ENV_FILE = _BACKEND_ROOT / ".env"


class Settings(BaseSettings):
    app_url: str = "http://localhost:8000"
    frontend_url: str | None = None  # If set, Meta callback redirects here with ?meta_connected=1
    meta_app_id: str = ""
    meta_app_secret: str = ""
    meta_redirect_uri: str | None = None
    meta_allowed_redirect_uris: str | None = None  # Comma-separated; used when callback receives redirect_uri from client
    database_url: str = "postgresql://user:password@localhost:5432/admanager"

    @property
    def meta_redirect_uri_resolved(self) -> str:
        base = (self.meta_redirect_uri or f"{self.app_url.rstrip('/')}/api/auth/meta/callback").strip()
        return base.rstrip("/")  # Facebook requires exact match; no trailing slash

    def is_allowed_meta_redirect_uri(self, uri: str) -> bool:
        """True if uri is the canonical callback or in META_ALLOWED_REDIRECT_URIS."""
        u = (uri or "").strip().rstrip("/")
        if u == self.meta_redirect_uri_resolved:
            return True
        if not self.meta_allowed_redirect_uris:
            return False
        allowed = [a.strip().rstrip("/") for a in self.meta_allowed_redirect_uris.split(",") if a.strip()]
        return u in allowed

    model_config = {
        "env_file": _ENV_FILE,
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


settings = Settings()
