"""Version 1 farm management schema and legacy expense migration."""

TIMESTAMP = "(strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))"
FINANCIAL = f"""
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farm_id INTEGER NOT NULL,
    farmer_id TEXT NOT NULL REFERENCES farmers(owner) ON DELETE CASCADE,
    season_id INTEGER NOT NULL,
    category TEXT NOT NULL CHECK(length(trim(category)) BETWEEN 1 AND 80),
    amount_paise INTEGER NOT NULL CHECK(amount_paise BETWEEN 1 AND 10000000000),
    description_te TEXT NOT NULL,
    description_en TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT {TIMESTAMP},
"""
FINANCIAL_KEYS = """
    UNIQUE (farm_id, id),
    FOREIGN KEY (farm_id, farmer_id) REFERENCES farms(id, owner) ON DELETE CASCADE,
    FOREIGN KEY (farm_id, season_id) REFERENCES crop_seasons(farm_id, id)
        DEFERRABLE INITIALLY DEFERRED,
"""

MIGRATION = f"""
CREATE UNIQUE INDEX farms_id_owner ON farms(id, owner);
CREATE TABLE expense_categories (
    code TEXT PRIMARY KEY,
    name_te TEXT NOT NULL,
    name_en TEXT NOT NULL
) STRICT;
INSERT INTO expense_categories VALUES
 ('seeds','విత్తనాలు','Seeds'), ('fertilizer','ఎరువులు','Fertilizer'),
 ('labour','కూలీలు','Labour'), ('irrigation','నీటిపారుదల','Irrigation'),
 ('equipment','పరికరాలు','Equipment'), ('transport','రవాణా','Transport'),
 ('harvesting','కోత','Harvesting'), ('other','ఇతర','Other');

ALTER TABLE expenses RENAME TO legacy_expenses;
CREATE TABLE expenses (
    {FINANCIAL}
    description TEXT NOT NULL,
    spent_on TEXT NOT NULL CHECK(date(spent_on) IS spent_on AND length(spent_on)=10),
    creation_time_inferred INTEGER NOT NULL DEFAULT 0 CHECK(creation_time_inferred IN (0,1)),
    {FINANCIAL_KEYS}
    FOREIGN KEY (category) REFERENCES expense_categories(code)
) STRICT;
INSERT INTO expenses (id, farm_id, farmer_id, season_id, category, amount_paise,
                      description_te, description_en, description, spent_on, creation_time_inferred)
SELECT e.id, e.farm_id, f.owner, e.season_id, e.category, e.amount_paise,
       CASE WHEN e.description GLOB '*[ఀ-౿]*' THEN e.description ELSE '' END,
       CASE WHEN e.description GLOB '*[ఀ-౿]*' THEN '' ELSE e.description END,
       e.description, e.spent_on, 1
FROM legacy_expenses e JOIN farms f ON f.id=e.farm_id;
UPDATE sqlite_sequence SET seq=max(seq, (SELECT seq FROM sqlite_sequence WHERE name='legacy_expenses'))
WHERE name='expenses' AND EXISTS(SELECT 1 FROM sqlite_sequence WHERE name='legacy_expenses');
INSERT INTO sqlite_sequence(name,seq)
SELECT 'expenses',seq FROM sqlite_sequence WHERE name='legacy_expenses'
AND NOT EXISTS(SELECT 1 FROM sqlite_sequence WHERE name='expenses');
DROP TABLE legacy_expenses;
CREATE INDEX expenses_farm_season ON expenses(farm_id, season_id);

CREATE TABLE plots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farm_id INTEGER NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    name TEXT NOT NULL COLLATE NOCASE,
    area_hundredths INTEGER NOT NULL CHECK(area_hundredths BETWEEN 1 AND 10000000),
    UNIQUE(farm_id,id), UNIQUE(farm_id,name)
) STRICT;
CREATE TABLE season_plots (
    farm_id INTEGER NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    season_id INTEGER NOT NULL,
    plot_id INTEGER NOT NULL,
    PRIMARY KEY(farm_id,season_id,plot_id),
    FOREIGN KEY(farm_id,season_id) REFERENCES crop_seasons(farm_id,id) ON DELETE CASCADE,
    FOREIGN KEY(farm_id,plot_id) REFERENCES plots(farm_id,id) ON DELETE CASCADE
) STRICT;
CREATE INDEX season_plots_by_plot ON season_plots(farm_id,plot_id);
CREATE TABLE buyers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farm_id INTEGER NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    contact TEXT,
    UNIQUE(farm_id,id)
) STRICT;
CREATE TABLE crop_sales (
    {FINANCIAL}
    sale_on TEXT NOT NULL CHECK(date(sale_on) IS sale_on AND length(sale_on)=10),
    buyer_id INTEGER NOT NULL,
    due_on TEXT CHECK(due_on IS NULL OR (date(due_on) IS due_on AND due_on >= sale_on)),
    {FINANCIAL_KEYS}
    UNIQUE(farm_id,season_id,id),
    FOREIGN KEY(farm_id,buyer_id) REFERENCES buyers(farm_id,id) DEFERRABLE INITIALLY DEFERRED,
    CHECK(length(trim(description_te))>0 AND length(trim(description_en))>0)
) STRICT;
CREATE INDEX sales_season ON crop_sales(farm_id,season_id);
CREATE INDEX sales_buyer ON crop_sales(farm_id,buyer_id);
CREATE TABLE income (
    {FINANCIAL}
    received_on TEXT NOT NULL CHECK(date(received_on) IS received_on AND length(received_on)=10),
    sale_id INTEGER,
    {FINANCIAL_KEYS}
    FOREIGN KEY(farm_id,season_id,sale_id) REFERENCES crop_sales(farm_id,season_id,id)
        DEFERRABLE INITIALLY DEFERRED,
    CHECK(length(trim(description_te))>0 AND length(trim(description_en))>0)
) STRICT;
CREATE INDEX income_season ON income(farm_id,season_id);
CREATE INDEX income_sale ON income(farm_id,sale_id);
CREATE TABLE budgets (
    {FINANCIAL}
    planned_on TEXT NOT NULL CHECK(date(planned_on) IS planned_on AND length(planned_on)=10),
    {FINANCIAL_KEYS}
    FOREIGN KEY(category) REFERENCES expense_categories(code),
    CHECK(length(trim(description_te))>0 AND length(trim(description_en))>0)
) STRICT;
CREATE INDEX budgets_season ON budgets(farm_id,season_id);
CREATE TABLE receipts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farm_id INTEGER NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    reference TEXT NOT NULL,
    issued_on TEXT NOT NULL CHECK(date(issued_on) IS issued_on AND length(issued_on)=10),
    expense_id INTEGER,
    income_id INTEGER,
    CHECK((expense_id IS NULL) != (income_id IS NULL)),
    FOREIGN KEY(farm_id,expense_id) REFERENCES expenses(farm_id,id) ON DELETE CASCADE,
    FOREIGN KEY(farm_id,income_id) REFERENCES income(farm_id,id) ON DELETE CASCADE
) STRICT;
CREATE INDEX receipts_expense ON receipts(farm_id,expense_id);
CREATE INDEX receipts_income ON receipts(farm_id,income_id);
CREATE TABLE inventory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farm_id INTEGER NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    name TEXT NOT NULL COLLATE NOCASE,
    unit TEXT NOT NULL COLLATE NOCASE,
    quantity_milli INTEGER NOT NULL CHECK(quantity_milli BETWEEN 0 AND 1000000000000),
    UNIQUE(farm_id,name,unit)
) STRICT;
CREATE TABLE reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farm_id INTEGER NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    due_on TEXT NOT NULL CHECK(date(due_on) IS due_on AND length(due_on)=10),
    completed INTEGER NOT NULL DEFAULT 0 CHECK(completed IN (0,1))
) STRICT;
CREATE INDEX reminders_farm_due ON reminders(farm_id,completed,due_on);
CREATE TABLE language_preferences (
    owner TEXT PRIMARY KEY REFERENCES workspaces(owner) ON DELETE CASCADE,
    language TEXT NOT NULL CHECK(language IN ('te','en'))
) STRICT;
"""


NOTEBOOK_MIGRATION = """
INSERT INTO expense_categories VALUES
 ('pesticides','పురుగుమందులు','Pesticides'),
 ('land_rental','భూమి కౌలు','Land rental'),
 ('electricity','విద్యుత్','Electricity'),
 ('diesel','డీజిల్','Diesel');
UPDATE expense_categories SET name_en='Machinery', name_te='యంత్రాలు' WHERE code='equipment';
UPDATE expense_categories SET name_en='Transportation' WHERE code='transport';
CREATE INDEX expenses_farm_date ON expenses(farm_id,spent_on DESC,id DESC);
ALTER TABLE assistant_actions RENAME TO legacy_assistant_actions;
CREATE TABLE assistant_actions (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL REFERENCES workspaces(owner) ON DELETE CASCADE,
    action TEXT NOT NULL CHECK(action IN ('add_expense','update_farm','add_income','add_reminder','add_inventory')),
    payload TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('pending','confirmed','cancelled')),
    expires_at INTEGER NOT NULL,
    receipt_te TEXT
) STRICT;
INSERT INTO assistant_actions SELECT * FROM legacy_assistant_actions;
DROP TABLE legacy_assistant_actions;
"""


FINANCE_MIGRATION = """
ALTER TABLE crop_sales ADD COLUMN quantity_milli INTEGER CHECK(quantity_milli > 0);
ALTER TABLE crop_sales ADD COLUMN unit TEXT CHECK(unit IN ('kg','quintal','tonne'));
ALTER TABLE crop_sales ADD COLUMN price_paise INTEGER CHECK(price_paise > 0);
ALTER TABLE crop_seasons ADD COLUMN area_hundredths INTEGER CHECK(area_hundredths > 0);
ALTER TABLE crop_seasons ADD COLUMN harvest_milli_kg INTEGER CHECK(harvest_milli_kg >= 0);
ALTER TABLE crop_seasons ADD COLUMN completed INTEGER NOT NULL DEFAULT 0 CHECK(completed IN (0,1));
CREATE TABLE financial_confirmations (
    farm_id INTEGER NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    request_id TEXT NOT NULL,
    operation TEXT NOT NULL,
    payload TEXT NOT NULL,
    receipt TEXT NOT NULL,
    PRIMARY KEY(farm_id,request_id)
) STRICT;
CREATE INDEX sales_farm_date ON crop_sales(farm_id,sale_on);
CREATE INDEX income_farm_date ON income(farm_id,received_on);
ALTER TABLE assistant_actions RENAME TO old_financial_actions;
CREATE TABLE assistant_actions (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL REFERENCES workspaces(owner) ON DELETE CASCADE,
    action TEXT NOT NULL CHECK(action IN ('add_expense','update_farm','add_income','add_reminder','add_inventory','record_sale')),
    payload TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('pending','confirmed','cancelled')),
    expires_at INTEGER NOT NULL,
    receipt_te TEXT
) STRICT;
INSERT INTO assistant_actions SELECT * FROM old_financial_actions;
DROP TABLE old_financial_actions;
"""


BUDGET_RECEIPT_MIGRATION = """
CREATE TABLE season_budget_limits (
    farm_id INTEGER NOT NULL,
    season_id INTEGER NOT NULL,
    category TEXT NOT NULL,
    amount_paise INTEGER NOT NULL CHECK(amount_paise BETWEEN 0 AND 10000000000),
    PRIMARY KEY(farm_id,season_id,category),
    FOREIGN KEY(farm_id,season_id) REFERENCES crop_seasons(farm_id,id) ON DELETE CASCADE
) STRICT;
CREATE TABLE receipt_scans (
    id TEXT PRIMARY KEY,
    farm_id INTEGER NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    digest TEXT NOT NULL,
    fingerprint TEXT,
    mime TEXT NOT NULL,
    attachment BLOB NOT NULL,
    job_id TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    draft TEXT,
    confirmed TEXT,
    UNIQUE(farm_id,id),
    UNIQUE(farm_id,digest),
    UNIQUE(farm_id,fingerprint)
) STRICT;
CREATE TABLE scan_expenses (
    farm_id INTEGER NOT NULL,
    scan_id TEXT NOT NULL,
    expense_id INTEGER NOT NULL,
    PRIMARY KEY(farm_id,scan_id,expense_id),
    FOREIGN KEY(farm_id,scan_id) REFERENCES receipt_scans(farm_id,id) ON DELETE CASCADE,
    FOREIGN KEY(farm_id,expense_id) REFERENCES expenses(farm_id,id) ON DELETE CASCADE
) STRICT;
CREATE UNIQUE INDEX scan_expenses_by_expense ON scan_expenses(farm_id,expense_id);
ALTER TABLE assistant_actions RENAME TO old_budget_actions;
CREATE TABLE assistant_actions (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL REFERENCES workspaces(owner) ON DELETE CASCADE,
    action TEXT NOT NULL CHECK(action IN ('add_expense','update_farm','add_income','add_reminder','add_inventory','record_sale','set_budget')),
    payload TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('pending','confirmed','cancelled')),
    expires_at INTEGER NOT NULL,
    receipt_te TEXT
) STRICT;
INSERT INTO assistant_actions SELECT * FROM old_budget_actions;
DROP TABLE old_budget_actions;
"""


API_ACCESS_MIGRATION = """
CREATE TABLE ai_access_grants (
    owner TEXT PRIMARY KEY REFERENCES workspaces(owner) ON DELETE CASCADE,
    code_digest TEXT NOT NULL
) STRICT;
CREATE TABLE api_quota (
    quota_key TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    units INTEGER NOT NULL,
    PRIMARY KEY(quota_key,expires_at)
) STRICT;
CREATE INDEX api_quota_expiry ON api_quota(expires_at);
"""
