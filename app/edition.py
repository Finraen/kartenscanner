"""Edition einer Magic-Karte: die kleine Zeile unten links lesen („R 0123“ / „FIC • DE“) und mit allen Drucken dieses Namens abgleichen.

data/prints.json (fetch_data.py oder „Neue Karten laden“): {"sets": {Kürzel: Setname}, "cards": {Name: "set nr cardmarkt-id ausführungen|…"}}
Ausführungen: n = normal, f = Foil, nf = beides. Ein Druck heißt in der App „set/nr“, z. B. „fic/123“.
"""
import json, re
from pathlib import Path
import cv2
import numpy as np

FILE = Path(__file__).resolve().parent.parent / "data" / "prints.json"
_data = {"sets": {}, "cards": {}}


def load():
    global _data
    if FILE.exists():
        _data = json.loads(FILE.read_text(encoding="utf-8"))


def row(c):
    """Scryfall-Karte -> (Name, Eintrag) für prints.json."""
    fin = c.get("finishes") or []
    code = ("n" if "nonfoil" in fin else "") + ("f" if {"foil", "etched"} & set(fin) else "")
    return c["name"].split(" // ")[0], f"{c['set']} {c['collector_number'].replace(' ', '')} {c.get('cardmarket_id') or 0} {code or 'n'}"


def save(rows, sets):
    cards = {}
    for name, entry in rows:
        cards.setdefault(name, []).append(entry)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"sets": sets, "cards": {k: "|".join(v) for k, v in cards.items()}}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(FILE)
    load()


def prints(name):
    """[{ed, set, nr, cm, foil}] aller Papierdrucke dieses Namens; foil: „n“, „f“ oder „nf“."""
    out = []
    for e in filter(None, _data["cards"].get(name, "").split("|")):
        s, nr, cm, fin = e.split(" ")
        out.append({"ed": f"{s}/{nr}", "set": s, "nr": nr, "cm": int(cm), "foil": fin})
    return out


def find(name, ed):
    return next((p for p in prints(name) if p["ed"] == ed), None)


def set_name(code):
    return _data["sets"].get(code, code.upper())


def crop(img, quad):
    """Unterer linker Kartenrand aus dem Rohbild. Reicht etwas über die Karte hinaus, weil der gefundene Umriss oft zu knapp ist."""
    import recognize as r
    q = np.float32(quad).reshape(4, 2)
    big = np.float32(np.clip(q.mean(0) + (q - q.mean(0)) * 1.10, 0, [img.shape[1] - 1, img.shape[0] - 1]))
    size = (r.CARD_W * 2, r.CARD_H * 2)
    found = r.find_card(r.warp(img, big, size), min_area=.45, max_area=.92, ratio=(.68, .76))
    if found is not None:
        back = cv2.getPerspectiveTransform(np.float32([[0, 0], [size[0], 0], size, [0, size[1]]]), big)
        q = cv2.perspectiveTransform(np.float32(found).reshape(1, 4, 2), back)[0]
    w, h = 1250, 1746
    m = cv2.getPerspectiveTransform(np.float32(q), np.float32([[0, 0], [w, 0], [w, h], [0, h]]))
    strip = cv2.warpPerspective(img, np.float64([[1, 0, 0], [0, 1, -h * .89], [0, 0, 1]]) @ m, (int(w * .58), int(h * .20)), flags=cv2.INTER_CUBIC)
    # auf ein Quadrat legen: RapidOCR bläst flache Streifen sonst auf ein Vielfaches auf
    out = np.zeros((strip.shape[1], strip.shape[1], 3), np.uint8)
    out[:strip.shape[0]] = strip
    return out


def match(texts, name):
    """Gelesene Zeilen -> (Druck, Foil-Stern gelesen) oder (None, False). Geraten wird nie: passt mehr als ein Druck, bleibt die Edition offen."""
    ps = prints(name)
    text = " ".join(texts).upper()
    zero = lambda s: s.replace("O", "0").replace("I", "1")
    # Setkürzel steht direkt vor der Sprache; Punkt oder Stern dazwischen geht beim Lesen oft verloren, dann muss das Wort nach DE/EN enden (sonst zählte „FICDENKEN“). „IC·DE“ = abgeschnittenes FIC
    codes = [(zero(a), bool(star)) for a, star in re.findall(r"([A-Z0-9]{1,5})\s*(?:(?:([★*☆])|[·•.\-:])\s*(?:DE|EN)|(?:DE|EN)(?![A-Z0-9]))", text)]
    code_ok = lambda p, full: any(c.endswith(zero(p["set"].upper())) or (not full and len(c) == len(p["set"]) - 1 and zero(p["set"].upper()).endswith(c)) for c, _ in codes)
    nums = [zero(n) for n in re.findall(r"(?<![0-9])[0-9O]{2,4}(?![0-9])", text)]
    num_ok = lambda p, digits: any(len(n) >= digits and n.lstrip("0") == p["nr"].lstrip("0") for n in nums)
    star = any(s for _, s in codes)
    for rule in (lambda p: code_ok(p, True) and num_ok(p, 2),   # beides gelesen
                 lambda p: code_ok(p, False) and num_ok(p, 3),  # erster Buchstabe vom Kürzel fehlt
                 lambda p: num_ok(p, 4),                        # vierstellige Nummer, die es bei diesem Namen nur einmal gibt
                 lambda p: code_ok(p, True)):                   # nur Kürzel, und der Name kommt in dem Set nur einmal vor
        hits = [p for p in ps if rule(p)]
        if hits:
            return (hits[0], star or hits[0]["foil"] == "f") if len(hits) == 1 else (None, False)
    return None, False


def read(rec, img, quad, name):
    """Edition aus einem Handyfoto; (None, False), wenn sie nicht sicher lesbar ist."""
    if quad is None or not prints(name):
        return None, False
    return match(rec.text(crop(img, quad)), name)


if __name__ == "__main__":
    _data["cards"] = {"Anger": "fic 289 5 nf|jud 77 6 nf|dmr 111 7 n", "Mountain": "fin 303 1 n|fin 304 2 n|sum 303 3 n", "Sol Ring": "sld 1011 9 f|sld 2917 8 f|c21 263 4 n"}
    got = lambda t, n: (lambda r: (r[0] and r[0]["ed"], r[1]))(match(t, n))
    assert got(["U 0289", "FFVI", "FICDE GALOR"], "Anger") == ("fic/289", False)
    assert got(["0289", "IC·DE OTUMAMI"], "Anger") == ("fic/289", False)       # Kürzel angeschnitten
    assert got(["FIC★EN X"], "Anger") == ("fic/289", True)                       # Stern = Foil
    assert got(["FICDENKEN"], "Anger") == (None, False)                          # Wort, das nur zufällig so anfängt
    assert got(["Standardland"], "Anger") == (None, False)
    assert got(["FIN·DE"], "Mountain") == (None, False)                          # zwei Drucke im selben Set: offen
    assert got(["L 0303 FFVI", "FINDE DOMENICO"], "Mountain") == ("fin/303", False)
    assert got(["2917", "LD EN"], "Sol Ring") == ("sld/2917", True)              # Druck gibt es nur als Foil
    print("edition ok")
