"""
Meta Marketing API client via HTTP (Graph API).
Used for: create ad account, campaign, ad set, creative, ad; upload image; set status.
"""
import json
from typing import Any

import httpx

GRAPH_API_VERSION = "v18.0"
BASE_URL = f"https://graph.facebook.com/{GRAPH_API_VERSION}"


def fetch_partner_business_and_page(access_token: str) -> tuple[str | None, str | None]:
    """
    Fetch the first Business Manager ID and first Page ID for the token user.
    Used after partner OAuth to auto-fill meta_authorizations.business_id and page_id.
    Returns (business_id, page_id); either can be None if not available.
    """
    business_id: str | None = None
    page_id: str | None = None
    with httpx.Client() as client:
        # GET /me/businesses - requires business_management
        r = client.get(
            f"{BASE_URL}/me/businesses",
            params={"access_token": access_token, "fields": "id,name"},
            timeout=10.0,
        )
        if r.status_code == 200:
            data = r.json()
            items = data.get("data") or []
            if items:
                business_id = str(items[0].get("id", "")).strip() or None
        # GET /me/accounts - Facebook Pages the user manages
        r2 = client.get(
            f"{BASE_URL}/me/accounts",
            params={"access_token": access_token, "fields": "id,name"},
            timeout=10.0,
        )
        if r2.status_code == 200:
            data2 = r2.json()
            items2 = data2.get("data") or []
            if items2:
                page_id = str(items2[0].get("id", "")).strip() or None
    return (business_id, page_id)


def fetch_pages_for_token(access_token: str) -> list[dict[str, str]]:
    """
    Fetch Facebook Pages the token user can manage. GET /me/accounts.
    Returns list of {"id": "...", "name": "..."}.
    """
    with httpx.Client() as client:
        r = client.get(
            f"{BASE_URL}/me/accounts",
            params={"access_token": access_token, "fields": "id,name"},
            timeout=10.0,
        )
        if r.status_code != 200:
            return []
        data = r.json()
        items = data.get("data") or []
        return [{"id": str(p.get("id", "")), "name": str(p.get("name", ""))} for p in items]


def create_pixel_for_ad_account(access_token: str, ad_account_id: str, name: str) -> dict:
    """
    Create an Ads Pixel for the ad account. POST /act_{id}/adspixels.
    Returns dict with pixel id (e.g. {"id": "123456"}).
    """
    act = _ensure_act(ad_account_id)
    url = f"{BASE_URL}/{act}/adspixels"
    payload = {
        "name": (name or "Pixel")[:100],
        "access_token": access_token,
    }
    with httpx.Client() as client:
        resp = client.post(url, data=payload)
        resp.raise_for_status()
    return resp.json()


def _ensure_act(ad_account_id: str) -> str:
    """Ensure ad account id has act_ prefix."""
    s = str(ad_account_id).strip()
    return s if s.startswith("act_") else f"act_{s}"


def get_partner_token(db_session: Any) -> str | None:
    """Get the partner long-lived token from meta_authorizations (client_id IS NULL)."""
    from app.db.models import MetaAuthorization
    from datetime import datetime, timezone

    row = db_session.query(MetaAuthorization).filter(
        MetaAuthorization.client_id.is_(None),
        MetaAuthorization.token_expiry > datetime.now(timezone.utc),
    ).first()
    return row.access_token if row else None


def get_token_for_client(db_session: Any, client_id: Any) -> str | None:
    """Get token for this client if they have a valid meta_authorization; otherwise partner token."""
    from app.db.models import MetaAuthorization
    from datetime import datetime, timezone

    row = db_session.query(MetaAuthorization).filter(
        MetaAuthorization.client_id == client_id,
        MetaAuthorization.token_expiry > datetime.now(timezone.utc),
    ).first()
    if row:
        return row.access_token
    return get_partner_token(db_session)


def create_ad_account_for_client(access_token: str, business_id: str, name: str) -> dict:
    """
    Create an ad account under the partner Business Manager.
    POST /{business_id}/adaccount
    Required: name, currency, timezone_id, end_advertiser, media_agency, partner.
    """
    url = f"{BASE_URL}/{business_id.strip()}/adaccount"
    payload = {
        "name": name[:100] if name else "Ad Account",
        "currency": "USD",
        "timezone_id": "1",
        "end_advertiser": "NONE",
        "media_agency": "NONE",
        "partner": "NONE",
        "access_token": access_token,
    }
    with httpx.Client() as client:
        resp = client.post(url, data=payload)
        resp.raise_for_status()
    data = resp.json()
    # Response may contain id or ad_account_id; normalize to {id: "act_xxx"}
    if "ad_account_id" in data and "id" not in data:
        data["id"] = data["ad_account_id"]
    if "id" in data and not str(data["id"]).startswith("act_"):
        data["id"] = f"act_{data['id']}"
    return data


def create_campaign(access_token: str, ad_account_id: str, name: str, objective: str) -> dict:
    """Create campaign in Meta (status PAUSED). POST /act_{id}/campaigns."""
    act = _ensure_act(ad_account_id)
    url = f"{BASE_URL}/{act}/campaigns"
    payload = {
        "name": name,
        "objective": objective.upper() if objective else "OUTCOME_TRAFFIC",
        "status": "PAUSED",
        "special_ad_categories": "[]",  # Required by Meta; empty = not in special category
        "is_adset_budget_sharing_enabled": "0",
        "access_token": access_token,
    }
    with httpx.Client() as client:
        resp = client.post(url, data=payload)
        resp.raise_for_status()
    return resp.json()


def create_ad_set(
    access_token: str,
    campaign_id: str,
    ad_account_id: str,
    budget: float,
    targeting: dict[str, Any],
) -> dict:
    """
    Create ad set. POST /act_{id}/adsets.
    budget in dollars; converted to cents for daily_budget.
    """
    act = _ensure_act(ad_account_id)
    url = f"{BASE_URL}/{act}/adsets"
    daily_budget_cents = int(round(float(budget) * 100))
    if daily_budget_cents < 100:
        daily_budget_cents = 100
    targeting_json = targeting if targeting else {"geo_locations": {"countries": ["US"]}, "facebook_positions": ["feed"]}
    if isinstance(targeting_json, dict):
        targeting_str = json.dumps(targeting_json)
    else:
        targeting_str = str(targeting_json)
    payload = {
        "name": f"Ad set for campaign {campaign_id}"[:200],
        "campaign_id": str(campaign_id),
        "daily_budget": str(daily_budget_cents),
        "optimization_goal": "LINK_CLICKS",
        "billing_event": "IMPRESSIONS",
        "bid_amount": "100",
        "targeting": targeting_str,
        "status": "PAUSED",
        "access_token": access_token,
    }
    with httpx.Client() as client:
        resp = client.post(url, data=payload)
        resp.raise_for_status()
    return resp.json()


def upload_ad_image(access_token: str, ad_account_id: str, image_url_or_bytes: str | bytes) -> str:
    """
    Upload image and return image hash.
    If image_url_or_bytes is a URL, we fetch it and upload bytes (Meta requires bytes).
    POST /act_{id}/adimages with multipart.
    """
    act = _ensure_act(ad_account_id)
    url = f"{BASE_URL}/{act}/adimages"

    if isinstance(image_url_or_bytes, str) and (
        image_url_or_bytes.startswith("http://") or image_url_or_bytes.startswith("https://")
    ):
        with httpx.Client() as client:
            r = client.get(image_url_or_bytes)
            r.raise_for_status()
            image_bytes = r.content
        filename = "image.jpg"
    elif isinstance(image_url_or_bytes, bytes):
        image_bytes = image_url_or_bytes
        filename = "image.jpg"
    else:
        raise ValueError("image_url_or_bytes must be a URL string or bytes")

    files = {"bytes": (filename, image_bytes)}
    data = {"access_token": access_token}
    with httpx.Client() as client:
        resp = client.post(url, data=data, files=files)
        resp.raise_for_status()
    result = resp.json()
    # Response: {"images": {"<hash>": {"hash": "...", ...}} or direct "images" with hash
    if "images" in result:
        images = result["images"]
        if isinstance(images, dict):
            for key, val in images.items():
                if isinstance(val, dict) and "hash" in val:
                    return val["hash"]
                return key
        if isinstance(images, list) and images:
            return images[0].get("hash", images[0])
    raise ValueError(f"Unexpected adimages response: {result}")


def create_ad_creative(
    access_token: str,
    page_id: str,
    message: str,
    image_hash: str,
    destination_url: str,
    ad_account_id: str,
    title: str = "",
) -> dict:
    """
    Create ad creative (link ad with image). POST /act_{id}/adcreatives.
    object_story_spec with link_data: image_hash, link, message, call_to_action.
    page_id must be a valid Facebook Page ID (partner must have connected a Page in OAuth).
    """
    act = _ensure_act(ad_account_id)
    url = f"{BASE_URL}/{act}/adcreatives"
    object_story_spec = {
        "page_id": str(page_id),
        "link_data": {
            "image_hash": image_hash,
            "link": destination_url,
            "message": message,
            "name": title or message[:30] if message else "Ad",
            "call_to_action": {"type": "LEARN_MORE"},
        },
    }
    payload = {
        "name": (title or message)[:100],
        "object_story_spec": json.dumps(object_story_spec),
        "access_token": access_token,
    }
    with httpx.Client() as client:
        resp = client.post(url, data=payload)
        resp.raise_for_status()
    return resp.json()


def create_ad(
    access_token: str,
    ad_account_id: str,
    adset_id: str,
    creative_id: str,
    name: str = "Ad",
) -> dict:
    """Create ad. POST /act_{id}/ads with adset_id and creative."""
    act = _ensure_act(ad_account_id)
    url = f"{BASE_URL}/{act}/ads"
    payload = {
        "name": name[:200],
        "adset_id": str(adset_id),
        "creative": json.dumps({"creative_id": str(creative_id)}),
        "status": "PAUSED",
        "access_token": access_token,
    }
    with httpx.Client() as client:
        resp = client.post(url, data=payload)
        resp.raise_for_status()
    return resp.json()


def set_campaign_status(access_token: str, campaign_id: str, status: str) -> None:
    """Update campaign status. POST /{campaign_id} with status=ACTIVE|PAUSED."""
    url = f"{BASE_URL}/{campaign_id}"
    payload = {"status": status.upper(), "access_token": access_token}
    with httpx.Client() as client:
        resp = client.post(url, data=payload)
        resp.raise_for_status()


def set_ad_status(access_token: str, ad_id: str, status: str) -> None:
    """Update ad status. POST /{ad_id} with status=ACTIVE|PAUSED."""
    url = f"{BASE_URL}/{ad_id}"
    payload = {"status": status.upper(), "access_token": access_token}
    with httpx.Client() as client:
        resp = client.post(url, data=payload)
        resp.raise_for_status()
