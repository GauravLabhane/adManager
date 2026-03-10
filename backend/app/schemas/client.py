from uuid import UUID
from pydantic import BaseModel, EmailStr


class ClientBase(BaseModel):
    name: str
    email: str
    website_url: str | None = None


class ClientCreate(ClientBase):
    ad_account_id: str | None = None


class ClientUpdate(BaseModel):
    name: str | None = None
    email: str | None = None
    ad_account_id: str | None = None
    website_url: str | None = None


class ClientRead(ClientBase):
    id: UUID
    ad_account_id: str | None = None
    pixel_id: str | None = None
    page_id: str | None = None

    class Config:
        from_attributes = True
