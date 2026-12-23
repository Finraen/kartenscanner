"""SQLite: Sammlung, Decks, Scan-Sitzung. Schlüssel: Magic = englischer Name, Digimon = Kartennummer."""
import json, os, re, sqlite3, time
from contextlib import closing
from pathlib import Path

# KS_DB: andere Datenbank, z. B. zum Testen, ohne die echte Sammlung anzufassen
DB = Path(os.environ.get("KS_DB") or Path(__file__).resolve().parent.parent / "data" / "sammlung.db")
SCHEMA = """
CREATE TABLE IF NOT EXISTS collection (game TEXT, key TEXT, lang TEXT, qty INTEGER NOT NULL CHECK(qty >= 0), PRIMARY KEY (game, key, lang));
CREATE TABLE IF NOT EXISTS decks (id INTEGER PRIMARY KEY, game TEXT, name TEXT, created REAL);
CREATE TABLE IF NOT EXISTS deck_cards (deck_id INTEGER REFERENCES decks(id) ON DELETE CASCADE, key TEXT, section TEXT, qty INTEGER, pos INTEGER);
CREATE TABLE IF NOT EXISTS scans (id INTEGER PRIMARY KEY, time REAL, game TEXT, key TEXT, lang TEXT);
CREATE TABLE IF NOT EXISTS wishes (game TEXT, key TEXT, target REAL, created REAL, PRIMARY KEY (game, key));
CREATE TABLE IF NOT EXISTS places (game TEXT, key TEXT, place TEXT NOT NULL, PRIMARY KEY (game, key));
CREATE TABLE IF NOT EXISTS prints (key TEXT, lang TEXT, ed TEXT, foil INTEGER, qty INTEGER NOT NULL CHECK(qty > 0), PRIMARY KEY (key, lang, ed, foil));
CREATE TABLE IF NOT EXISTS price_log (game TEXT, key TEXT, day TEXT, price REAL, PRIMARY KEY (game, key, day));
CREATE TABLE IF NOT EXISTS value_log (game TEXT, day TEXT, value REAL, cards INTEGER, PRIMARY KEY (game, day));
"""


def conn():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    return c


def init(c=None):
    """Tabellen anlegen und ältere auf den heutigen Stand bringen."""
    with c or conn() as c:
        c.executescript(SCHEMA)
        # Migration: Deck-Art – "list" = importierte Liste, "built" = echtes, gescanntes Deck
        if "kind" not in [r["name"] for r in c.execute("PRAGMA table_info(decks)")]:
            c.execute("ALTER TABLE decks ADD COLUMN kind TEXT NOT NULL DEFAULT 'list'")
        # Migration: Notizen, Format und Commander (JSON-Liste von Kartennamen) je Deck
        have = [r["name"] for r in c.execute("PRAGMA table_info(decks)")]
        for col, typ in (("notes", "TEXT NOT NULL DEFAULT ''"), ("format", "TEXT NOT NULL DEFAULT ''"), ("commander", "TEXT NOT NULL DEFAULT '[]'")):
            if col not in have:
                c.execute(f"ALTER TABLE decks ADD COLUMN {col} {typ}")
        # Migration: Scan-Sitzung kennt ihr Rohbild (zum Korrigieren/Lernen), Unsicherheit und Alternativen
        have = [r["name"] for r in c.execute("PRAGMA table_info(scans)")]
        for col, typ in (("stamp", "TEXT"), ("unsure", "INTEGER NOT NULL DEFAULT 0"), ("alts", "TEXT"), ("ed", "TEXT NOT NULL DEFAULT ''"), ("foil", "INTEGER NOT NULL DEFAULT 0")):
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
        if game == "mtg":
            _trim_prints(c, key, lang)
        return
    c.execute("INSERT INTO collection VALUES (?,?,?,?) ON CONFLICT(game,key,lang) DO UPDATE SET qty = qty + excluded.qty",
              (game, key, lang, qty))


# Edition und Foil (nur Magic): prints nennt für einen Teil der Exemplare aus collection den genauen Druck („fic/123“, leer = nur Foil bekannt).
# Der Bestand steht allein in collection; was in prints fehlt, ist „Edition offen“. Es gilt immer: Summe prints <= Bestand.
def open_prints(c, key, lang):
    n = lambda table, game: c.execute(f"SELECT COALESCE(SUM(qty), 0) FROM {table} WHERE key=? AND lang=?{game}", (key, lang)).fetchone()[0]
    return n("collection", " AND game='mtg'") - n("prints", "")


def set_print(c, key, lang, ed, foil, delta):
    """Exemplare einem Druck zuordnen (delta > 0) oder wieder öffnen (< 0). False, wenn dafür kein offenes Exemplar da ist."""
    if not c.in_transaction:
        c.execute("BEGIN IMMEDIATE")  # zählen und eintragen gehören zusammen: ein Doppelklick darf nicht dasselbe Exemplar zweimal vergeben
    if delta > 0:
        if open_prints(c, key, lang) < delta:
            return False
        c.execute("INSERT INTO prints VALUES (?,?,?,?,?) ON CONFLICT(key,lang,ed,foil) DO UPDATE SET qty = qty + excluded.qty", (key, lang, ed, int(foil), delta))
        return True
    row = c.execute("SELECT qty FROM prints WHERE key=? AND lang=? AND ed=? AND foil=?", (key, lang, ed, int(foil))).fetchone()
    if not row:
        return False
    if row["qty"] + delta > 0:
        c.execute("UPDATE prints SET qty = qty + ? WHERE key=? AND lang=? AND ed=? AND foil=?", (delta, key, lang, ed, int(foil)))
    else:
        c.execute("DELETE FROM prints WHERE key=? AND lang=? AND ed=? AND foil=?", (key, lang, ed, int(foil)))
    return True


def _trim_prints(c, key, lang):
    """Nach dem Abziehen: Zuordnungen über dem Bestand lösen, die zuletzt angelegte zuerst."""
    while open_prints(c, key, lang) < 0:
        r = c.execute("SELECT ed, foil FROM prints WHERE key=? AND lang=? ORDER BY rowid DESC LIMIT 1", (key, lang)).fetchone()
        set_print(c, key, lang, r["ed"], r["foil"], -1)


def prints(c):
    """Kartenname -> [{lang, ed, foil, qty}]"""
    out = {}
    for r in c.execute("SELECT * FROM prints ORDER BY rowid"):
        out.setdefault(r["key"], []).append({"lang": r["lang"], "ed": r["ed"], "foil": bool(r["foil"]), "qty": r["qty"]})
    return out


def save_deck(c, game, name, entries, kind="list"):
    # Bereich „cmd“ (Commander) liegt im Hauptdeck; welche Karten es sind, steht am Deck
    commander = list(dict.fromkeys(k for _, k, s in entries if s == "cmd"))
    cur = c.execute("INSERT INTO decks (game, name, created, kind, format, commander) VALUES (?,?,?,?,?,?)",
                    (game, name, time.time(), kind, "commander" if commander else "", json.dumps(commander)))
    c.executemany("INSERT INTO deck_cards VALUES (?,?,?,?,?)",
                  [(cur.lastrowid, k, "main" if s == "cmd" else s, q, i) for i, (q, k, s) in enumerate(entries)])
    return cur.lastrowid


def in_decks(c, game):
    """Schlüssel -> [{id, name, qty}] für Karten, die gerade in einem gebauten Deck stecken."""
    out = {}
    for r in c.execute("SELECT d.id, d.name, k.key, SUM(k.qty) q FROM decks d JOIN deck_cards k ON k.deck_id = d.id "
                       "WHERE d.game=? AND d.kind='built' GROUP BY d.id, k.key ORDER BY d.created", (game,)):
        out.setdefault(r["key"], []).append({"id": r["id"], "name": r["name"], "qty": r["q"]})
    return out


def scan_id(c):
    """Kennung für einen neuen Scan. Nie eine schon benutzte: das Handy könnte sonst mit „Zurück“ eine spätere Karte löschen."""
    return max(time.time_ns() // 1_000_000, c.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM scans").fetchone()[0])


def prices_on(c, game, day="9999"):
    """Je Karte der letzte festgehaltene Preis bis zu diesem Tag, sonst der älteste danach."""
    q = "SELECT key, price, {}(day) FROM price_log WHERE game=? AND day{}? GROUP BY key"  # SQLite nimmt den Preis aus der Zeile mit MIN/MAX
    return {r["key"]: r["price"] for how in (("MIN", ">"), ("MAX", "<=")) for r in c.execute(q.format(*how), (game, day))}


def log_prices(c, game, day, price, worth):
    """Tagesstand festhalten: Gesamtwert, und je Karte der Preis, wenn er sich geändert hat. price: Schlüssel -> Preis oder None.
    worth: (Schlüssel, Anzahl) -> Wert dieser Exemplare; kennt anders als price auch Edition und Foil."""
    have = owned(c, game)
    keys = set(have) | {r["key"] for r in c.execute("SELECT key FROM wishes WHERE game=?", (game,))}
    last = prices_on(c, game)
    c.executemany("INSERT OR REPLACE INTO price_log VALUES (?,?,?,?)",
                  [(game, k, day, p) for k in keys if (p := price(k)) is not None and last.get(k) != p])
    if have:
        c.execute("INSERT OR REPLACE INTO value_log VALUES (?,?,?,?)",
                  (game, day, round(sum(worth(k, n) for k, n in have.items()), 2), sum(have.values())))


# ---------- Sicherungen und fremde Datenbanken ----------
# Eine Datenbank aus einem anderen Ordner kann beschädigt oder gebastelt sein. Deshalb wird sie nie selbst benutzt: gelesen werden
# nur echte Tabellen, nur bekannte Spalten, nur Werte in der erwarteten Form, mit Zeitlimit. Alles landet in einer frischen Datenbank.
TABLES = ("collection", "decks", "deck_cards", "scans", "wishes", "places", "prints", "price_log", "value_log")
STAMP = re.compile(r"\d{8}-\d{6}", re.A)  # Name eines Scan-Fotos; wird als Dateiname benutzt


def _json_list(v, ok):
    try:
        v = json.loads(v)
    except (TypeError, ValueError, RecursionError):
        return False
    return isinstance(v, list) and len(v) <= 20 and all(map(ok, v))


def _text(v, n=300):
    return isinstance(v, str) and len(v) <= n


def _whole(v, low=0, high=2**52):  # Nummern müssen auch in der Oberfläche (JavaScript) noch genau sein
    return isinstance(v, int) and low <= v <= high


def _number(v):
    return isinstance(v, (int, float)) and abs(v) < 1e15


CHECK = {
    "game": lambda v: v in ("mtg", "dcg"), "key": _text, "name": _text, "place": _text, "ed": _text, "day": lambda v: _text(v, 10),
    "lang": lambda v: v in ("DE", "EN", "?"), "section": lambda v: v in ("main", "side"), "kind": lambda v: v in ("list", "built"),
    "id": _whole, "deck_id": _whole, "pos": _whole, "cards": _whole, "qty": lambda v: _whole(v, high=1_000_000),
    "foil": lambda v: v in (0, 1), "unsure": lambda v: v in (0, 1),
    "price": _number, "value": _number, "created": lambda v: v is None or _number(v), "time": _number, "target": lambda v: v is None or _number(v),
    "notes": lambda v: _text(v, 5000), "format": lambda v: _text(v, 20), "commander": lambda v: _text(v, 2000) and _json_list(v, _text),
    "stamp": lambda v: v is None or bool(_text(v) and STAMP.fullmatch(v)),
    "alts": lambda v: v is None or (_text(v, 5000) and _json_list(v, lambda a: isinstance(a, list) and len(a) == 2 and all(map(_text, a)))),
}


def _foreign(path, seconds):
    """Fremde Datenbank nur zum Lesen öffnen; nach `seconds` bricht jede Abfrage ab."""
    c = sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)
    c.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
    c.execute("PRAGMA trusted_schema=OFF")
    end = time.monotonic() + seconds
    c.set_progress_handler(lambda: time.monotonic() > end, 10_000)
    return c


def _real(c, table):
    """Eine gewöhnliche Tabelle? Sichten und virtuelle Tabellen könnten beliebigen Code der Datei ausführen."""
    return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=? AND sql LIKE 'CREATE TABLE%'", (table,)).fetchone())


def _count(path):
    with closing(_foreign(path, 2)) as c:
        if not _real(c, "collection") or not _real(c, "decks"):
            raise sqlite3.DatabaseError("keine Kartenscanner-Datenbank")
        return {"cards": int(c.execute("SELECT COALESCE(SUM(qty), 0) FROM collection").fetchone()[0]),
                "decks": c.execute("SELECT COUNT(*) FROM decks").fetchone()[0]}


def _copy(path):
    """Inhalt einer fremden Datenbank geprüft in eine frische im Arbeitsspeicher übernehmen. Passt etwas nicht: sqlite3.DatabaseError."""
    new = sqlite3.connect(":memory:")
    new.row_factory = sqlite3.Row
    init(new)
    with closing(_foreign(path, 60)) as src:
        for table in TABLES:
            if not _real(src, table):
                if table in ("collection", "decks"):
                    raise sqlite3.DatabaseError("keine Kartenscanner-Datenbank")
                continue  # ältere Version: diese Tabelle gab es noch nicht
            theirs = {r[1] for r in src.execute(f"PRAGMA table_info({table})")}
            cols = [r["name"] for r in new.execute(f"PRAGMA table_info({table})") if r["name"] in theirs]
            if not cols:
                raise sqlite3.DatabaseError(f"{table}: unbekannter Aufbau")

            def rows():
                for r in src.execute(f"SELECT {', '.join(cols)} FROM {table}"):
                    for col, v in zip(cols, r):
                        if not CHECK[col](v):
                            raise sqlite3.DatabaseError(f"{table}.{col}: unerwarteter Wert")
                    yield r
            new.executemany(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", rows())
    new.execute("DELETE FROM deck_cards WHERE deck_id NOT IN (SELECT id FROM decks)")
    if new.execute("SELECT 1 FROM prints p GROUP BY key, lang HAVING SUM(qty) > (SELECT COALESCE(SUM(qty), 0) FROM collection c WHERE c.game='mtg' AND c.key=p.key AND c.lang=p.lang)").fetchone():
        raise sqlite3.DatabaseError("mehr Editionen als Karten")
    new.commit()
    return new


def backups():
    out = []
    for f in (DB.parent / "backups").glob("sammlung-*.db"):
        try:
            out.append({"file": f.name, "time": f.stat().st_mtime, **_count(f)})
        except (sqlite3.Error, OSError):  # beschädigte Sicherung nicht anbieten
            pass
    return sorted(out, key=lambda b: (b["time"], b["file"]), reverse=True)


def replace_with(path):
    """Sammlung und Decks durch eine andere Datenbank ersetzen. Der jetzige Stand kommt vorher in die Sicherungen."""
    with closing(_copy(path)) as src:  # wirft einen Fehler, bevor etwas überschrieben wird
        backup("vorher")
        with closing(sqlite3.connect(DB, timeout=10)) as dst:
            src.backup(dst)


KEEP = {"start": 10, "vorher": 30}


def backup(why="start"):
    """Kopie der Sammlung in data/backups. „vorher“ (vor Import, Umzug, Zurückholen) zählt getrennt: Programmstarts verdrängen sie nicht."""
    if not DB.exists():
        return
    d = DB.parent / "backups"; d.mkdir(exist_ok=True)
    name = "sammlung-vorher-" if why == "vorher" else "sammlung-"
    dst = d / f"{name}{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() // 1_000_000 % 1000:03d}.db"  # nie eine vorhandene überschreiben
    with closing(sqlite3.connect(DB)) as src, closing(sqlite3.connect(dst)) as out:
        src.backup(out)  # SQLite-Backup: konsistent, auch wenn gerade geschrieben wird
    for old in sorted(d.glob(name + "2*.db"))[:-KEEP[why]]:
        old.unlink()
    return dst
