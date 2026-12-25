# Voice actions

The voice assistant sends recordings to `POST /api/farm/assistant/voice`. The same flow accepts typed Telugu or English at `POST /api/farm/assistant/turn`. A private farm session owns every action.

1. Saaras transcribes audio in Telugu. Sarvam Chat Completions uses a single forced function tool called `classify_farm_request` with `sarvam-105b-conversations`. Its only job is to return validated intent candidates. The app never dispatches a function name or SQL supplied by the model.
2. Pydantic rejects unknown fields and invalid enum values. Python checks the exact expense amount against the words or digits in the farmer’s request, and matches crop and season to the current farm. Missing or ambiguous fields prompt a Telugu question. If there is no matching season, add one on the expenses page first. An expense proposal uses the current date in India and displays that date before confirmation.
3. Total and crop-wise expense requests read SQLite summaries. Profitability assumptions go to the deterministic Python calculator when the requested numeric values are present. Incomplete assumptions lead to the comparison page or a follow-up question. These paths leave farm records unchanged.
4. Expense and profile changes display a server-stored proposal. Only the **Confirm and save** button submits a confirmation. **Cancel action** permanently cancels that proposal. Spoken answers and ordinary chat messages never confirm an action. Pending proposals expire after 15 minutes.
5. The decision endpoint checks session ownership and revalidates the proposal against current records. The record change and confirmation receipt commit in the same SQLite transaction. A repeated confirmation returns the existing receipt. The dashboard refreshes after a save, and Bulbul speaks the Telugu receipt after the commit. If audio fails, the saved result is still available as Telugu text.

The browser retains up to three preceding clarification messages in the current conversation only. The backend stores proposal state and decision receipts for safe retries. Original recordings and full conversations are not stored.

Run the tests from the project root with `python -m unittest discover -s tests -v`.
