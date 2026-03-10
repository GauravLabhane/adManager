import logging
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from app.api.deps import get_db
from app.db.models import Client
from app.schemas.client import ClientCreate, ClientUpdate, ClientRead
from app.services.meta_marketing import get_token_for_client, fetch_pages_for_token, get_partner_token, create_pixel_for_ad_account

router = APIRouter(prefix="/clients", tags=["clients"])


class ConnectPageBody(BaseModel):
    page_id: str


class MetaPageRead(BaseModel):
    id: str
    name: str


@router.get("", response_model=list[ClientRead])
def list_clients(db: Session = Depends(get_db)) -> list[Client]:
    return db.query(Client).all()


@router.post("", response_model=ClientRead)
def create_client(data: ClientCreate, db: Session = Depends(get_db)) -> Client:
    client = Client(
        name=data.name,
        email=data.email,
        ad_account_id=data.ad_account_id,
        website_url=data.website_url,
    )
    db.add(client)
    db.commit()
    db.refresh(client)
    return client


@router.get("/{client_id}", response_model=ClientRead)
def get_client(client_id: UUID, db: Session = Depends(get_db)) -> Client:
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    return client


@router.patch("/{client_id}", response_model=ClientRead)
def update_client(client_id: UUID, data: ClientUpdate, db: Session = Depends(get_db)) -> Client:
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    if data.name is not None:
        client.name = data.name
    if data.email is not None:
        client.email = data.email
    if data.ad_account_id is not None:
        client.ad_account_id = data.ad_account_id
    if data.website_url is not None:
        client.website_url = data.website_url
    db.commit()
    db.refresh(client)
    return client


@router.post("/{client_id}/ad-account")
def create_ad_account_for_client(client_id: UUID, db: Session = Depends(get_db)) -> dict:
    """Explicitly create a Meta ad account for this client (Model B)."""
    from app.services.meta_marketing import get_partner_token, create_ad_account_for_client as create_aa
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    if client.ad_account_id:
        return {"message": "Client already has an ad account", "ad_account_id": client.ad_account_id}
    token = get_partner_token(db)
    if not token:
        raise HTTPException(status_code=503, detail="Partner Meta not connected or token expired")
    # Need business_id from partner auth
    from app.db.models import MetaAuthorization
    auth = db.query(MetaAuthorization).filter(MetaAuthorization.client_id.is_(None)).first()
    business_id = auth.business_id if auth else None
    if not business_id:
        raise HTTPException(status_code=503, detail="Partner business_id not set")
    try:
        result = create_aa(token, business_id, f"Ad account for {client.name}")
    except Exception as e:
        detail = str(e)
        meta_code = None
        if hasattr(e, "response") and getattr(e.response, "text", None):
            try:
                err = e.response.json()
                meta_code = err.get("error", {}).get("code")
                msg = err.get("error", {}).get("message", err.get("error", {}).get("error_user_msg", e.response.text))
                code = err.get("error", {}).get("code", "")
                detail = f"{msg}" + (f" (code {code})" if code else "")
            except Exception:
                detail = e.response.text
        logger.exception("Create ad account failed (client_id=%s): %s", client_id, detail)
        # Meta 4xx (e.g. limit exceeded 3979) → 400 so UI shows message; 5xx/network → 502
        status = 400 if (hasattr(e, "response") and getattr(e.response, "status_code", None) and 400 <= e.response.status_code < 500) else 502
        hint = " Remove unused ad accounts in Business Manager or request a limit increase from Meta." if str(meta_code) == "3979" else ""
        raise HTTPException(status_code=status, detail=f"Meta API error: {detail}.{hint}")
    ad_account_id = result.get("id", "").replace("act_", "") if isinstance(result.get("id"), str) else str(result.get("id", ""))
    if ad_account_id:
        client.ad_account_id = f"act_{ad_account_id}" if not ad_account_id.startswith("act_") else ad_account_id
        db.commit()
    return {"ad_account_id": client.ad_account_id}


@router.get("/{client_id}/meta/pages", response_model=list[MetaPageRead])
def get_client_meta_pages(client_id: UUID, db: Session = Depends(get_db)) -> list[MetaPageRead]:
    """Fetch Facebook Pages the client can manage. Client must have connected Meta first (GET /api/auth/meta?client_id=...)."""
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    token = get_token_for_client(db, client_id)
    if not token:
        raise HTTPException(
            status_code=400,
            detail="Client has not connected Meta. Redirect to GET /api/auth/meta?client_id={client_id} first.",
        )
    pages = fetch_pages_for_token(token)
    return [MetaPageRead(id=p["id"], name=p["name"]) for p in pages]


@router.post("/{client_id}/connect-page")
def connect_page(client_id: UUID, body: ConnectPageBody, db: Session = Depends(get_db)) -> dict:
    """Store the selected Facebook Page for this client. Call after fetching pages via GET .../meta/pages."""
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    client.page_id = body.page_id.strip() or None
    db.commit()
    db.refresh(client)
    return {"message": "Page connected", "page_id": client.page_id}


@router.post("/{client_id}/pixel")
def create_pixel_for_client(client_id: UUID, db: Session = Depends(get_db)) -> dict:
    """Create a Meta pixel for this client's ad account and store pixel_id on client."""
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    if not client.ad_account_id:
        raise HTTPException(status_code=400, detail="Client has no ad account. Create one via POST /clients/{id}/ad-account first.")
    if client.pixel_id:
        return {"message": "Client already has a pixel", "pixel_id": client.pixel_id}
    token = get_partner_token(db)
    if not token:
        raise HTTPException(status_code=503, detail="Partner Meta not connected or token expired")
    try:
        result = create_pixel_for_ad_account(token, client.ad_account_id, f"Pixel for {client.name}")
    except Exception as e:
        detail = str(e)
        if hasattr(e, "response") and getattr(e.response, "text", None):
            detail = e.response.text
        raise HTTPException(status_code=502, detail=f"Meta API error: {detail}")
    pixel_id = result.get("id")
    if pixel_id:
        client.pixel_id = str(pixel_id)
        db.commit()
        db.refresh(client)
    return {"pixel_id": client.pixel_id}
