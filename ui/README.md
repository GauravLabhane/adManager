# Ads Platform UI

Two user flows: **Admin** (all clients, then client view) and **Client** (single-client view via link).

## Run

1. Start the backend: `uvicorn main:app --reload` (default http://localhost:8000).
2. From `ui/`: `npm start`, then open http://localhost:5173.  
   To point at another API: http://localhost:5173?api=https://your-backend-url

## Admin

- Open **http://localhost:5173** (or **http://localhost:5173/#/**).
- **Client list:** Add clients, click **View** on a row to open that client’s view.
- **Header:** “Partner Meta” status and “Connect partner Meta” (for publish). “Back to clients” in client view.
- **Client view:** Meta (Connect Facebook / Copy OAuth link), create campaign, campaigns list (Publish/Pause/Resume), analytics.

## Client

- Share a link that includes the client id: **http://localhost:5173/#/client/{client-id}**.
- Same client view as admin but **no** “Back to clients” (client sees only their data).
- They can use “Connect Facebook” or “Copy OAuth link” to connect Meta.

## Redirect after Facebook connect

In backend `.env`, set `FRONTEND_URL=http://localhost:5173` so after Meta callback the browser returns to the UI with `?meta_connected=1`.
