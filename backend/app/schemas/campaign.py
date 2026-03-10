from datetime import datetime
from decimal import Decimal
from uuid import UUID
from typing import Any
from pydantic import BaseModel


class AdSetBase(BaseModel):
    budget: Decimal
    targeting: dict[str, Any] | None = None


class AdSetCreate(AdSetBase):
    pass


class AdSetRead(AdSetBase):
    id: UUID
    campaign_id: UUID
    meta_adset_id: str | None
    status: str

    class Config:
        from_attributes = True


class CreativeBase(BaseModel):
    title: str
    body: str
    destination_url: str


class CreativeCreate(CreativeBase):
    pass


class CreativeRead(CreativeBase):
    id: UUID
    image_hash: str | None

    class Config:
        from_attributes = True


class AdBase(BaseModel):
    creative_id: UUID | None = None  # Optional when creating draft; backend assigns from created creative


class AdCreate(AdBase):
    pass


class AdRead(AdBase):
    id: UUID
    adset_id: UUID
    meta_ad_id: str | None
    status: str

    class Config:
        from_attributes = True


class CampaignBase(BaseModel):
    name: str
    objective: str
    budget: Decimal | None = None


class CampaignCreate(CampaignBase):
    client_id: UUID
    adsets: list[AdSetCreate] = []
    creatives: list[CreativeCreate] = []
    ads: list[AdCreate] = []


class CampaignRead(CampaignBase):
    id: UUID
    client_id: UUID
    meta_campaign_id: str | None
    status: str
    budget: Decimal | None
    created_at: datetime

    class Config:
        from_attributes = True
