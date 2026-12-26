# Voice actions

The voice assistant sends recordings to `POST /api/farm/assistant/voice`. The same flow accepts typed Telugu or English at `POST /api/farm/assistant/turn`. A private farm session owns every action.

1. Saaras transcribes Telugu, English, and mixed speech. Sarvam Chat Completions uses the `classify_farm_request` function tool with `sarvam-105b-conversations` to return intent candidates. The backend parses the tool arguments and validates them before proposing an action.
2. Pydantic rejects unknown fields and invalid enum values. Python checks the exact expense amount against the words or digits in the farmer’s request, and matches crop and season to the current farm. Missing or ambiguous fields prompt a Telugu question. If there is no matching season, add one on the expenses page first. An expense proposal uses the current date in India and displays that date before confirmation.
3. Total and crop-wise expense requests read SQLite summaries. Profitability assumptions go to the deterministic Python calculator when the requested numeric values are present. Incomplete assumptions lead to the comparison page or a follow-up question. These paths leave farm records unchanged.
4. Expense and profile changes display a server-stored proposal. Only the **Confirm and save** button submits a confirmation. **Cancel action** permanently cancels that proposal. Spoken answers and ordinary chat messages never confirm an action. Pending proposals expire after 15 minutes.
5. The decision endpoint checks session ownership and revalidates the proposal against current records. The record change and confirmation receipt commit in the same SQLite transaction. A repeated confirmation returns the existing receipt. The dashboard refreshes after a save, and Bulbul speaks the Telugu receipt after the commit. If audio fails, the saved result is still available as Telugu text.

The browser retains up to three preceding clarification messages in the current conversation only. The backend stores proposal state and decision receipts for safe retries. Original recordings and full conversations are not stored.

## Multilingual recording and expense batches

The voice assistant uses Saaras v4 REST with automatic language detection and code-mixed transcription. Telugu or mixed Telugu-English requests with Telugu script get a Telugu reply. English speech detected by Saaras gets English replies. Bulbul v4 Flash uses the Telugu Kavitha or English Deven conversational voice. The voice turn uses Sarvam's V2 Chat Completions and validates the JSON arguments of its classification tool.

Web and Expo can edit the season, category, amount, date, and both descriptions for each proposed expense. The server validates all edits, recomputes the total in paise, and saves the batch in one transaction. Repeating a completed confirmation returns the original receipt. Income, inventory entries, and reminders also require confirmation. Reminders are saved tasks and due dates.

Say the crop and one category and amount per expense. Separate items with a pause, comma, or “and” before the next category. Ambiguous amounts and missing crop or season details produce a follow-up. One click confirms the displayed batch. All its expenses are written in the same SQLite transaction, or none are written if validation fails. The retry button reuses the request ID, and duplicate confirmations reuse the existing receipt. A fresh recording is a new request. Profile changes and other action types still use separate commands.

Run the tests from the project root with `python -m unittest discover -s tests -v`.
