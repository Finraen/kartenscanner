"""Cardmarket-Preise aus den öffentlichen Tageslisten (Preis-Guide + Produktliste), einmal pro Tag aktualisiert.

Wert pro Karte: 30-Tage-Durchschnitt (normal, nicht Foil); fehlt er, Trend, dann Durchschnitt.
Magic wird nach Name geführt -> „ab“-Preis = günstigster Druck. Digimon über die Nummer -> günstigster Druck dieser Nummer.
Sprachen trennen die öffentlichen Listen nicht: der Preis gilt für alle Sprachen zusammen.
"""
import json, re, threading, time
from pathlib import Path
import requests

DATA = Path(__file__).resolve().parent.parent / "data"
FILE = DATA / "prices.json"
BASE = "https://downloads.s3.cardmarket.com/productCatalog"
GAMES = {"mtg": 1, "dcg": 17}
DCG_NUM = re.compile(r"\(([A-Z]{1,4}\d{0,2}-\d{2,3})\)")
_lock = threading.Lock()
_prices = {"mtg": {}, "dcg": {}, "date": None}


def value(g):
    for k in ("avg30", "trend", "avg"):
        v = g.get(k)
        if v:
            return float(v)
    return None


def build(products, guides, game):
    """Produktliste + Preis-Guide -> {Schlüssel: Preis}; pro Schlüssel der günstigste Druck."""
    price = {g["idProduct"]: value(g) for g in guides}
    out = {}
    for p in products:
        v = price.get(p["idProduct"])
        if not v:
            continue
        if game == "dcg":
            m = DCG_NUM.search(p["name"])
            key = m.group(1) if m else None
        else:
            key = re.sub(r"\s*\(V\.\d+\)$", "", p["name"]).split(" // ")[0].strip()
        if key and (key not in out or v < out[key]):
            out[key] = round(v, 2)
    return out


def refresh():
    s = requests.Session()
    s.headers["User-Agent"] = "Kartenscanner/1.0"
    new = {"date": time.strftime("%Y-%m-%d")}
    for game, gid in GAMES.items():
        products = s.get(f"{BASE}/productList/products_singles_{gid}.json", timeout=120).json()["products"]
        guides = s.get(f"{BASE}/priceGuide/price_guide_{gid}.json", timeout=120).json()["priceGuides"]
        new[game] = build(products, guides, game)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(new), encoding="utf-8")
    tmp.replace(FILE)  # erst komplett schreiben, dann tauschen: nie eine halbe Datei
    with _lock:
        _prices.update(new)
    print(f"Preise aktualisiert: {len(new['mtg'])} Magic, {len(new['dcg'])} Digimon", flush=True)


def start():
    """Gespeicherte Preise sofort laden; sind sie älter als 20 Stunden, im Hintergrund neu holen."""
    if FILE.exists():
        with _lock:
            _prices.update(json.loads(FILE.read_text(encoding="utf-8")))
    stale = not FILE.exists() or time.time() - FILE.stat().st_mtime > 20 * 3600
    if stale:
        def run():
            try:
                refresh()
            except Exception as e:  # ohne Internet: alte Preise behalten
                print("Preise nicht aktualisiert:", e, flush=True)
        threading.Thread(target=run, daemon=True).start()


def get(game, key):
    with _lock:
        return _prices.get(game, {}).get(key)


def date():
    return _prices.get("date")


if __name__ == "__main__":
    prods = [{"idProduct": 1, "name": "Agumon (BT1-010)"}, {"idProduct": 2, "name": "Agumon (BT1-010) (V.2)"},
             {"idProduct": 3, "name": "Lightning Bolt"}, {"idProduct": 4, "name": "Lightning Bolt"},
             {"idProduct": 5, "name": "Fire // Ice"}, {"idProduct": 6, "name": "Leer"}]
    guides = [{"idProduct": 1, "avg30": 3.11}, {"idProduct": 2, "avg30": 9.5}, {"idProduct": 3, "avg30": 400},
              {"idProduct": 4, "avg30": 0, "trend": 1.2}, {"idProduct": 5, "avg30": .5}, {"idProduct": 6}]
    assert build(prods, guides, "dcg") == {"BT1-010": 3.11}, build(prods, guides, "dcg")
    # Magic: Versions-Zusatz „(V.2)“ fällt weg, Doppelkarten zählen unter der Vorderseite, 0 als Preis wird übersprungen
    assert build(prods, guides, "mtg") == {"Agumon (BT1-010)": 3.11, "Lightning Bolt": 1.2, "Fire": 0.5}, build(prods, guides, "mtg")
    print("build ok")
