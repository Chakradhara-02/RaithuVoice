# RaithuVoice

RaithuVoice is a Telugu-first voice assistant and farm profitability tool for farmers in Andhra Pradesh, with an initial focus on rainfed groundnut, red gram, and millets.

## What it does

- Transcribes Telugu, English, and mixed speech with Saaras, interprets requests with Sarvam Chat Completions, and speaks Telugu or English replies with Bulbul on web and mobile.
- Previews expense and farm profile changes before saving. Repeated confirmation of the same action does not create duplicate records.
- Tracks farm expenses by crop, category, and season in SQLite.
- Compares crop profitability from farmer-entered costs, yields, and prices using deterministic Python calculations.
- Uses saved farm details and a curated set of official notes to tailor agricultural guidance in Telugu or English, with optional spoken replies. The assistant can discuss seeds, soil, irrigation, crop stages, pests, harvest, and storage for groundnut, red gram, and millets. It refers serious symptoms and chemical-use decisions to local agricultural experts.

## Android preview

Scan the QR code with your Android phone to open the GitHub downloads page. Open the latest **Android preview** release and download `raithuvoice-preview.apk`. The preview uses test signing and has a separate app identifier. [Open downloads](https://github.com/Chakradhara-02/RaithuVoice/releases)

<img src="docs/android-download-qr.png" width="192" alt="QR code for RaithuVoice Android downloads">

Open the app and enter the HTTPS address of your deployed RaithuVoice website. In the web app, open **Farm profile → Link the mobile app** and enter the generated code on the phone. The installed app needs a running HTTPS backend for farm records and voice features.

The [Android preview workflow](.github/workflows/android-preview.yml) publishes a signed test APK and a direct-download QR code when an `android-preview-*` tag is pushed. A manual workflow run creates a test artifact without publishing a release.

## Architecture

- `frontend/` contains the Next.js web app with a same-origin API proxy.
- `mobile/` contains the Expo Android and iOS app with voice recording and a bilingual expense notebook.
- `backend/` contains FastAPI, the versioned API under `/api/v1`, SQLite migrations, and authoritative validation and calculations. Existing unversioned API routes remain available.
- `shared/` contains the TypeScript client, farm contracts, form validators, and amount formatting used by both clients.

## Run locally

Use Python 3.14 and Node.js 24, the versions used for local verification. Run each service in a separate terminal.

### Backend

Set `SARVAM_API_KEY` in the root `.env`. For development on this computer, enable AI access for authenticated loopback sessions before starting FastAPI. The default SQLite file is `data/raithuvoice.sqlite3`. Set `RAITHUVOICE_DB_PATH` to override it.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   $env:RAITHUVOICE_LOCAL_AI = "1"
   .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
   ```

### Web

Run these from the repository root in a second PowerShell terminal.

   ```powershell
   Set-Location frontend
   npm ci
   npm run dev -- --hostname 127.0.0.1
   ```

Open [RaithuVoice](http://127.0.0.1:3000) or the [API docs](http://127.0.0.1:8000/docs). Save a profile and create a crop season before recording an expense. To change the web proxy destination, set `RAITHUVOICE_API_URL` before starting or building Next.js.

### Mobile

Restart FastAPI with `--host 0.0.0.0` instead of `--host 127.0.0.1` for a device on your trusted local network. Set the public API origin for Expo. It must be reachable from the device and should omit the `/api/v1` suffix.

```powershell
Set-Location mobile
npm ci
$env:EXPO_PUBLIC_RAITHUVOICE_API_URL = "http://YOUR_PC_LAN_IP:8000"
npm start
```

Use `http://10.0.2.2:8000` for the standard Android emulator. Scan Expo's QR code with an Expo Go version compatible with SDK 58 or open the app in a simulator. For example, use `npm run android` with an Android emulator running. The iOS simulator requires macOS. Use the same Wi-Fi network for a physical device and permit port 8000 through the local firewall if needed. Release builds require an HTTPS API origin.

In the web app, go to **Farm profile → Link the mobile app** and generate a code. Paste it into Expo within five minutes. The web app uses an HttpOnly session cookie, and Expo stores its revocable mobile session in SecureStore. The mobile app and web app now see the same farmer records. Refresh the web dashboard to see expenses added from mobile.


### Shared AI access and request limits

For access over the LAN or internet, leave `RAITHUVOICE_LOCAL_AI` off and set a private, randomly generated `RAITHUVOICE_AI_ACCESS_CODE` of 24–128 characters on the backend. Give this code only to authorized testers. In the web app, go to **Farm profile → AI access** to activate the workspace. Paired devices use the same grant and limits. Changing the code invalidates earlier grants. The Sarvam subscription key remains on the backend.

| Backend variable | Default | Scope |
| --- | ---: | --- |
| `RAITHUVOICE_REQUESTS_PER_MINUTE` | 180 | API requests per farm |
| `RAITHUVOICE_ANONYMOUS_PER_MINUTE` | 60 | Unauthenticated and enrollment requests per client IP |
| `RAITHUVOICE_AI_UNITS_PER_MINUTE` | 60 | AI units per farm |
| `RAITHUVOICE_AI_UNITS_PER_DAY` | 360 | AI units per farm |
| `RAITHUVOICE_AI_GLOBAL_UNITS_PER_DAY` | 3600 | AI units across the SQLite deployment |

AI routes charge one to four quota units per attempt based on the potential provider calls. Units are request weights. Sarvam bills the account separately. Windows reset at UTC minute and day boundaries, and a blocked request returns HTTP 429 with `Retry-After`. Health and CORS preflight remain available outside the quota. Release hosts should use HTTPS and secure cookies, restrict direct access to FastAPI, and trust forwarded client IP headers only from their reverse proxies.

## Tests and documentation

Run `python -m unittest discover -s tests -v` from the root with the backend environment active. Run `npm run build` from `frontend` to check the production build.
Run `npm run typecheck` from `mobile` to check TypeScript and `npx expo export --platform all` to verify bundle generation.

### Voice and expense notebook

Open **Voice assistant** and record a short command or type it. Say the crop, the category, and the exact amount for each expense. If the app asks for a season, answer with its saved name. Review the individual amounts, dates, crop seasons, and descriptions before confirming. Recordings stop after 29 seconds. Web voice recording needs HTTPS or localhost and microphone permission.

The notebook displays Telugu, English, or both descriptions on a single transaction. Search or filter by crop, season, and category. Weekly summaries start on Monday. Manual entries supplied in one language use the category label in the other language until you edit it. Unspecified expense dates use the India-local date. For explicit dates, say today or yesterday, or enter the date as YYYY-MM-DD in the preview.

Web refreshes records on window focus and after reconnecting. Use **Refresh** on mobile to fetch current records. New expense drafts stay in the current screen on a connection error and can be resubmitted with the same idempotency key. Offline writes require reconnection while the draft is still open. See the [Saaras](https://docs.sarvam.ai/api/api-guides-tutorials/models/saaras), [Chat Completions V2](https://docs.sarvam.ai/api/token-factory/chat-completions), and [Bulbul](https://docs.sarvam.ai/api/api-guides-tutorials/models/bulbul) documentation for the voice APIs.

### Recorded sales and profitability

Open **Income & sales** on web or **Income and sales** on mobile. Enter a sale or describe it to the assistant. Confirm the buyer, crop season, quantity, price, sale date, and initial payment. Record later payments in the sale’s payment history. The server multiplies quantity by unit price and rounds the sale value to the nearest paise. Pending payment is booked value minus payments received.

**Profit & loss** shows booked crop sales minus recorded cultivation expenses. It reports cash received separately. Save the season’s actual cultivated area and harvested kilograms to calculate profit per acre, cost per unit, and break-even price. Return on cultivation cost is recorded profit divided by cost, multiplied by 100. Ratios with missing or zero denominators are unavailable. Open seasons show results to date. The web crop-estimate calculator remains a separate section.

The profitability dashboard compares crops, seasons, and months. Its optional date filters use inclusive transaction dates. Pending balances reflect payments recorded so far for the selected sales. Use all dates to view per-acre and harvest-based figures, which use whole-season area and yield. An empty ledger is labeled separately from a recorded break-even result.

The assistant can answer questions about recorded results by crop, category, season, or date range, and compare a period with the previous period. Date boundaries use the India-local calendar.

- [Comprehensive technical audit](docs/comprehensive-audit.md)
- [Technical submission audit](docs/submission-audit.md)
- [Farm management database and API](docs/farm-management.md)
- [Agricultural advice evaluation](docs/agriculture-evaluation.md)
- [Voice action workflow](frontend/VOICE-ACTIONS.md)
- [Profitability formulas](frontend/PROFITABILITY.md)
- [Frontend configuration](frontend/README.md)
- [Shared architecture and PostgreSQL plan](docs/platform-architecture.md)

Keep environment files, the local SQLite database, pairing codes, and session tokens private. The Sarvam key is only used by FastAPI.

### Crop symptom assessment

Open **Crop symptom assessment** on web or **Crop symptoms** on mobile. Choose the crop, stage and affected part, and enter the symptom duration. Add observed field conditions, then upload a JPG or PNG on web, take a photo on mobile, or record or type a description. The assessment lists model-observed signs separately from symptoms you reported. It links plausible causes to reviewed references and points you to a local KVK or agricultural officer when evidence is limited or damage is spreading.

Media is sent only after you give consent and submit. The backend decodes and resizes photos, removes their metadata and sends their pixels to [Gemma 4 on Sarvam](https://docs.sarvam.ai/api/token-factory/models/gemma-4-31b). [Saaras](https://docs.sarvam.ai/api/api-guides-tutorials/models/saaras) transcribes recordings. Photos and recordings are limited to 8 MiB each, with a 30-second server limit for recordings. The app does not save assessment inputs or results in farm records. Remove attachments before sending, or clear the result afterward. Clearing the app does not revoke files already sent to Sarvam.

### Budgets and receipts

On web or mobile, open **Budgets** to set a total or category limit for a crop season. In the assistant, try “Set my Groundnut total cultivation budget to ₹5,000” and confirm the preview. Budget reports use recorded expenses and the season area. The unusual-spending flag compares current month-to-date category spending with the median of three preceding months of recorded spending for the same crop. It flags a rise above 50% and at least ₹500 for review. The spoken summary uses verified amounts and AI-selected explanations about the available records.

Open **Scan receipts** to upload a JPG, PNG or PDF on web, or photograph a receipt on mobile. The app sends that file to Sarvam Document AI. Review uncertain fields and confirm only after the net item amounts reconcile to the INR bill total. Whole-bill taxes and discounts are apportioned across the items to the nearest paise, and the original file is kept in the private SQLite database and linked to the resulting expenses. Unconfirmed scans expire after 24 hours and can be discarded immediately.
