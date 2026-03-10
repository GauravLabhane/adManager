from uuid import UUID
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.db.models import AdInsight, Campaign, Lead, Client, Click, Conversion

router = APIRouter(tags=["dashboard"])


class InsightRead(BaseModel):
    id: str
    meta_campaign_id: str
    impressions: int
    clicks: int
    spend: Decimal
    ctr: Decimal
    cpc: Decimal
    synced_at: str
    conversions: int = 0
    cpa: Decimal | None = None
    roas: Decimal | None = None

    class Config:
        from_attributes = True


@router.get("/clients/{client_id}/insights", response_model=list[InsightRead])
def get_client_insights(client_id: UUID, db: Session = Depends(get_db)) -> list:
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    campaigns = [c for c in client.campaigns if c.meta_campaign_id]
    meta_campaign_ids = [c.meta_campaign_id for c in campaigns]
    if not meta_campaign_ids:
        return []
    rows = db.query(AdInsight).filter(AdInsight.meta_campaign_id.in_(meta_campaign_ids)).all()
    meta_to_campaign_id = {c.meta_campaign_id: c.id for c in campaigns}
    conv_query = (
        db.query(
            Click.campaign_id,
            func.count(Conversion.id).label("conv_count"),
            func.coalesce(func.sum(Conversion.value), Decimal("0")).label("total_value"),
        )
        .join(Conversion, Conversion.click_id == Click.id)
        .filter(Click.campaign_id.in_(meta_to_campaign_id.values()))
        .group_by(Click.campaign_id)
    )
    conv_by_campaign = {r.campaign_id: (r.conv_count, r.total_value) for r in conv_query.all()}
    result = []
    for r in rows:
        cid = meta_to_campaign_id.get(r.meta_campaign_id)
        conv_count, total_value = conv_by_campaign.get(cid, (0, Decimal("0")))
        cpa = (r.spend / conv_count) if (conv_count and r.spend and r.spend > 0) else None
        roas = (total_value / r.spend) if (r.spend and r.spend > 0 and total_value and total_value > 0) else None
        result.append(InsightRead(
            id=str(r.id),
            meta_campaign_id=r.meta_campaign_id,
            impressions=r.impressions,
            clicks=r.clicks,
            spend=r.spend,
            ctr=r.ctr,
            cpc=r.cpc,
            synced_at=r.synced_at.isoformat() if r.synced_at else "",
            conversions=conv_count,
            cpa=cpa,
            roas=roas,
        ))
    return result


@router.get("/clients/{client_id}/leads")
def get_client_leads(client_id: UUID, db: Session = Depends(get_db)):
    from app.schemas.lead_event import LeadRead
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    leads = db.query(Lead).filter(Lead.client_id == client_id).all()
    return [LeadRead.model_validate(r) for r in leads]


@router.get("/clients/{client_id}/campaigns")
def get_client_campaigns(client_id: UUID, db: Session = Depends(get_db)):
    from app.schemas.campaign import CampaignRead
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    campaigns = db.query(Campaign).filter(Campaign.client_id == client_id).all()
    return [CampaignRead.model_validate(c) for c in campaigns]
