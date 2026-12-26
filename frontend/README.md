# RaithuVoice frontend

From the project root, start FastAPI in one terminal.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Start Next.js in a second terminal.

```powershell
Set-Location frontend
npm ci
npm run dev -- --hostname 127.0.0.1
```

Open [RaithuVoice](http://127.0.0.1:3000). The voice assistant sends microphone recordings and uploaded audio to the FastAPI backend through a same-origin Next.js rewrite. Set the server-side `RAITHUVOICE_API_URL` before starting or building Next.js if the backend runs on a different address. The Sarvam API key belongs in the project root's `.env`.

See [Voice actions](VOICE-ACTIONS.md) for the Telugu intent, review, and confirmation workflow.
See the [agricultural advice evaluation](../docs/agriculture-evaluation.md) for the evidence and Telugu regression questions.
See the [submission audit](../docs/submission-audit.md) for browser checks, security fixes, and deployment readiness.

Farm profiles, seasons, and expenses are stored in SQLite at `data/raithuvoice.sqlite3`. FastAPI uses a browser session cookie to scope all records. Back up the database and retain the browser cookie to keep access. To use a different file, set `RAITHUVOICE_DB_PATH`. Set `FARM_SECURE_COOKIE=1` when serving behind an HTTPS reverse proxy. Deploy with writable persistent storage for the database.

Save a farm profile and add a crop season before entering an expense. The dashboard shows the SQLite expense total. The **Link the mobile app** section on the farm profile pairs Expo with the current workspace. Crop comparison inputs and the web interface language remain in this browser. Live market prices are unavailable.

Run the isolated SQLite tests from the root with `python -m unittest discover -s tests -v`.

Run `npm run build` to check the production build.
