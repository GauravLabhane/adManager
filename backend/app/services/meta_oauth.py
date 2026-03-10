import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


def exchange_code_for_token(code: str, redirect_uri: str | None = None) -> dict:
    """Exchange Meta OAuth authorization code for short-lived access token.
    Facebook requires redirect_uri to match exactly what was used in the auth dialog.
    Codes are one-time use and expire quickly (~10 min); 400 often means expired/used.
    Pass redirect_uri only when the auth flow used a different URI (e.g. frontend URL);
    it must be allowed via settings.is_allowed_meta_redirect_uri().
    """
    url = "https://graph.facebook.com/v18.0/oauth/access_token"
    uri = (redirect_uri or settings.meta_redirect_uri_resolved).strip().rstrip("/")
    params = {
        "client_id": settings.meta_app_id,
        "client_secret": settings.meta_app_secret,
        "redirect_uri": uri,
        "code": code.strip(),
    }
    with httpx.Client() as client:
        resp = client.get(url, params=params)
        if resp.status_code != 200:
            try:
                err = resp.json()
                msg = err.get("error", {}).get("message", resp.text)
                code_err = err.get("error", {}).get("code")
            except Exception:
                msg = resp.text or f"HTTP {resp.status_code}"
                code_err = None
            logger.warning(
                "Meta token exchange failed: status=%s message=%s code=%s redirect_uri_sent=%s",
                resp.status_code,
                msg,
                code_err,
                uri,
            )
            if resp.status_code == 400:
                if "been used" in str(msg).lower() or "expired" in str(msg).lower() or code_err == 100:
                    raise ValueError(
                        "This authorization code has already been used or has expired. "
                        "Common causes: (1) The callback was called twice (e.g. page refresh or duplicate request)—call it only once. "
                        "(2) redirect_uri in the token exchange did not match the one used in /api/auth/meta—if you used a custom redirect_uri there, pass the same redirect_uri to this callback. "
                        "(3) The code expired (~10 min). Please start the login flow again from /api/auth/meta."
                    ) from None
                raise ValueError(f"Meta token exchange failed: {msg}") from None
            resp.raise_for_status()
    return resp.json()


def get_long_lived_token(short_lived_token: str) -> dict:
    """Exchange short-lived token for long-lived token (~60 days)."""
    url = "https://graph.facebook.com/v18.0/oauth/access_token"
    params = {
        "grant_type": "fb_exchange_token",
        "client_id": settings.meta_app_id,
        "client_secret": settings.meta_app_secret,
        "fb_exchange_token": short_lived_token,
    }
    with httpx.Client() as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
    return resp.json()
