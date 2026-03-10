# Meta Ads Agency Platform – Complete Technical Design Document

## 1. Objective

Build a platform that allows an agency to:

- Create and manage Meta ads for multiple clients
- Keep ads in **draft state by default**
- Publish ads **only when manually triggered**
- Redirect users to **client websites**
- Track **clicks and conversions**
- Send conversion events back to Meta for **optimization**
- Provide **performance reporting dashboards**

The platform integrates with:

- **Meta Marketing API**
- **Meta Ads Manager**

---

## 2. High-Level System Architecture

```
Client Dashboard
       │
       ▼
Platform Backend
       │
       ├ Campaign Manager
       ├ Redirect Tracking Service
       ├ Conversion Tracking Service
       ├ Meta Ads Integration
       └ Reporting Engine
       │
       ▼
Meta Marketing API
       │
       ▼
Facebook / Instagram Ads
```

User journey:

```
Client creates campaign (Draft)
        │
        ▼
Campaign stored in database
        │
        ▼
Client clicks Publish
        │
        ▼
Backend sends campaign structure to Meta
        │
        ▼
Ads go live
        │
        ▼
User clicks ad
        │
        ▼
Tracking Redirect
        │
        ▼
Client website
        │
        ▼
Conversion happens
        │
        ▼
Client website notifies platform
        │
        ▼
Platform sends conversion event to Meta
        │
        ▼
Meta optimizes campaigns
```

---

## 3. Ad Lifecycle States

Every object in the platform has its own lifecycle.

```
DRAFT
PUBLISHED
ACTIVE
PAUSED
ARCHIVED
FAILED
```

Meaning:

| State     | Description                      |
| --------- | -------------------------------- |
| DRAFT     | Exists only in platform database |
| PUBLISHED | Created on Meta                  |
| ACTIVE    | Running ads                      |
| PAUSED    | Paused on Meta                   |
| ARCHIVED  | Removed from UI                  |
| FAILED    | Meta API error                   |

---

## 4. Core System Components

### 4.1 Campaign Manager

Responsible for managing campaign creation and drafts.

Functions:

```
createCampaign()
updateCampaign()
createAdset()
createAd()
publishCampaign()
pauseCampaign()
archiveCampaign()
```

---

### 4.2 Redirect Tracking Service

Captures click information before redirecting the user.

Ad link example:

```
https://platform.com/r/{campaign_id}
```

Flow:

```
User clicks ad
      │
      ▼
GET /r/{campaign_id}
      │
Capture:
   fbclid
   IP
   user agent
   campaign_id
      │
Store click
      │
302 redirect → client landing page
```

---

### 4.3 Conversion Tracking Service

Receives conversion events from the client website.

Example request:

```
POST /conversion
```

Payload example:

```json
{
  "fbclid": "XYZ123",
  "event": "Lead",
  "email": "user@email.com",
  "phone": "9999999999"
}
```

Responsibilities:

- Match conversion to click
- Store conversion
- Send conversion event to Meta

---

### 4.4 Meta Ads Integration Service

Handles all communication with Meta APIs.

Functions:

```
createAdAccount()
createPixel()
createCampaign()
createAdset()
createCreative()
createAd()
sendConversionEvent()
fetchInsights()
```

---

### 4.5 Reporting Engine

Combines:

- Meta ad metrics
- Platform conversion data

Outputs client dashboard metrics:

```
Spend
Impressions
Clicks
Conversions
CPA
ROAS
```

---

## 5. Client Onboarding Flow

When a new client signs up:

```
Client Signup
      │
      ▼
Create Client Record
      │
      ▼
Create Meta Ad Account
      │
      ▼
Create Meta Pixel
      │
      ▼
Attach Pixel to Ad Account
      │
      ▼
Client connects Facebook Page
      │
      ▼
Assign Page to Ad Account
      │
      ▼
Store client website URL
      │
      ▼
Client ready to create campaigns
```

Assets created for each client:

```
Client
   │
   ├ Ad Account
   ├ Pixel
   ├ Facebook Page
   └ Campaigns
```

---

## 6. Database Schema

### clients

```
client_id
name
email
website_url
ad_account_id
pixel_id
page_id
created_at
```

---

### campaigns

```
campaign_id
client_id
name
objective
budget
status
fb_campaign_id
created_at
```

---

### adsets

```
adset_id
campaign_id
daily_budget
targeting
status
fb_adset_id
pixel_id
```

---

### ads

```
ad_id
adset_id
creative_data
status
fb_ad_id
```

---

### clicks

```
click_id
campaign_id
ad_id
fbclid
ip_address
user_agent
timestamp
```

---

### conversions

```
conversion_id
click_id
event_name
email
phone
value
timestamp
```

---

## 7. Internal Platform APIs

### Client APIs

#### Create Client

```
POST /clients
```

Payload:

```json
{
  "name": "ABC Fitness",
  "website_url": "https://abcfitness.com"
}
```

---

#### Connect Facebook Page

```
POST /clients/{client_id}/connect-page
```

Stores `page_id`.

---

## 8. Campaign Draft APIs

### Create Campaign

```
POST /campaigns
```

Payload:

```json
{
  "client_id": "123",
  "name": "Lead Generation Campaign",
  "objective": "CONVERSIONS",
  "budget": 5000
}
```

Campaign created with:

```
status = DRAFT
```

---

### Create Adset

```
POST /adsets
```

Payload:

```json
{
  "campaign_id": "123",
  "daily_budget": 500,
  "targeting": {}
}
```

---

### Create Ad

```
POST /ads
```

Payload:

```json
{
  "adset_id": "123",
  "creative_data": {}
}
```

---

## 9. Publish Campaign API

```
POST /campaigns/{campaign_id}/publish
```

Backend process:

```
1 Fetch campaign
2 Create campaign on Meta
3 Save fb_campaign_id
4 Create adsets on Meta
5 Create creatives
6 Create ads
7 Update status → PUBLISHED
```

---

## 10. Redirect API

```
GET /r/{campaign_id}
```

Example request:

```
GET /r/123?fbclid=ABC123
```

Server actions:

```
1 Capture fbclid
2 Store click
3 Redirect to client website
```

Response:

```
HTTP 302 redirect
```

---

## 11. Conversion API Endpoint

```
POST /conversion
```

Payload example:

```json
{
  "fbclid": "XYZ123",
  "event": "Lead",
  "email": "user@email.com"
}
```

Backend process:

```
1 Find click via fbclid
2 Store conversion
3 Send conversion event to Meta
```

---

## 12. Sending Conversion Event to Meta

Endpoint:

```
POST https://graph.facebook.com/v19.0/{PIXEL_ID}/events
```

Payload example:

```json
{
  "data": [
    {
      "event_name": "Lead",
      "event_time": 1710000000,
      "action_source": "website",
      "user_data": {
        "fbc": "fb.1.1710000000.XYZ123"
      }
    }
  ]
}
```

Purpose:

```
Allow Meta to optimize ads based on conversions
```

---

## 13. Meta Campaign Creation APIs

### Create Campaign

```
POST /act_{AD_ACCOUNT_ID}/campaigns
```

Payload:

```json
{
  "name": "Campaign Name",
  "objective": "CONVERSIONS",
  "status": "PAUSED"
}
```

---

### Create Adset

```
POST /act_{AD_ACCOUNT_ID}/adsets
```

Payload:

```json
{
  "campaign_id": "CAMPAIGN_ID",
  "daily_budget": 1000,
  "optimization_goal": "CONVERSIONS",
  "billing_event": "IMPRESSIONS",
  "promoted_object": {
    "pixel_id": "PIXEL_ID",
    "custom_event_type": "LEAD"
  }
}
```

---

### Create Ad Creative

```
POST /act_{AD_ACCOUNT_ID}/adcreatives
```

Payload:

```json
{
  "object_story_spec": {
    "page_id": "PAGE_ID",
    "link_data": {
      "link": "https://platform.com/r/{campaign_id}",
      "message": "Signup today"
    }
  }
}
```

---

### Create Ad

```
POST /act_{AD_ACCOUNT_ID}/ads
```

Payload:

```json
{
  "name": "Ad 1",
  "adset_id": "ADSET_ID",
  "creative": {
    "creative_id": "CREATIVE_ID"
  },
  "status": "PAUSED"
}
```

---

## 14. Reporting API

Fetch performance metrics from Meta:

```
GET /act_{AD_ACCOUNT_ID}/insights
```

Metrics requested:

```
impressions
clicks
spend
cpc
ctr
conversions
```

Merged with internal conversions.

---

## 15. Final End-to-End Flow

```
Client creates campaign (Draft)
        │
        ▼
Campaign stored in database
        │
        ▼
Client clicks Publish
        │
        ▼
Platform creates campaign structure on Meta
        │
        ▼
Ads start running
        │
        ▼
User clicks ad
        │
        ▼
Redirect tracking service
        │
        ▼
Client website
        │
        ▼
Conversion happens
        │
        ▼
Client website calls conversion API
        │
        ▼
Platform sends conversion event to Meta
        │
        ▼
Meta optimizes campaigns
```

---

## 16. Recommended Tech Stack

**Backend**

```
Node.js
NestJS
```

**Database**

```
PostgreSQL
```

**Queue / Background Jobs**

```
Redis + BullMQ
```

**Tracking Service**

```
High-performance redirect service
```

---

## 17. Future Enhancements

Potential improvements:

- Multi-touch attribution
- AI campaign optimization
- Automated budget scaling
- Fraud click detection
- Creative A/B testing
