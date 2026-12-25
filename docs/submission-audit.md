# RaithuVoice submission audit

## Results

| Area | Check |
| --- | --- |
| Sarvam | Live calls against Saaras, Sarvam Chat Completions, and Bulbul returned HTTP 200. Verified Telugu text and a playable WAV. |
| Voice actions | Chromium recorded a Telugu fixture through a test microphone. The expense stayed pending until confirmation, Telugu audio played after the save, and a repeated confirmation left one expense. |
| Mobile and microphone | All five routes fit a 390 px Chromium viewport. An explicitly denied microphone permission produced an error and left the upload fallback available. |
| Loading, errors and rate limits | A malformed upload returned HTTP 422. A controlled upstream HTTP 429 after 31.5 seconds passed through the proxy with its 17-second retry hint. The browser showed loading, displayed the wait, and retained the typed request. |
| Persistence and finance | Tests verified expense CRUD, ownership, SQLite reopen, exact paise storage, and profit, loss, zero-yield and zero-cost cases. The browser displayed the saved expense after reload and showed the expected results in the comparison table and graph. |
| Regression suite | All 34 [Python tests](../tests/) passed in an isolated environment. The [agricultural quality check](agriculture-evaluation.md) returned 19 of 19 answers. The Next.js production build passed. |
| Dependencies | A clean Node install and npm audit reported zero advisories. The Python requirements audit found no known advisories after upgrading the multipart parser. |
| Secrets | Git ignores environment files, key files and the local SQLite database. An exact-key scan found zero matches in Git-eligible files and built frontend assets. A scan for common GitHub token and private-key markers also found zero matches. |

## Initial findings and fixes

- The Python dependency scan found three distinct advisories for `python-multipart` 0.0.27. Updated to 0.0.37 and reran the scan. [Python multipart advisory](https://github.com/advisories/GHSA-5rvq-cxj2-64vf)
- Next.js’s 30-second proxy timeout could interrupt a sequential Sarvam pipeline. Set it to 120 seconds and aligned the proxy body buffer with the server’s 32 MiB audio limit. Added server-side request size checks before multipart parsing and for streamed bodies.
- The API discarded provider retry hints. It now forwards valid `Retry-After` values, displays the wait in English or Telugu, preserves a typed request on failure, and leaves retrying to the user.
- A live transcription contained the crop name, but the intent model omitted that field. Explicit, unambiguous crop and currency mentions can now fill missing tool fields. Multiple amounts still require clarification.
- The default Next.js development indicator covered the mobile Home tab. Disabled the idle indicator. [Next.js development indicators](https://nextjs.org/docs/app/api-reference/config/next-config-js/devIndicators)
- Broadened Git ignore rules and added a server-side guard against cross-site browser writes to farm endpoints. Node modules, compiled output, the SQLite database and local environment files are excluded.

## Readiness and limits

Use a Python virtual environment and a Node installation from the lockfile. For a hosted demo, use HTTPS for microphone access, keep the FastAPI service behind the same-origin Next.js proxy, inject the Sarvam key server-side, and mount a writable persistent SQLite volume with backups. Verify actual deployment timeouts and upload limits at the hosting layer. [Browser microphone requirements](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia) · [Next.js self-hosting guidance](https://nextjs.org/docs/app/guides/self-hosting)

The local flow uses a private browser cookie. Public deployment still needs an access and account-recovery plan, abuse controls, and monitoring of Sarvam credits and rate limits. Chrome mobile viewport checks do not establish compatibility with physical phones or iOS Safari. One live run misheard the crop name and asked for clarification without writing an expense; agricultural names can still require correction. Native codec dependencies were not independently scanned. The unrelated shared Python environment reports a pre-existing Streamlit/Pillow conflict. The isolated RaithuVoice environment passed its dependency check.

Git Credential Manager lists **Chakradhara-02**. The repository has no commits or remote, and no GitHub account was used to publish this project during the audit.
