import os
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS workspaces (
    owner TEXT PRIMARY KEY
) STRICT;

CREATE TABLE IF NOT EXISTS farmers (
    owner TEXT PRIMARY KEY REFERENCES workspaces(owner) ON DELETE CASCADE,
    name TEXT NOT NULL,
    district TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS farms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner TEXT NOT NULL UNIQUE REFERENCES farmers(owner) ON DELETE CASCADE,
    area_acres TEXT NOT NULL,
    soil_type TEXT NOT NULL,
    irrigation_type TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS farm_crops (
    farm_id INTEGER NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    name TEXT NOT NULL COLLATE NOCASE,
    PRIMARY KEY (farm_id, name)
) STRICT;

CREATE TABLE IF NOT EXISTS crop_seasons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farm_id INTEGER NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    name TEXT NOT NULL COLLATE NOCASE,
    crop TEXT NOT NULL COLLATE NOCASE,
    UNIQUE (farm_id, id),
    UNIQUE (farm_id, name, crop)
) STRICT;

CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farm_id INTEGER NOT NULL REFERENCES farms(id) ON DELETE CASCADE,
    season_id INTEGER NOT NULL,
    description TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN (
        'seeds','fertilizer','labour','irrigation','equipment','transport','harvesting','other'
    )),
    amount_paise INTEGER NOT NULL CHECK (amount_paise BETWEEN 1 AND 10000000000),
    spent_on TEXT NOT NULL,
    FOREIGN KEY (farm_id, season_id) REFERENCES crop_seasons(farm_id, id)
        DEFERRABLE INITIALLY DEFERRED
) STRICT;

CREATE INDEX IF NOT EXISTS expenses_farm_season ON expenses(farm_id, season_id);

CREATE TABLE IF NOT EXISTS assistant_actions (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL REFERENCES workspaces(owner) ON DELETE CASCADE,
    action TEXT NOT NULL CHECK (action IN ('add_expense', 'update_farm')),
    payload TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('pending', 'confirmed', 'cancelled')),
    expires_at INTEGER NOT NULL,
    receipt_te TEXT
) STRICT;
"""


def database_path() -> Path:
    default = Path(__file__).resolve().parents[1] / "data" / "raithuvoice.sqlite3"
    return Path(os.getenv("RAITHUVOICE_DB_PATH", str(default)))


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(database_path(), timeout=5, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize_database() -> None:
    database_path().parent.mkdir(parents=True, exist_ok=True)
    db = connect()
    try:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SCHEMA)
    finally:
        db.close()
