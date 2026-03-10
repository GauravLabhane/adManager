from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.db.models import Event, Lead
from app.schemas.lead_event import EventCreate, EventRead
from app.services.capi import hash_value, build_fbc_from_fbclid, send_event

router = APIRouter(prefix="/events", tags=["events"])


@router.post("", response_model=EventRead)
def create_event(data: EventCreate, db: Session = Depends(get_db)) -> Event:
    lead = db.query(Lead).filter(Lead.id == data.lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    event = Event(
        lead_id=data.lead_id,
        event_name=data.event_name,
        event_time=data.event_time,
        sent_to_meta=False,
    )
    db.add(event)
    db.flush()

    # Send to Meta CAPI in same request (v1)
    from app.db.models import MetaAuthorization
    auth = db.query(MetaAuthorization).filter(MetaAuthorization.client_id.is_(None)).first()
    if auth and auth.pixel_id:
        user_data = data.user_data or {}
        if "em" not in user_data and lead.email:
            user_data["em"] = hash_value(lead.email)
        if "ph" not in user_data and lead.phone:
            user_data["ph"] = hash_value(lead.phone)
        if "fbc" not in user_data and lead.fbclid:
            user_data["fbc"] = build_fbc_from_fbclid(lead.fbclid) or ""
        try:
            send_event(
                pixel_id=auth.pixel_id,
                access_token=auth.access_token,
                event_name=data.event_name,
                event_time=int(data.event_time.timestamp()),
                action_source="website",
                user_data=user_data,
                custom_data=data.custom_data,
            )
            event.sent_to_meta = True
        except Exception:
            pass  # leave sent_to_meta False
    db.commit()
    db.refresh(event)
    return event


@router.get("/{event_id}", response_model=EventRead)
def get_event(event_id: UUID, db: Session = Depends(get_db)) -> Event:
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return event
