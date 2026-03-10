"""Redirect tracking: GET /r/{campaign_id} records click and 302 to client website."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.db.models import Campaign, Click

router = APIRouter(prefix="/r", tags=["redirect"])


@router.get("/{campaign_id}", response_class=RedirectResponse)
def tracking_redirect(
    campaign_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
    fbclid: str | None = None,
) -> RedirectResponse:
    """
    Record click (fbclid, IP, user agent) and redirect to client website.
    Ad creative link should be https://platform.com/r/{campaign_id}?fbclid=...
    """
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    client = campaign.client
    if not client or not client.website_url:
        raise HTTPException(
            status_code=400,
            detail="Client website URL not set. Set client.website_url to enable redirect.",
        )
    click = Click(
        campaign_id=campaign.id,
        fbclid=fbclid,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.add(click)
    db.commit()
    destination = client.website_url.strip()
    if not destination.startswith("http://") and not destination.startswith("https://"):
        destination = "https://" + destination
    return RedirectResponse(url=destination, status_code=302)
