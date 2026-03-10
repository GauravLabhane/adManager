# Connect App Flow – Meta OAuth (API & Use Case)

This document describes the end-to-end flow when a user clicks **“Connect app”** to link their Meta (Facebook) account to the Ads Platform, including all APIs and use cases.

---

## Use cases

| Use case | When | What gets stored | API to start |
|----------|------|-------------------|--------------|
| **Partner connection** | Platform admin connects the **partner** Meta Business Manager (one global connection). | One row in `meta_authorizations` with `client_id = NULL`, plus `business_id` and `page_id` (auto-fetched). | `GET /api/auth/meta?redirect=true` (no `client_id`) |
| **Client connection** | User connects Meta for a **specific client** (e.g. “Connect Acme Corp to Meta”). | One row in `meta_authorizations` with `client_id = <client_uuid>`. | `GET /api/auth/meta?redirect=true&client_id=<uuid>` |

- **Partner** = your app’s own Business Manager; used to create ad accounts, campaigns, etc. for clients.
- **Client** = an advertiser in your system; their token is used when acting on behalf of that client.

---

## High-level flow (all cases)

```
[User clicks "Connect app"]
        │
        ▼
┌───────────────────────────────────────────────────────────────────┐
│ 1. Your app calls backend to get Meta OAuth URL (or redirect)     │
│    GET /api/auth/meta?redirect=true&client_id=<optional>           │
└───────────────────────────────────────────────────────────────────┘
        │
        ▼
┌───────────────────────────────────────────────────────────────────┐
│ 2. User is sent to Meta (Facebook) login + consent screen          │
│    (Facebook URL with redirect_uri = your callback)                │
└───────────────────────────────────────────────────────────────────┘
        │
        ▼
┌───────────────────────────────────────────────────────────────────┐
│ 3. User approves; Meta redirects browser to your callback URL     │
│    GET /api/auth/meta/callback?code=...&state=...                 │
└───────────────────────────────────────────────────────────────────┘
        │
        ▼
┌───────────────────────────────────────────────────────────────────┐
│ 4. Backend exchanges code for tokens, stores them, (partner only:  │
│    fetches business_id + page_id), then redirects or returns JSON │
└───────────────────────────────────────────────────────────────────┘
```

---

## Step-by-step flow with APIs

### Step 1: User clicks “Connect app” → your app gets the Meta OAuth URL

**Your frontend (or a direct link) does one of:**

- **Option A – Redirect (typical for “Connect” button)**  
  Open in browser:
  ```text
  GET /api/auth/meta?redirect=true
  ```
  or with a client:
  ```text
  GET /api/auth/meta?redirect=true&client_id=c6cff921-c6e5-46be-a03c-2df3e299b30f
  ```
  Backend responds with **302** and `Location: https://www.facebook.com/v18.0/dialog/oauth?...`  
  Browser follows → user lands on Meta.

- **Option B – JSON URL (e.g. SPA)**  
  ```text
  GET /api/auth/meta
  GET /api/auth/meta?client_id=<uuid>
  ```
  Backend responds **200** with:
  ```json
  { "redirect_url": "https://www.facebook.com/v18.0/dialog/oauth?client_id=...&redirect_uri=...&scope=...&response_type=code&state=..." }
  ```
  Frontend then does `window.location = data.redirect_url` (or similar).

**Backend behaviour (`GET /api/auth/meta`):**

- If `client_id` is sent: checks that the client exists; builds OAuth URL with `state=<client_id>`.
- If no `client_id`: builds OAuth URL with no `state` (partner flow).
- `redirect_uri` in the URL is your callback (e.g. `https://your-domain/api/auth/meta/callback`).
- Scopes include: `ads_management`, `ads_read`, `business_management`, `pages_show_list`, `pages_read_engagement`.

**Use case mapping:**

- Partner connect: `GET /api/auth/meta?redirect=true` (no `client_id`).
- Client connect: `GET /api/auth/meta?redirect=true&client_id=<client_uuid>`.

---

### Step 2: User on Meta – login and consent

- User logs into Facebook (if needed) and sees the app’s requested permissions.
- Meta does **not** send `clientId`; it only echoes back the same `state` you sent (your `client_id` or nothing).
- User clicks “Continue” / “Allow”.

---

### Step 3: Meta redirects to your callback

Meta redirects the browser to:

```text
GET /api/auth/meta/callback?code=<one-time-code>&state=<same-state-you-sent>
```

- `code`: single-use, short-lived (~10 min). Your backend must exchange it once.
- `state`: exactly what you passed in step 1 (client UUID or absent for partner).

If you use `frontend_url`, your backend can later redirect the user to the frontend with e.g. `?meta_connected=1&client_id=...`.

---

### Step 4: Backend callback – exchange code and store

**API:** `GET /api/auth/meta/callback?code=...&state=...` (and optional `redirect_uri` if you used a custom one when starting).

**Backend does (in order):**

1. **Idempotency**  
   If this `code` was already exchanged recently (in-memory cache), returns **200** (or redirect) without calling Meta again (avoids “code already used” on refresh).

2. **Redirect URI check**  
   If the request sends a custom `redirect_uri`, it must be allowed (e.g. via `META_ALLOWED_REDIRECT_URIS`). The same `redirect_uri` must be used when exchanging the code as was used in the OAuth URL.

3. **Exchange code for short-lived token**  
   Backend calls Meta:
   ```text
   GET https://graph.facebook.com/v18.0/oauth/access_token
     ?client_id=...&client_secret=...&redirect_uri=...&code=...
   ```
   (Implemented in `app.services.meta_oauth.exchange_code_for_token`.)

4. **Exchange short-lived for long-lived token**  
   Backend calls Meta again with `grant_type=fb_exchange_token` to get a long-lived token (~60 days).  
   (Implemented in `app.services.meta_oauth.get_long_lived_token`.)

5. **Resolve client from `state`**  
   - If `state` is present: treat it as `client_id` (UUID); verify that client exists in DB.  
   - If `state` is absent: this is the **partner** flow (`client_id = NULL`).

6. **Upsert `meta_authorizations`**  
   - **Partner:** find row with `client_id IS NULL`; if none, create one. Update/create with long-lived token and expiry.  
   - **Client:** find row with `client_id = <uuid>`; if none, create one. Same token/expiry update.

7. **Partner only – fetch business and page**  
   If `client_id` is NULL, backend calls Meta:
   - `GET /me/businesses` → first business → `business_id`
   - `GET /me/accounts` → first Page → `page_id`  
   and saves them on the partner `meta_authorizations` row.  
   (Implemented in `app.services.meta_marketing.fetch_partner_business_and_page`.)  
   This is so “Connect app” for the partner also sets up what’s needed for creating ad accounts and creatives later.

8. **Response**  
   - If `frontend_url` is set: **302** redirect to e.g. `{frontend_url}?meta_connected=1` (and `&client_id=...` if client flow).  
   - Else **200** JSON, e.g.  
     - Partner: `{"message": "Partner Meta account connected", "id": "..."}`  
     - Client: `{"message": "Meta account connected for client", "id": "...", "client_id": "..."}`  

**Use case mapping:**

- Partner: callback has no `state` → partner row updated/created, `business_id`/`page_id` filled when possible.
- Client: callback has `state=<client_uuid>` → that client’s row updated/created.

---

## APIs summary

| API | Method | Use case | Purpose |
|-----|--------|----------|---------|
| `/api/auth/meta` | GET | Both | Get Meta OAuth URL or 302 redirect to start “Connect app”. |
| `/api/auth/meta/callback` | GET | Both | Receives redirect from Meta; exchanges code, stores token, (partner) fetches business/page. |
| `/api/auth/meta/status` | GET | Both | Check if token is stored and valid (optional `client_id` for client vs partner). |
| `/api/auth/meta/partner` | PATCH | Partner | Manually set `business_id` / `page_id` if not auto-filled. |
| `/api/auth/meta/debug` | GET | Dev | See `redirect_uri` and app URL used for OAuth. |
| `/api/auth/meta/clear-code-cache` | POST | Dev | Clear idempotency cache for codes (e.g. for testing). |
| `POST /api/clients/{client_id}/ad-account` | POST | Partner | Create a Meta ad account for the client under the partner’s Business Manager (Model B); sets `client.ad_account_id`. |

---

## Partner account: managing billing and ads

“Adding the partner account” = connecting **your** platform’s Meta Business Manager (the one with `client_id = NULL`). That single connection is what allows the platform to **create ad accounts**, **run campaigns**, and **manage billing** for clients.

### How it works in this codebase (Model B – you own ad accounts)

1. **Partner Connect (one-time)**  
   Admin does “Connect app” **without** `client_id` → OAuth stores the **partner** token and auto-fills `business_id` and `page_id` from Meta.

2. **Ad accounts under your Business Manager**  
   - When a client has no `ad_account_id`, the platform **creates** an ad account under the partner’s `business_id` (e.g. on first publish, or via `POST /api/clients/{client_id}/ad-account`).  
   - That ad account **lives in your Business Manager**. You (or the client) add **payment methods and billing** in Meta Ads Manager or Business Settings for that ad account.  
   - The platform then creates campaigns, ad sets, and ads in that ad account and can pause/resume them via the API.

3. **APIs that rely on the partner account**  
   - **Publish campaign:** Uses partner token + partner `business_id` to create the client’s ad account (if missing), then creates campaign/ad set/creative/ad.  
   - **Create ad account for client:** `POST /api/clients/{client_id}/ad-account` uses partner token + partner `business_id` to create an ad account and set `client.ad_account_id`.  
   - **Billing:** Managed in Meta (your Business Manager → Ad accounts → Payment methods). The API creates and manages the ads; billing setup is done in Meta’s UI (or via billing APIs if you integrate them).

So: **adding the partner account** = completing partner OAuth so the platform has a valid token and `business_id`. After that, the platform can create and manage ad accounts and their ads; billing for those ad accounts is configured in your Meta Business Manager.

### Alternative: client adds you as partner (their Business Manager)

In some setups, the **advertiser** has their own Business Manager and **adds your business as a partner** (in Meta: Business Settings → Partners → Add partner with your business ID). They then assign your business access to their **ad accounts** (and optionally billing). In that model:

- The **client** connects Meta via “Connect app” **with** `client_id` (client-specific OAuth).
- The client’s ad account(s) already exist in **their** Business Manager; they grant your app access.
- Your app uses the **client’s** token and **their** `ad_account_id` to manage ads and billing on their behalf.

This codebase supports **client connection** (token stored per `client_id`). To use “client adds you as partner”, you would typically set `client.ad_account_id` from their Business Manager (e.g. they provide it, or you read it via an API with their token) and use the client’s token for that client’s campaigns instead of creating ad accounts under the partner’s business.

---

## Data stored

- **Table:** `meta_authorizations`
- **Partner row:** `client_id = NULL`, `access_token`, `token_expiry`, `business_id`, `page_id` (and optional ad_account_id, etc.).
- **Client row:** `client_id = <uuid>`, `access_token`, `token_expiry`; no `business_id`/`page_id` (partner’s business is used for creating ad accounts).

---

## Typical “Connect app” user journey

1. User clicks “Connect app” (partner) or “Connect Meta for Acme Corp” (client).
2. App opens `/api/auth/meta?redirect=true` (and `&client_id=...` for client).
3. User is on Facebook; logs in and approves permissions.
4. Browser is redirected to `/api/auth/meta/callback?code=...&state=...`.
5. Backend exchanges code, stores token, (partner) fetches business/page, then redirects to frontend with `?meta_connected=1` (and optional `client_id`).
6. Frontend shows “Connected” and can call `/api/auth/meta/status` (and optionally `client_id`) to confirm.

After that, publishing campaigns can use the partner token and (when set) partner `business_id`/`page_id` to create ad accounts and creatives; client tokens are used when the operation is for that specific client.
