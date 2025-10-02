
# AlphaForge — Auto News (Render Deploy)

This repo is ready to deploy on **Render** from an iPad.

## Quick deploy
1. Create a new GitHub repo (use the GitHub iPad app).
2. Upload these files: `alphaforge_ultra.py`, `news_hub.py`, `requirements.txt`, `render.yaml`.
3. Go to https://render.com → New → Web Service → **Build from repository** → pick your repo.
4. Render auto-detects `render.yaml`. Click Deploy.

## URL
Render gives you a public URL. Open it in Safari — you’ll see the status and latest news. It auto-reads every 10 minutes.

## (Optional) Email alerts
Set environment variables in Render → your service → Environment:
- `SMTP_HOST`, `SMTP_PORT` (587), `SMTP_USER`, `SMTP_PASS`, `SMTP_TO`, `SMTP_TLS=true`

## Change schedule / threshold (API)
- GET `/api/news/auto` → see status.
- POST `/api/news/auto` with JSON to adjust:
  ```json
  {"interval_sec": 300, "min_alert_importance": 0.6}
  ```
