"""Conversion API: POST /conversion - match by fbclid, store conversion, send to Meta CAPI."""
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.db.models import Click, Conversion, MetaAuthorization
from app.services.capi import build_fbc_from_fbclid, hash_value, send_event

router = APIRouter(prefix="/conversion", tags=["conversion"])


class ConversionCreate(BaseModel):
    fbclid: str
    event: str  # e.g. Lead, Purchase
    email: str | None = None
    phone: str | None = None
    value: Decimal | None = None


@router.post("")
def create_conversion(data: ConversionCreate, db: Session = Depends(get_db)) -> dict:
    """
    Find click by fbclid, store conversion, send event to Meta CAPI.
    Client website should call this when a conversion happens (e.g. lead form submit).
    """
    click = (
        db.query(Click)
        .filter(Click.fbclid == data.fbclid)
        .order_by(Click.timestamp.desc())
        .first()
    )
    if not click:
        raise HTTPException(
            status_code=404,
            detail="No click found for this fbclid. User may not have come from an ad.",
        )
    conversion = Conversion(
        click_id=click.id,
        event_name=data.event,
        email=data.email,
        phone=data.phone,
        value=data.value,
    )
    db.add(conversion)
    db.flush()

    campaign = click.campaign
    client = campaign.client
    pixel_id = client.pixel_id if client else None
    now = datetime.now(timezone.utc)
    auth = None
    if client:
        auth = (
            db.query(MetaAuthorization)
            .filter(MetaAuthorization.client_id == client.id, MetaAuthorization.token_expiry > now)
            .first()
        )
    if not auth:
        auth = (
            db.query(MetaAuthorization)
            .filter(MetaAuthorization.client_id.is_(None), MetaAuthorization.token_expiry > now)
            .first()
        )
    if not pixel_id and auth:
        pixel_id = auth.pixel_id
    if pixel_id and auth:
        user_data = {}
        if data.email:
            user_data["em"] = hash_value(data.email)
        if data.phone:
            user_data["ph"] = hash_value(data.phone)
        user_data["fbc"] = build_fbc_from_fbclid(data.fbclid) or ""
        try:
            send_event(
                pixel_id=pixel_id,
                access_token=auth.access_token,
                event_name=data.event,
                event_time=int(conversion.timestamp.timestamp()),
                action_source="website",
                user_data=user_data,
                custom_data={"value": float(data.value)} if data.value is not None else None,
            )
        except Exception:
            pass

    db.commit()
    return {"message": "Conversion recorded", "conversion_id": str(conversion.id)}
