import logging
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
import httpx

logger = logging.getLogger(__name__)

from app.api.deps import get_db
from app.core.config import settings
from app.db.models import Campaign, AdSet, Ad, Creative, Client, MetaAuthorization
from app.schemas.campaign import CampaignCreate, CampaignRead, AdSetRead, AdRead, CreativeRead

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.get("/drafts", response_model=list[CampaignRead])
def list_drafts(db: Session = Depends(get_db), client_id: UUID | None = None) -> list[Campaign]:
    q = db.query(Campaign).filter(Campaign.status.in_(["DRAFT", "draft"]))
    if client_id is not None:
        q = q.filter(Campaign.client_id == client_id)
    return q.all()


@router.post("/drafts", response_model=CampaignRead)
def create_draft(
    data: CampaignCreate,
    db: Session = Depends(get_db),
) -> Campaign:
    client_id = data.client_id
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    campaign = Campaign(
        client_id=client_id,
        name=data.name,
        objective=data.objective,
        status="DRAFT",
        budget=getattr(data, "budget", None),
    )
    db.add(campaign)
    db.flush()
    for i, as_data in enumerate(data.adsets or []):
        adset = AdSet(
            campaign_id=campaign.id,
            budget=as_data.budget,
            targeting=as_data.targeting,
            status="DRAFT",
        )
        db.add(adset)
        db.flush()
        creatives = data.creatives or []
        ads_data = data.ads or []
        if i < len(creatives) and i < len(ads_data):
            cr = creatives[i]
            creative = Creative(
                title=cr.title,
                body=cr.body,
                destination_url=cr.destination_url,
            )
            db.add(creative)
            db.flush()
            ad = Ad(
                adset_id=adset.id,
                creative_id=creative.id,
                status="active",
            )
            db.add(ad)
    db.commit()
    db.refresh(campaign)
    return campaign


@router.get("/{campaign_id}", response_model=CampaignRead)
def get_campaign(campaign_id: UUID, db: Session = Depends(get_db)) -> Campaign:
    c = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Campaign not found")
    return c


@router.post("/{campaign_id}/publish")
def publish_campaign(campaign_id: UUID, db: Session = Depends(get_db)) -> dict:
    """
    Create campaign/adset/creative/ad in Meta and set campaign ACTIVE.
    Model B: if client has no ad_account_id, create ad account first (or return 400).
    """
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    if campaign.status not in ("DRAFT", "draft"):
        raise HTTPException(status_code=400, detail="Campaign is not a draft")
    client = db.query(Client).filter(Client.id == campaign.client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    from app.services.meta_marketing import get_partner_token

    token = get_partner_token(db)
    if not token:
        raise HTTPException(status_code=503, detail="Partner Meta not connected or token expired")

    # Model B: ensure client has ad account (create if missing)
    if not client.ad_account_id:
        from app.services.meta_marketing import create_ad_account_for_client
        from app.db.models import MetaAuthorization
        auth = db.query(MetaAuthorization).filter(MetaAuthorization.client_id.is_(None)).first()
        business_id = auth.business_id if auth else ""
        if not business_id:
            raise HTTPException(
                status_code=503,
                detail="Partner business_id not set; cannot create ad account. Use PATCH /api/auth/meta/partner with {\"business_id\": \"<your_business_id>\"} to set it.",
            )
        try:
            result = create_ad_account_for_client(token, business_id, f"Ad account for {client.name}")
            aid = result.get("id", "")
            if isinstance(aid, str) and aid.startswith("act_"):
                client.ad_account_id = aid
            else:
                client.ad_account_id = f"act_{aid}" if aid else None
            db.commit()
            db.refresh(client)
        except NotImplementedError:
            raise HTTPException(status_code=501, detail="Create ad account not implemented yet")

    if not client.ad_account_id:
        raise HTTPException(status_code=503, detail="Could not create or get ad account for client")

    # Create in Meta (Campaign -> AdSet -> Creative -> Ad) - placeholder raises 501
    from app.services.meta_marketing import (
        create_campaign,
        create_ad_set,
        create_ad_creative,
        create_ad,
        upload_ad_image,
        set_campaign_status,
    )
    def _meta_error_detail(exc: Exception) -> str:
        detail = str(exc)
        if hasattr(exc, "response") and getattr(exc.response, "text", None):
            try:
                err = exc.response.json()
                msg = err.get("error", {}).get("message", err.get("error", {}).get("error_user_msg", exc.response.text))
                code = err.get("error", {}).get("code", "")
                detail = f"{msg}" + (f" (code {code})" if code else "")
            except Exception:
                detail = getattr(exc.response, "text", detail)
        return detail

    try:
        meta_campaign = create_campaign(token, client.ad_account_id, campaign.name, campaign.objective)
        campaign.meta_campaign_id = str(meta_campaign.get("id", ""))
        campaign.status = "PUBLISHED"
        db.flush()
        auth = db.query(MetaAuthorization).filter(MetaAuthorization.client_id.is_(None)).first()
        page_id = (client.page_id or (auth.page_id if auth else None) or "").strip()
        for adset in campaign.adsets:
            meta_adset = create_ad_set(
                token,
                campaign.meta_campaign_id,
                client.ad_account_id,
                float(adset.budget),
                adset.targeting or {},
            )
            adset.meta_adset_id = str(meta_adset.get("id", ""))
            adset.status = "ACTIVE"
            db.flush()
            platform_redirect_url = f"{settings.app_url.rstrip('/')}/r/{campaign.id}"
            for ad in adset.ads:
                creative = ad.creative
                image_hash = creative.image_hash or upload_ad_image(token, client.ad_account_id, creative.destination_url)
                if not creative.image_hash:
                    creative.image_hash = image_hash
                meta_creative = create_ad_creative(
                    token,
                    page_id or "0",
                    creative.body,
                    image_hash,
                    platform_redirect_url,
                    ad_account_id=client.ad_account_id,
                    title=creative.title,
                )
                meta_ad = create_ad(
                    token,
                    client.ad_account_id,
                    adset.meta_adset_id,
                    str(meta_creative.get("id", "")),
                    name=creative.title or "Ad",
                )
                ad.meta_ad_id = str(meta_ad.get("id", ""))
        set_campaign_status(token, campaign.meta_campaign_id, "ACTIVE")
        campaign.status = "ACTIVE"
    except NotImplementedError as e:
        raise HTTPException(status_code=501, detail=str(e))
    except httpx.HTTPStatusError as e:
        detail = _meta_error_detail(e)
        logger.exception("Publish campaign failed (campaign_id=%s): %s", campaign_id, detail)
        status = 400 if (getattr(e.response, "status_code", 0) and 400 <= e.response.status_code < 500) else 502
        raise HTTPException(status_code=status, detail=f"Meta API error: {detail}")

    db.commit()
    db.refresh(campaign)
    return {"message": "Campaign published", "meta_campaign_id": campaign.meta_campaign_id}


@router.post("/{campaign_id}/pause")
def pause_campaign(campaign_id: UUID, db: Session = Depends(get_db)) -> dict:
    c = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not c or not c.meta_campaign_id:
        raise HTTPException(status_code=404, detail="Campaign not found or not published")
    from app.services.meta_marketing import get_partner_token, set_campaign_status
    token = get_partner_token(db)
    if not token:
        raise HTTPException(status_code=503, detail="Partner Meta not connected")
    set_campaign_status(token, c.meta_campaign_id, "PAUSED")
    c.status = "PAUSED"
    db.commit()
    return {"message": "Campaign paused"}


@router.post("/{campaign_id}/resume")
def resume_campaign(campaign_id: UUID, db: Session = Depends(get_db)) -> dict:
    c = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not c or not c.meta_campaign_id:
        raise HTTPException(status_code=404, detail="Campaign not found or not published")
    from app.services.meta_marketing import get_partner_token, set_campaign_status
    token = get_partner_token(db)
    if not token:
        raise HTTPException(status_code=503, detail="Partner Meta not connected")
    set_campaign_status(token, c.meta_campaign_id, "ACTIVE")
    c.status = "ACTIVE"
    db.commit()
    return {"message": "Campaign resumed"}
