from datetime import datetime
from uuid import UUID
from pydantic import BaseModel


class LeadCreate(BaseModel):
    client_id: UUID
    name: str
    email: str
    phone: str | None = None
    fbclid: str | None = None
    ad_id: UUID | None = None


class LeadRead(BaseModel):
    id: UUID
    client_id: UUID
    name: str
    email: str
    phone: str | None
    fbclid: str | None
    ad_id: UUID | None
    created_at: datetime

    class Config:
        from_attributes = True


class EventCreate(BaseModel):
    lead_id: UUID
    event_name: str  # PageView | Lead | Purchase | Signup
    event_time: datetime
    user_data: dict[str, str] | None = None  # hashed email/phone, fbc, etc.
    custom_data: dict | None = None


class EventRead(BaseModel):
    id: UUID
    lead_id: UUID
    event_name: str
    event_time: datetime
    sent_to_meta: bool

    class Config:
        from_attributes = True
