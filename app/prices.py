"""Cardmarket-Preise aus den öffentlichen Tageslisten (Preis-Guide + Produktliste), einmal pro Tag aktualisiert.

Wert pro Karte: 30-Tage-Durchschnitt (normal, nicht Foil); fehlt er, Trend, dann Durchschnitt.
Magic wird nach Name geführt -> „ab“-Preis = günstigster Druck. Digimon über die Nummer -> günstigster Druck dieser Nummer.
Sprachen trennen die öffentlichen Listen nicht: der Preis gilt für alle Sprachen zusammen.
"""
import json, re, threading, time
from pathlib import Path
import requests
import safe
from version import VERSION

DATA = Path(__file__).resolve().parent.parent / "data"
FILE = DATA / "prices.json"
BASE = "https://downloads.s3.cardmarket.com/productCatalog"
GAMES = {"mtg": 1, "dcg": 17}
DCG_NUM = re.compile(r"\(([A-Z]{1,4}\d{0,2}-\d{2,3})\)")
_lock = threading.Lock()
_prices = {"mtg": {}, "dcg": {}, "prints": {}, "date": None}
on_change = None  # wird nach dem Laden oder Aktualisieren aufgerufen (Preisverlauf, siehe server.py)


def value(g, foil=""):
    for k in ("avg30", "trend", "avg"):
        v = g.get(k + foil)
        if v and 0 < float(v) < 1_000_000:  # auch „unendlich“ fällt hier heraus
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


def by_print(guides):
    """Preis-Guide -> {Cardmarket-Produkt: [normal, Foil]} für Karten mit bekannter Edition."""
    out = {str(g["idProduct"]): [value(g), value(g, "-foil")] for g in guides}
    return {k: v for k, v in out.items() if any(v)}


def refresh():
    s = requests.Session()
    s.headers["User-Agent"] = f"Kartenscanner/{VERSION}"
    new = {"date": time.strftime("%Y-%m-%d")}
    for game, gid in GAMES.items():
        products = safe.load_json(f"{BASE}/productList/products_singles_{gid}.json", session=s, timeout=120)["products"]
        guides = safe.load_json(f"{BASE}/priceGuide/price_guide_{gid}.json", session=s, timeout=120)["priceGuides"]
        new[game] = build(products, guides, game)
        if game == "mtg":
            new["prints"] = by_print(guides)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(new), encoding="utf-8")
    tmp.replace(FILE)  # erst komplett schreiben, dann tauschen: nie eine halbe Datei
    with _lock:
        _prices.update(new)
    if on_change:
        on_change()
    print(f"Preise aktualisiert: {len(new['mtg'])} Magic, {len(new['dcg'])} Digimon", flush=True)


def start(fetch=True):
    """Gespeicherte Preise sofort laden; sind sie älter als 20 Stunden, im Hintergrund neu holen (nur mit fetch)."""
    if FILE.exists():
        with _lock:
            _prices.update(json.loads(FILE.read_text(encoding="utf-8")))
        if on_change:
            on_change()
    stale = not _prices["prints"] or time.time() - FILE.stat().st_mtime > 20 * 3600
    if stale and fetch:
        def run():
            try:
                refresh()
            except Exception as e:  # ohne Internet: alte Preise behalten
                print("Preise nicht aktualisiert:", e, flush=True)
        threading.Thread(target=run, daemon=True).start()


def get(game, key):
    with _lock:
        return _prices.get(game, {}).get(key)


def of_print(key, product, foil):
    """Preis eines bestimmten Drucks; ist dafür nichts bekannt, der „ab“-Preis der Karte."""
    with _lock:
        normal, shiny = _prices["prints"].get(str(product), (None, None))
    return (shiny or normal if foil else normal or shiny) or get("mtg", key)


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
    assert by_print([{"idProduct": 7, "avg30": 2, "avg30-foil": 0, "trend-foil": 9}, {"idProduct": 8}]) == {"7": [2.0, 9.0]}
    _prices.update(prints={"7": [2.0, 9.0], "8": [None, 4.0]}, mtg={"X": 1.0})
    assert [of_print("X", 7, 0), of_print("X", 7, 1), of_print("X", 8, 0), of_print("X", 99, 1)] == [2.0, 9.0, 4.0, 1.0]
    print("build ok")
