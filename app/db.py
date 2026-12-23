"""SQLite: Sammlung, Decks, Scan-Sitzung. Schlüssel: Magic = englischer Name, Digimon = Kartennummer."""
import os, sqlite3, time
from pathlib import Path

# KS_DB: andere Datenbank, z. B. zum Testen, ohne die echte Sammlung anzufassen
DB = Path(os.environ.get("KS_DB") or Path(__file__).resolve().parent.parent / "data" / "sammlung.db")
SCHEMA = """
CREATE TABLE IF NOT EXISTS collection (game TEXT, key TEXT, lang TEXT, qty INTEGER NOT NULL CHECK(qty >= 0), PRIMARY KEY (game, key, lang));
CREATE TABLE IF NOT EXISTS decks (id INTEGER PRIMARY KEY, game TEXT, name TEXT, created REAL);
CREATE TABLE IF NOT EXISTS deck_cards (deck_id INTEGER REFERENCES decks(id) ON DELETE CASCADE, key TEXT, section TEXT, qty INTEGER, pos INTEGER);
CREATE TABLE IF NOT EXISTS scans (id INTEGER PRIMARY KEY, time REAL, game TEXT, key TEXT, lang TEXT);
"""


def conn():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    return c


def init():
    with conn() as c:
        c.executescript(SCHEMA)
        # Migration: Deck-Art – "list" = importierte Liste, "built" = echtes, gescanntes Deck
        if "kind" not in [r["name"] for r in c.execute("PRAGMA table_info(decks)")]:
            c.execute("ALTER TABLE decks ADD COLUMN kind TEXT NOT NULL DEFAULT 'list'")
        # Migration: Scan-Sitzung kennt ihr Rohbild (zum Korrigieren/Lernen), Unsicherheit und Alternativen
        have = [r["name"] for r in c.execute("PRAGMA table_info(scans)")]
        for col, typ in (("stamp", "TEXT"), ("unsure", "INTEGER NOT NULL DEFAULT 0"), ("alts", "TEXT")):
            if col not in have:
                c.execute(f"ALTER TABLE scans ADD COLUMN {col} {typ}")


def owned(c, game):
    """Schlüssel -> Gesamtanzahl über alle Sprachen."""
    return {r["key"]: r["n"] for r in c.execute("SELECT key, SUM(qty) n FROM collection WHERE game=? GROUP BY key", (game,))}


def add_to_collection(c, game, key, lang, qty):
    if qty < 0:
        # Abziehen nur bei vorhandenen Karten; ein INSERT mit negativer Menge würde an CHECK(qty >= 0) scheitern
        c.execute("UPDATE collection SET qty = MAX(0, qty + ?) WHERE game=? AND key=? AND lang=?", (qty, game, key, lang))
        c.execute("DELETE FROM collection WHERE qty = 0")
        return
    c.execute("INSERT INTO collection VALUES (?,?,?,?) ON CONFLICT(game,key,lang) DO UPDATE SET qty = qty + excluded.qty",
              (game, key, lang, qty))


def save_deck(c, game, name, entries, kind="list"):
    cur = c.execute("INSERT INTO decks (game, name, created, kind) VALUES (?,?,?,?)", (game, name, time.time(), kind))
    c.executemany("INSERT INTO deck_cards VALUES (?,?,?,?,?)", [(cur.lastrowid, k, s, q, i) for i, (q, k, s) in enumerate(entries)])
    return cur.lastrowid


def backup(keep=10):
    """Beim Start eine Kopie der Sammlung in data/backups ablegen (die letzten 10 bleiben)."""
    if not DB.exists():
        return
    d = DB.parent / "backups"; d.mkdir(exist_ok=True)
    dst = d / time.strftime("sammlung-%Y%m%d-%H%M%S.db")
    with sqlite3.connect(DB) as src, sqlite3.connect(dst) as out:
        src.backup(out)  # SQLite-Backup: konsistent, auch wenn gerade geschrieben wird
    for old in sorted(d.glob("sammlung-*.db"))[:-keep]:
        old.unlink()
