# Ads Platform Backend

Python FastAPI backend for the Ads Platform (Model B: Partner Ad Account). Integrates with Meta Marketing API, Conversions API, and Insights API.

## Stack

- Python 3.11+, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL
- APScheduler for token refresh (daily) and insights sync (every 30 min)
- No Redis in v1

## Setup

1. Create a virtualenv and install dependencies:

   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate  # or .venv\Scripts\activate on Windows
   pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env` and set:

   - `APP_URL` – base URL of the API (e.g. `http://localhost:8000`)
   - `META_APP_ID`, `META_APP_SECRET` – Meta app credentials (Partner Business Manager)
   - `DATABASE_URL` – PostgreSQL URL (e.g. `postgresql://user:pass@localhost:5432/admanager`)
   - `FRONTEND_URL` (optional) – UI URL for redirect after Meta OAuth (e.g. `http://localhost:5173`)

3. Create the database and run migrations:

   ```bash
   createdb admanager   # or your DB name
   alembic upgrade head
   ```

4. Run the API:

   ```bash
   uvicorn main:app --reload --host 0.0.0.0 --port 8000
   ```

- API docs: http://localhost:8000/docs  
- Health: http://localhost:8000/health  

## API Overview

- **Auth:** `GET /api/auth/meta` (redirect URL for partner OAuth), `GET /api/auth/meta/callback` (exchange code, store token)
- **Clients:** `GET/POST /api/clients`, `GET/PATCH /api/clients/{id}`, `POST /api/clients/{id}/ad-account` (optional)
- **Drafts:** `POST /api/campaigns/drafts` (body: `client_id`, name, objective, adsets, creatives, ads), `GET /api/campaigns/drafts`
- **Publish:** `POST /api/campaigns/{id}/publish` (creates campaign/adset/creative/ad in Meta; creates ad account for client if missing)
- **Campaign actions:** `POST /api/campaigns/{id}/pause`, `POST /api/campaigns/{id}/resume`
- **Leads:** `POST /api/leads` (body: client_id, name, email, phone?, fbclid?, ad_id?)
- **Events:** `POST /api/events` (body: lead_id, event_name, event_time, user_data?, custom_data?)
- **Dashboard:** `GET /api/clients/{id}/insights`, `GET /api/clients/{id}/leads`, `GET /api/clients/{id}/campaigns`
- **Redirect (tracking):** `GET /r/{campaign_id}?fbclid=...` – records click and 302 to client website

## Meta Marketing API (stubs)

The following in `app/services/meta_marketing.py` are stubs and must be implemented with the `facebook-business` SDK (or direct HTTP):

- `create_ad_account_for_client`
- `create_campaign`, `create_ad_set`, `create_ad_creative`, `create_ad`, `upload_ad_image`
- `set_campaign_status`, `set_ad_status`

Until then, publish and campaign actions will return 501.


## Jobs

- **Token refresh:** runs daily at 02:00; refreshes Meta tokens expiring within 10 days
- **Insights sync:** runs every 30 minutes; fetches Meta Insights and upserts into `ad_insights` (sync logic to be implemented)
