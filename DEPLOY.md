# Deploying Paytm Khata

## Local / any Docker host (full stack incl. self-hosted Whisper)

```bash
docker compose up --build -d      # web + api + postgres + whisper
```
Open http://localhost:8080. This is the most faithful deployment — it runs
every service, including Whisper, with a persistent Postgres volume.

## Render (recommended cloud, deploys from GitHub)

Render fits this architecture: Docker services + managed PostgreSQL. The
blueprint in [`render.yaml`](./render.yaml) provisions **one public web service
that serves the frontend + API same-origin**, plus a **managed Postgres**.

1. Push this repo to GitHub (see below).
2. In the Render dashboard: **New + → Blueprint**, select
   `bobby-nandigam/BoliLedger`, and **Apply**. Render reads `render.yaml`,
   creates the database and web service, injects `DATABASE_URL`, and generates
   `JWT_SECRET`.
3. Open the service URL. Log in with **“Try the demo shop”** (OTP is shown
   on-screen because `EXPOSE_OTP=true`).

The combined image is built by [`Dockerfile.deploy`](./Dockerfile.deploy): Node
serves the REST API and the static frontend together, so there is no cross-service
proxy to wire. Migrations run and the demo shop is seeded automatically on boot.

### Voice on Render
The free plan runs everything except Whisper (the model needs ~1 GB+ RAM). The
app auto-detects the Whisper service and **falls back to the browser's built-in
voice** when it isn't present, so voice still works. To run self-hosted Whisper
in the cloud, uncomment the `boliledger-stt` service in `render.yaml` on a paid
instance and route `/stt` to it.

### Harden for real production
- Set `EXPOSE_OTP=false` and implement `sendOtp()` in `api/src/auth.js` with an
  SMS provider (MSG91 / Gupshup / Twilio).
- Keep the generated `JWT_SECRET`; rotate if leaked.

## Why not Vercel
Vercel serves a static frontend + short-lived serverless functions. It cannot
host the always-on API container, a self-hosted Whisper service, or a Postgres
you control — deploying here would require rewriting the backend into functions
and dropping Whisper. Render runs the containers and database as designed.
