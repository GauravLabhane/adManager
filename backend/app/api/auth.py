import logging
import time
from uuid import UUID
from urllib.parse import urlencode

from pydantic import BaseModel

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import settings
from app.db.models import Client, MetaAuthorization
from app.services.meta_oauth import exchange_code_for_token, get_long_lived_token
from app.services.meta_marketing import fetch_partner_business_and_page

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)

# Idempotency: codes we already exchanged successfully (code -> expiry timestamp). Avoids 400 on refresh/duplicate.
_RECENTLY_EXCHANGED_CODES: dict[str, float] = {}
_CODE_REUSE_TTL_SEC = 600  # 10 min


def _build_meta_oauth_url(
    redirect_uri: str | None = None,
    state: str | None = None,
) -> str:
    uri = redirect_uri or settings.meta_redirect_uri_resolved
    params = {
        "client_id": settings.meta_app_id,
        "redirect_uri": uri,
        "scope": ",".join(
            [
                "ads_management",
                "ads_read",
                "business_management",
                "pages_show_list",
                "pages_read_engagement",
            ]
        ),
        "response_type": "code",
    }
    if state:
        params["state"] = state
    return f"https://www.facebook.com/v18.0/dialog/oauth?{urlencode(params)}"


@router.get("/meta", response_model=None)
def auth_meta_redirect(
    redirect_uri: str | None = Query(None),
    redirect: bool = Query(False, description="If true, respond with 302 redirect to Meta (for opening in browser)"),
    client_id: UUID | None = Query(None, description="If set, token will be stored for this client; Meta echoes it back via state."),
    db: Session = Depends(get_db),
) -> dict | RedirectResponse:
    """Get Meta OAuth URL. Pass client_id to link the token to a client; we send it as state to Meta and Meta echoes state back in the callback (Meta does not send clientId). Omit client_id for partner (global) connection."""
    logger.debug("auth_meta_redirect: redirect_uri=%s redirect=%s client_id=%s", redirect_uri, redirect, client_id)
    if client_id is not None:
        client = db.query(Client).filter(Client.id == client_id).first()
        if not client:
            logger.warning("auth_meta_redirect: client not found client_id=%s", client_id)
            raise HTTPException(status_code=404, detail="Client not found")
    state = str(client_id) if client_id is not None else None
    url = _build_meta_oauth_url(redirect_uri, state=state)
    logger.debug("auth_meta_redirect: state=%s redirect_uri_in_url=%s", state, redirect_uri or settings.meta_redirect_uri_resolved)
    if redirect:
        return RedirectResponse(url=url, status_code=302)
    return {"redirect_url": url}


@router.get("/meta/debug")
def auth_meta_debug() -> dict:
    """Return redirect_uri and app_url used for Meta OAuth (no secrets). Use to verify config matches the URL you open."""
    return {
        "app_url": settings.app_url,
        "meta_redirect_uri_resolved": settings.meta_redirect_uri_resolved,
        "hint": "When you start the flow, the redirect_uri sent to Meta must match this exactly. When you land on the callback, the server uses this same URI for the token exchange.",
    }


class PartnerMetaUpdate(BaseModel):
    business_id: str | None = None
    page_id: str | None = None


@router.patch("/meta/partner")
def auth_meta_update_partner(body: PartnerMetaUpdate, db: Session = Depends(get_db)) -> dict:
    """Set partner Meta business_id and/or page_id (meta_authorizations where client_id IS NULL). Required for publishing campaigns when clients have no ad account."""
    auth = db.query(MetaAuthorization).filter(MetaAuthorization.client_id.is_(None)).first()
    if not auth:
        raise HTTPException(status_code=404, detail="No partner Meta connection; connect via /api/auth/meta first.")
    if body.business_id is not None:
        auth.business_id = body.business_id.strip() or None
    if body.page_id is not None:
        auth.page_id = body.page_id.strip() or None
    db.commit()
    db.refresh(auth)
    return {"message": "Partner meta updated", "business_id": auth.business_id, "page_id": auth.page_id}


@router.post("/meta/clear-code-cache")
def auth_meta_clear_code_cache() -> dict:
    """Clear the in-memory cache of recently exchanged OAuth codes. After this, duplicate callback requests will call Meta again (and get 400 if the code was already used). Useful for testing or to force re-exchange."""
    n = len(_RECENTLY_EXCHANGED_CODES)
    _RECENTLY_EXCHANGED_CODES.clear()
    logger.info("meta_clear_code_cache: cleared %d entries", n)
    return {"cleared": n, "message": "Code cache cleared. Next callback with a reused code will hit Meta (may 400 if code expired/used)."}


def _check_token_valid(token: str) -> dict:
    """Validate token with Graph API /me. Returns {connected, meta_user_id?, meta_name?, reason?}."""
    import httpx
    try:
        r = httpx.get(
            "https://graph.facebook.com/v18.0/me",
            params={"fields": "id,name", "access_token": token},
            timeout=10.0,
        )
        if r.status_code != 200:
            return {"connected": False, "reason": r.text or f"Graph API returned {r.status_code}"}
        data = r.json()
        return {"connected": True, "meta_user_id": data.get("id"), "meta_name": data.get("name")}
    except Exception as e:
        return {"connected": False, "reason": str(e)}


@router.get("/meta/status")
def auth_meta_status(
    client_id: UUID | None = Query(None, description="If set, check this client's Meta connection only (no partner fallback); otherwise partner."),
    db: Session = Depends(get_db),
) -> dict:
    """Check if Meta token is stored and valid. Without client_id = partner only. With client_id = this client's own connection only (do not fall back to partner)."""
    from app.services.meta_marketing import get_partner_token
    from datetime import datetime, timezone

    if client_id is not None:
        client = db.query(Client).filter(Client.id == client_id).first()
        if not client:
            raise HTTPException(status_code=404, detail="Client not found")
        auth = db.query(MetaAuthorization).filter(
            MetaAuthorization.client_id == client_id,
            MetaAuthorization.token_expiry > datetime.now(timezone.utc),
        ).first()
        token = auth.access_token if auth else None
        if not token:
            return {"connected": False, "reason": "Client has not connected Meta. Use Connect Facebook for this client."}
    else:
        token = get_partner_token(db)
        if not token:
            return {"connected": False, "reason": "No token or token expired"}
    result = _check_token_valid(token)
    return result


@router.get("/meta/callback")
def auth_meta_callback(
    code: str = Query(..., description="Authorization code from Meta (Meta sends this in the callback URL)."),
    state: str | None = Query(None, description="Echoed by Meta—we send this when starting the flow (e.g. client UUID); Meta does not send clientId, only state. When present we treat state as client_id."),
    redirect_uri: str | None = Query(None, description="Must match the redirect_uri used when starting the flow at /api/auth/meta (required if that was a custom URI)."),
    db: Session = Depends(get_db),
) -> dict:
    """Exchange code for long-lived token and store.
    Meta redirects here with code and state only (no clientId). We pass state=client_id when starting the flow at /api/auth/meta; Meta echoes state back here and we use it to link the token to that client. No state = partner (global) row."""
    logger.info(
        "meta_callback: entry state=%s redirect_uri_param=%s code_len=%d",
        state,
        redirect_uri,
        len(code) if code else 0,
    )
    now = time.time()
    # Idempotency: if we already exchanged this code recently, return 200 without calling Meta (avoids 400 on refresh/duplicate)
    if code in _RECENTLY_EXCHANGED_CODES and _RECENTLY_EXCHANGED_CODES[code] > now:
        logger.info("meta_callback: code already exchanged, returning idempotent 200")
        client_id_resolved: UUID | None = None
        if state:
            try:
                client_id_resolved = UUID(state)
                client = db.query(Client).filter(Client.id == client_id_resolved).first()
                if not client:
                    raise HTTPException(status_code=400, detail="Invalid state: client not found")
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid state: not a valid client id")
        if settings.frontend_url:
            return RedirectResponse(url=f"{settings.frontend_url.rstrip('/')}?meta_connected=1", status_code=302)
        if client_id_resolved:
            return {"message": "Meta account connected for client", "id": "idempotent", "client_id": str(client_id_resolved)}
        return {"message": "Partner Meta account connected", "id": "idempotent"}

    redirect_uri_used = redirect_uri or settings.meta_redirect_uri_resolved
    logger.debug("meta_callback: redirect_uri_used=%s", redirect_uri_used)
    if redirect_uri is not None and not settings.is_allowed_meta_redirect_uri(redirect_uri):
        logger.warning("meta_callback: redirect_uri not allowed: %s", redirect_uri)
        raise HTTPException(status_code=400, detail="redirect_uri not allowed; add it to META_ALLOWED_REDIRECT_URIS or use the default callback URL.")
    try:
        short_lived = exchange_code_for_token(code, redirect_uri=redirect_uri)
        logger.debug("meta_callback: short_lived token received")
    except ValueError as e:
        logger.warning("meta_callback: token exchange failed: %s", e)
        raise HTTPException(status_code=400, detail=str(e))
    from datetime import datetime, timezone, timedelta
    long_lived = get_long_lived_token(short_lived["access_token"])
    logger.debug("meta_callback: long_lived token received expires_in=%s", long_lived.get("expires_in"))
    expires_at = long_lived.get("expires_in")
    token_expiry = (
        datetime.now(timezone.utc) + timedelta(seconds=expires_at)
        if expires_at
        else datetime.now(timezone.utc) + timedelta(days=60)
    )
    client_id: UUID | None = None
    if state:
        try:
            client_id = UUID(state)
            client = db.query(Client).filter(Client.id == client_id).first()
            if not client:
                logger.warning("meta_callback: client not found for state=%s", state)
                raise HTTPException(status_code=400, detail="Invalid state: client not found")
            logger.debug("meta_callback: client_id=%s resolved", client_id)
        except ValueError:
            logger.warning("meta_callback: invalid state (not a UUID): %s", state)
            raise HTTPException(status_code=400, detail="Invalid state: not a valid client id")

    existing = (
        db.query(MetaAuthorization).filter(MetaAuthorization.client_id == client_id).first()
        if client_id is not None
        else db.query(MetaAuthorization).filter(MetaAuthorization.client_id.is_(None)).first()
    )
    if existing:
        existing.access_token = long_lived["access_token"]
        existing.token_expiry = token_expiry
        db.commit()
        db.refresh(existing)
        auth = existing
        logger.info("meta_callback: updated existing auth id=%s client_id=%s", auth.id, client_id)
    else:
        auth = MetaAuthorization(
            client_id=client_id,
            access_token=long_lived["access_token"],
            token_expiry=token_expiry,
            ad_account_id=None,
            business_id=None,
        )
        db.add(auth)
        db.commit()
        db.refresh(auth)
        logger.info("meta_callback: created new auth id=%s client_id=%s", auth.id, client_id)

    # When this is the partner connection (no client_id), fetch and store business_id + page_id from Meta
    if client_id is None:
        try:
            bid, pid = fetch_partner_business_and_page(auth.access_token)
            if bid or pid:
                auth.business_id = bid or auth.business_id
                auth.page_id = pid or auth.page_id
                db.commit()
                db.refresh(auth)
                logger.info("meta_callback: partner business_id=%s page_id=%s", auth.business_id, auth.page_id)
        except Exception as e:
            logger.warning("meta_callback: could not fetch partner business/page: %s", e)

    # Remember this code so duplicate/refresh returns 200 instead of calling Meta again
    _RECENTLY_EXCHANGED_CODES[code] = time.time() + _CODE_REUSE_TTL_SEC
    # Prune expired entries
    for k in list(_RECENTLY_EXCHANGED_CODES.keys()):
        if _RECENTLY_EXCHANGED_CODES[k] <= time.time():
            del _RECENTLY_EXCHANGED_CODES[k]

    if settings.frontend_url:
        base = settings.frontend_url.rstrip("/")
        q = "meta_connected=1"
        if client_id:
            q += f"&client_id={client_id}"
        logger.debug("meta_callback: redirecting to frontend %s", base)
        return RedirectResponse(url=f"{base}?{q}", status_code=302)
    if client_id:
        return {"message": "Meta account connected for client", "id": str(auth.id), "client_id": str(client_id)}
    return {"message": "Partner Meta account connected", "id": str(auth.id)}
