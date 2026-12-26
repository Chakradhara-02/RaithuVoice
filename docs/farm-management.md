# Farm management database

FastAPI upgrades SQLite from the original unversioned schema to version 1 at startup. The migration takes a write lock, copies expense rows with their original IDs, checks foreign keys, and commits the schema and version together. A failure rolls back the migration. Stop the backend and make a SQLite backup before upgrading a deployed database.

- The existing farmer and farm profile remain the source of ownership. Each browser workspace has one farm with multiple plots. The existing crop list and cultivation seasons retain their original names and IDs. A season can be linked to several plots.
- Expenses, sales, received income, and budgets store an ID, farmer and season IDs, category, integer paise, transaction or planning date, Telugu and English description fields, and a UTC creation timestamp. A sale creates a receivable. Income linked to that sale records a payment and reduces the pending balance. Keep sales and received income separate when reporting cash flow. Budgets are plans and do not count as spending.
- Legacy expenses keep their original description. The existing one-description expense form and voice flow remain compatible. Where only one description was provided, the other field is empty. No translation is inferred. Since legacy expenses had no creation timestamp, their migration timestamp is recorded with `creation_time_inferred=true`.
- Receipt records store a reference and date linked to an expense or income, without duplicating financial amounts. Inventory quantities use thousandths of the named unit, and plot area uses hundredths of an acre. Reminders track due dates and completion. They do not send notifications.
- Language preference is stored for the browser workspace. This upgrade exposes backend endpoints for the new records. The current frontend still uses its local language toggle and existing farm and expense screens.

## API

Start a workspace with `POST /api/farm/session` and retain its cookie. Save a farm profile before creating farm records. The browser session determines the farmer; requests cannot select a different owner.

- Under `/api/farm`, `plots`, `buyers`, `sales`, `income`, `budgets`, `receipts`, `inventory`, and `reminders` support list and create, plus read, update and delete at `/{id}`.
- `GET /api/farm/pending-payments` returns unpaid balances. A payment cannot exceed the unpaid sale amount, belong to a different season, or precede the sale.
- `GET /api/farm/expense-categories` returns the built-in Telugu and English expense category catalog.
- `GET` and `PUT /api/farm/seasons/{id}/plots` read and replace the season’s plot links.
- `GET` and `PUT /api/farm/language-preference` read and update the workspace language (`te` or `en`).

Run `python -m unittest discover -s tests -v` from the repository root.
