# Khata Voice — merchant app (Flutter)

The shop owner's Soundbox console for Android and iOS. It talks to the backend in `Paytm-Khata-Voice` through `/api/v1`.

## What it does

- Passcode login. The token is kept in the phone's secure storage and expires after 12 hours.
- Hold to talk in Telugu, Hindi or English. Speech goes to the server (Sarvam). If that fails, the app switches to the phone's own speech recognition. Pressing the mic stops any reply that's playing.
- Review every entry before it's saved, including phone number and consent for new customers.
- Send confirmation links by WhatsApp, share or copy.
- Passbook per customer: confirmed, unconfirmed and disputed totals, version, resend, void and correct.
- Credit risk, labelled advisory. Audit log, including blocked requests.
- Updates live when a customer confirms or disputes, with a check every 15 seconds as a backup.

## Run

```sh
cd apps/merchant
flutter pub get
flutter run                                    # uses https://paytm-khata.onrender.com
flutter run --dart-define=API_BASE=http://192.168.1.10:8000   # your own backend
```

The server needs the Phase 1 backend (`/api/v1`). Until that's deployed, point `API_BASE` at a local backend.

## Test

```sh
flutter analyze
flutter test
```

## Not yet

- Gemini Live streaming voice (the web app has it; the app uses Sarvam, then phone speech).
- Release signing and store builds.
