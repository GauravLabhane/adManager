from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.db.models import Lead, Client
from app.schemas.lead_event import LeadCreate, LeadRead

router = APIRouter(prefix="/leads", tags=["leads"])


@router.post("", response_model=LeadRead)
def create_lead(data: LeadCreate, db: Session = Depends(get_db)) -> Lead:
    client = db.query(Client).filter(Client.id == data.client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    lead = Lead(
        client_id=data.client_id,
        name=data.name,
        email=data.email,
        phone=data.phone,
        fbclid=data.fbclid,
        ad_id=data.ad_id,
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return lead


@router.get("/{lead_id}", response_model=LeadRead)
def get_lead(lead_id: UUID, db: Session = Depends(get_db)) -> Lead:
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return lead
