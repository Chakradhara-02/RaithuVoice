# RaithuVoice technical audit

Audit environment used Windows, local FastAPI and Next.js, temporary SQLite workspaces, Chrome through Playwright, and the Expo Android and iOS build targets. The live Sarvam checks used synthetic speech and a sample invoice. No production farm records were used.

## Findings and fixes

| Finding | Fix and verification |
| --- | --- |
| Legacy voice and chat routes accepted requests without a workspace. Anonymous sessions could also be rotated to spend credits. | Both API prefixes now require a valid farm session and an AI grant for paid routes. Web cookies and paired-device tokens share the same farm quota. SQLite updates counters atomically across workers. A deployment-wide daily limit caps paid requests across farms. Added enrollment and unauthenticated IP limits, with 429 and `Retry-After` on rejection. |
| A manual expense retry could create a duplicate if the first response was lost. | The web and mobile clients retain an idempotency key while retrying the same draft. The backend writes the result and expense in one transaction, returns the previous result on replay, and rejects a key reused with different data. Older clients can still submit without a key. |
| API responses did not consistently declare a cache policy. | API middleware defaults to `private, no-store`. Receipt attachments retain their existing policy and ownership checks. |
| Android’s generated configuration only declared microphone permission. | Added camera permission and verified both permissions in Expo’s generated Android config. The iOS config contains both usage descriptions. |
| Expo’s fingerprint dependency pulled a vulnerable minimatch version. | Applied a scoped override, updated the mobile lockfile, and rebuilt the Android and iOS bundles. |

## Verification

- Regression suite. All 84 backend tests passed in the isolated requirements environment.
- Builds. The Next.js production build and Expo TypeScript check passed. Expo exported Android and iOS bundles. The isolated Python environment passed `pip check`. The workstation’s global Python includes an unrelated Streamlit installation with a conflicting Pillow constraint.
- Browser responsiveness and export. All 12 page layouts passed horizontal overflow checks at 360, 768 and 1,440 px. The owner downloaded a CSV with the correct recorded amount. The report API returned 401 anonymously, and a separate browser workspace had no records or export button.
- Offline and reconnect. Chromium retained a manual expense draft while offline. After reconnecting, the test dropped the response after the server committed the write. The retry sent the same key and the ledger held exactly one ₹12.34 expense. This exercise used the actual Next.js API proxy.
- Authorization and migrations. Automated checks covered unauthenticated and unapproved AI calls, code rotation, shared browser and mobile quotas, a pool-wide limit, limit rollover, paired-token revocation, financial report and receipt isolation, and the SQLite version 5 to 6 migration. The existing migration tests cover older records, foreign-key validity and restarts.
- Voice and expenses. A 390 px Chromium microphone test used a synthetic Telugu file with a live Sarvam pipeline. It recognized ₹2,500 for seeds, ₹3,500 for fertilizer and ₹1,500 for labour. After a follow-up supplied the crop season, the editable proposal totaled ₹7,500. Changing the first amount to ₹2,500.50 produced a ₹7,500.50 receipt with playable audio. Repeating confirmation left exactly three expenses. A paired bearer client’s saved expense appeared in the web notebook. A separate Chromium run confirmed a denied microphone shows an error and the upload fallback.
- Sales and recorded profit. A browser test recorded a ₹60,000 sale against ₹20,000 of recorded expenses. With ₹25,000 received, the balance was ₹35,000 and the assistant spoke the ₹40,000 booked profit. Paying the balance brought cash receipts to ₹60,000 and pending payments to zero.
- Receipt extraction. Live Sarvam Document AI extracted two items from a fixture PDF totaling ₹525. The browser confirmed two linked expenses and checked the original file, the ₹125 budget overrun and playable narration. Automated checks covered reconciliation, invalid uploads, repeated confirmation and cross-farm attachment access.
- Failure handling. Provider timeouts and network errors were injected rather than triggered against Sarvam. Rate-limit tests verified the 429 response, valid retry hints and suppression of upstream error details. Native permission descriptions and Android permission declarations were verified from Expo’s generated config. The automatic execution policy rejected launching Expo with the audit API origin. Native permission dialogs, recording and camera capture remain unverified on a simulator or physical device.
- Privacy. Git ignores root and app environment files and local SQLite data, including journals. No matching paths were tracked or found in reachable local Git history. The Sarvam subscription key stays on FastAPI. A separate device token grants access to the linked workspace. Reports use owner-scoped data, and receipt attachment access is checked separately. Receipt media is shared with the configured provider when submitted. SQLite protection relies on host access controls and storage security.

## Performance

Three direct HTTP voice requests included upload, live transcription, intent processing and live synthesis. Telugu took **1.89 s** and **1.57 s**, and both requests returned a spoken clarification. English took **1.40 s** and returned a spoken expense summary. The median was **1.57 s**, measured after recording. These three samples do not characterize slow networks or concurrent users.

Local HTTP timings used 50 sequential requests to each endpoint after one warm-up, against a small fixture database.

| Endpoint | Median | p95 |
| --- | ---: | ---: |
| `GET /api/v1/farm/workspace` | 20.2 ms | 22.3 ms |
| `GET /api/v1/farm/reports/actual` | 20.2 ms | 22.1 ms |

## Dependency scan and readiness

- `npm audit` reported zero known vulnerabilities for the web and mobile lockfiles after the override.
- `pip-audit -r requirements.txt` reported one moderate Pillow advisory with no upstream patched release. The current upload path limits decoding to JPEG and PNG and uses no ImageMath operations. Keep the finding open until a patched dependency is available. [Pillow advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
- Browser and paired-device record sharing is online. Durable offline writes, conflict resolution and pending-draft recovery after closing the app are absent.
- Suitable for a controlled demo with server-managed AI enrollment. Before public rollout, validate native permissions on Android and iOS, enforce the edge rate limit and HTTPS on the deployment, and run a load test against realistic SQLite volumes. The per-farm cap trusts workspace identity and currently uses a shared enrollment code. A code leak can consume the deployment cap, so it must be rotated if disclosed.
