"""
Meta Conversions API client: send events (hashed user_data, fbc, custom_data).
"""
import hashlib
import time
from typing import Any


def hash_value(value: str) -> str:
    """SHA256 hash for CAPI user_data (email, phone)."""
    if not value or not value.strip():
        return ""
    return hashlib.sha256(value.strip().lower().encode()).hexdigest()


def build_fbc_from_fbclid(fbclid: str | None) -> str | None:
    """Build fbc cookie value from fbclid (e.g. fb.1.123456789.987654321)."""
    if not fbclid:
        return None
    return f"fb.1.{int(time.time() * 1000)}.{fbclid}"


def send_event(
    pixel_id: str,
    access_token: str,
    event_name: str,
    event_time: int,
    action_source: str,
    user_data: dict[str, str | None],
    custom_data: dict[str, Any] | None = None,
) -> bool:
    """
    POST to Meta Conversions API.
    user_data can include: hashed email, hashed phone, fbc, client_ip_address, etc.
    """
    import httpx
    # Meta CAPI: user_data em/ph can be array of hashes
    ud = {}
    for k, v in user_data.items():
        if v is None:
            continue
        ud[k] = [v] if k in ("em", "ph") else v
    payload = {
        "data": [
            {
                "event_name": event_name,
                "event_time": event_time,
                "action_source": action_source,
                "user_data": ud,
                **({"custom_data": custom_data} if custom_data else {}),
            }
        ]
    }
    url = f"https://graph.facebook.com/v18.0/{pixel_id}/events"
    params = {"access_token": access_token}
    with httpx.Client() as client:
        resp = client.post(url, params=params, json=payload)
        resp.raise_for_status()
    return True
