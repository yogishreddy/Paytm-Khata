# Deploying Paytm Khata Voice on Free Tiers (Render + Neon)

## 1. Create a Neon Free Postgres Database
1. Sign up at [neon.tech](https://neon.tech) and create a project (e.g. `paytm-khata`).
2. Copy the **Pooled** Postgres connection string (`postgresql://...sslmode=require`).

## 2. Deploy the Web Service on Render
1. Push this repository to GitHub (verify `.env`, `.neon`, and `*.db*` are **not** committed).
2. In [Render Dashboard](https://dashboard.render.com), click **New + -> Blueprint** (or **Web Service** -> Docker) and connect your GitHub repo.
3. Select the **Free** instance plan and set these Environment Variables:
   - `DATABASE_URL`: your Neon connection string
   - `GEMINI_API_KEY`: your Google AI Studio / Gemini API key
   - `SARVAM_API_KEY`: your Sarvam AI subscription key (optional; omit to use Gemini Live / Fallback)
   - `DEMO_PASSCODE`: a short shop passcode for the owner view (e.g. `4829`)
   - `PUBLIC_BASE_URL`: your Render HTTPS URL (e.g. `https://paytm-khata-voice.onrender.com`)
   - `VOICE_MODE`: `live` (or `sarvam` / `fallback`)
   - `TIMEOUT_SECONDS`: `120` (short timeout for live demo; default `86400`)
4. Deploy and wait for the build to finish.

## 3. Seed the Demo Database Once
Once the service is live, seed the Postgres database using either:
- **Option A (Protected HTTP endpoint):**
  ```bash
  curl -X POST https://<your-app>.onrender.com/admin/seed \
    -H "x-demo-passcode: <YOUR_DEMO_PASSCODE>"
  ```
- **Option B (Local with `DATABASE_URL`):**
  ```bash
  python seed.py --reset
  ```
Verify `/ready` returns `{"ok": true, "db": true, "shop": "Sri Lakshmi Stores"}`.

## 4. Keep-Alive Pinger (Prevent Cold Starts)
Render's free web service spins down after 15 minutes of inactivity and takes ~60 seconds to cold-start.
1. Create a free monitor on [cron-job.org](https://cron-job.org) or [UptimeRobot](https://uptimerobot.com).
2. Point it to `https://<your-app>.onrender.com/health` every **10 minutes**.
   (`/health` returns `200 OK` without waking Neon, so Neon's free compute hours are preserved.)
3. **10 minutes before your demo**, open `https://<your-app>.onrender.com/` and run `python smoke_cloud.py` to wake both Render and Neon.

## 5. Two-Phone Verification
1. **Phone A (Kirana Owner):** Open `https://<your-app>.onrender.com/`, pick Telugu (or Hindi/English), enter `DEMO_PASSCODE`, and install as a PWA ("Add to Home Screen").
2. **Phone B (Customer):** Record a credit entry on Phone A, tap **Send on WhatsApp** or scan the **QR code** with Phone B, then tap **Confirm** or **Dispute** on Phone B. Phone A updates in real time and speaks the result.

## Known Free-Tier Limits
- **Render Free Web Service:** Spins down after 15 min idle (~60s cold start); 750 free hours/month.
- **Neon Free Postgres:** 0.5 GB storage, 100 compute hours/month; scales to zero after inactivity (first DB query may take a few seconds to wake).
- **Gemini Free Quota:** Small RPM/TPM limits; `TEXT_MODEL` (text function-calling) uses far less quota than Gemini Live audio.
- **Sarvam AI Credits:** Limited free credits; app automatically fails over to Gemini Live and then browser Web Speech + local NLU (`fallback`) if credits run out or rate-limited.
