"""Digimon-Kartenliste von DigimonCard.io (https://digimoncard.io/api-documentation).

Wird nicht mitgeliefert: Laut Nutzungsbedingungen darf der Datensatz nicht weiterverbreitet werden. Die App lädt ihn
deshalb selbst, sobald Digimon in den Einstellungen an ist: zwei API-Anfragen (Grenze: 15 pro 10 s), Ergebnis in
data/digimon.json. Mitgeliefert wird nur der Bildindex (eigene Zahlenvektoren je Kartennummer).
"""
import json, time
from pathlib import Path
import requests

DATA = Path(__file__).resolve().parent.parent / "data"
FILE = DATA / "digimon.json"
API = "https://digimoncard.io/api-public"
SERIES = "series=Digimon%20Card%20Game&sort=name"
DETAIL_FIELDS = (("type", "type"), ("level", "level"), ("cost", "play_cost"), ("dp", "dp"), ("form", "form"),
                 ("attribute", "attribute"), ("trait", "digi_type"), ("rarity", "rarity"), ("evo_cost", "evolution_cost"),
                 ("evo_color", "evolution_color"), ("evo_level", "evolution_level"), ("effect", "main_effect"),
                 ("inherited", "source_effect"), ("digivolve", "alt_effect"))


def fetch(session=None):
    """-> {"cards": [...], "details": {Nummer: {...}}, "date": ...} direkt von der API."""
    s = session or requests.Session()
    s.headers.setdefault("User-Agent", "Kartenscanner")
    names = s.get(f"{API}/getAllCards?{SERIES}", timeout=60, headers={"Accept-Encoding": "gzip"})
    names.raise_for_status()
    rows = s.get(f"{API}/search?{SERIES}", timeout=120)
    rows.raise_for_status()
    rows = rows.json()
    colors = {r["id"]: [x for x in (r.get("color"), r.get("color2")) if x] for r in rows}
    # ACE-Karten heißen bei DigimonCard.io wie die normale Karte, erkennbar sind sie an „Overflow“
    ace = {r["id"] for r in rows if "Overflow" in " ".join(str(r.get(k) or "") for k in ("main_effect", "source_effect", "alt_effect"))}
    cards = []
    for d in names.json():
        n = d["cardnumber"]
        name = d["name"] + (" ACE" if n in ace and not d["name"].endswith(" ACE") else "")
        cards.append({"id": "dcg:" + n, "game": "dcg", "name": name, "number": n, "set": n.split("-")[0],
                      "img": f"https://images.digimoncard.io/images/cards/{n}.jpg", "colors": colors.get(n, [])})
    details = {r["id"]: {k: r.get(src) for k, src in DETAIL_FIELDS} for r in rows}
    return {"cards": cards, "details": details, "date": time.strftime("%Y-%m-%d")}


def save(data):
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(FILE)  # nie eine halbe Datei


def load():
    """Gespeicherte Liste oder None, wenn Digimon noch nie geladen wurde."""
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def ensure():
    data = load()
    if data is None:
        data = fetch()
        save(data)
    return data
