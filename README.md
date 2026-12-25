# RaithuVoice

RaithuVoice is a Telugu-first voice assistant and farm profitability tool for farmers in Andhra Pradesh, with an initial focus on rainfed groundnut, red gram, and millets.

## What it does

- Transcribes Telugu speech with Saaras, interprets requests with Sarvam Chat Completions, and speaks Telugu replies with Bulbul.
- Previews expense and farm profile changes before saving. Repeated confirmation of the same action does not create duplicate records.
- Tracks farm expenses by crop, category, and season in SQLite.
- Compares crop profitability from farmer-entered costs, yields, and prices using deterministic Python calculations.
- Uses saved farm details to tailor agricultural advice and links to official sources. Live market prices and weather are unavailable.

## Run locally

Use Python 3.14 and Node.js 24, the versions used for local verification.

1. Create a root `.env` file and set `SARVAM_API_KEY` to your own key. Keep it on the backend.
2. From the repository root, start FastAPI in PowerShell.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
   ```

3. In a second terminal, start Next.js.

   ```powershell
   Set-Location frontend
   npm ci
   npm run dev -- --hostname 127.0.0.1
   ```

Open [RaithuVoice](http://127.0.0.1:3000) or the [API docs](http://127.0.0.1:8000/docs). Save a farm profile and create a crop season before recording an expense. The voice page supports microphone recording, audio upload, and typed requests.

## Tests and documentation

Run `python -m unittest discover -s tests -v` from the root with the backend environment active. Run `npm run build` from `frontend` to check the production build.

- [Technical submission audit](docs/submission-audit.md)
- [Agricultural advice evaluation](docs/agriculture-evaluation.md)
- [Voice action workflow](frontend/VOICE-ACTIONS.md)
- [Profitability formulas](frontend/PROFITABILITY.md)
- [Frontend configuration](frontend/README.md)

The default database lives at `data/raithuvoice.sqlite3` and is excluded from Git along with local environment files. Farm access is tied to the browser’s session cookie. A hosted demo needs HTTPS for microphone access and persistent storage for SQLite.
