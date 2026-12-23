"""Prüfstand: echte Scans aus data/scans gegen die aktuelle Erkennung.

python app/bench.py label   -> data/scans/labels.json anlegen/ergänzen (was die Karte wirklich war)
python app/bench.py         -> Trefferquote, Bildvergleich-Werte, Tempo

Beschriftung: sichere Live-Treffer (Texterkennung) werden übernommen, leere Fächer als „empty“.
Bei unsicheren Scans entscheidet LABEL_FIX (von Hand bestätigt) oder sie bleiben unbeschriftet.
"""
import glob, json, statistics, sys, time
from pathlib import Path
import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recognize import CARD_H, CARD_W, full_recognizer, extract_card, is_card, recognize_scan

SCANS = Path(__file__).resolve().parent.parent / "data" / "scans"
LABELS = SCANS / "labels.json"
# Vom Nutzer am 03.12. bestätigt: diese Scans wurden live falsch erkannt
LABEL_FIX = {"20261203-190607": "EX10-074", "20261203-190804": "BT9-109", "20261203-190851": "BT9-109",
             "20261203-190853": "BT9-109", "20261203-190855": "BT9-109", "20261203-191032": "LM-032",
             "20261203-191035": "LM-032", "20261203-191036": "LM-032", "20261203-191038": "LM-032",
             "20261203-191146": "LM-032", "20261204-172902": "Gogo, Mysterious Mime", "20261204-173132": "Gogo, Mysterious Mime",
             "20261204-172844": "empty"}


def scans():
    for f in sorted(glob.glob(str(SCANS / "*.json"))):
        if f.endswith("labels.json"):
            continue
        try:
            yield Path(f).stem, json.load(open(f, encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue


def scan_input(stamp, meta):
    """Rohbild + Ecken wie live. Alte Scans ohne Ecken: das Handy schickte den Kartenbereich plus 4 % Rand je Seite."""
    img = cv2.imread(str(SCANS / f"{stamp}.jpg"))
    quad = [float(n) for n in meta.get("quad", "").split(",")] if meta.get("quad") else []
    if len(quad) != 8:
        h, w = img.shape[:2]
        px, py = round(w * .04 / 1.08), round(h * .04 / 1.08)
        return img[py:h - py, px:w - px], None
    return img, quad


def card_image(stamp, meta):
    return extract_card(*scan_input(stamp, meta))


def key_of(r):
    return r.get("number") if r.get("game") == "dcg" else r.get("name")


def label():
    labels = json.loads(LABELS.read_text(encoding="utf-8")) if LABELS.exists() else {}
    for stamp, meta in scans():
        if stamp in LABEL_FIX:
            labels[stamp] = LABEL_FIX[stamp]
        elif meta.get("corrected"):  # in der App korrigiert: das ist die richtige Antwort
            labels[stamp] = meta["corrected"]["key"]
        elif stamp not in labels:
            if not meta.get("card"):
                labels[stamp] = "empty"
            elif meta.get("source") in ("ocr-nummer", "ocr-name", "ocr", "bild+ocr"):
                labels[stamp] = key_of(meta)
    LABELS.write_text(json.dumps(labels, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(labels), "beschriftet:", sum(v == "empty" for v in labels.values()), "leer,", sum(v != "empty" for v in labels.values()), "Karten")


def run(rec=None):
    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    rec = rec or full_recognizer()
    ok = empty_ok = cards = empties = image_only = 0
    scores, times, wrong = [], [], []
    for stamp, meta in scans():
        want = labels.get(stamp)
        if not want:
            continue
        t = time.time()
        r, _ = recognize_scan(rec, *scan_input(stamp, meta))
        times.append((time.time() - t) * 1000)
        card = is_card(r)
        if want == "empty":
            empties += 1
            empty_ok += not card
            if card:
                wrong.append(f"{stamp}: leer, erkannt als {key_of(r)}")
            continue
        cards += 1
        scores.append(r["art_score"])
        image_only += r["source"] == "bild"
        if card and key_of(r) == want:
            ok += 1
        else:
            wrong.append(f"{stamp}: {want} -> {key_of(r) if card else 'keine Karte'} ({r['source']}, {r['art_score']})")
    print(f"Karten richtig: {ok}/{cards}  | leere Fächer verworfen: {empty_ok}/{empties}  | nur Bildvergleich: {image_only}")
    print(f"Bildvergleich Median {statistics.median(scores):.3f}  | Dauer Median {statistics.median(times):.0f} ms, max {max(times):.0f} ms")
    for w in wrong:
        print("  ✗", w)
    return ok, cards, empty_ok, empties


if __name__ == "__main__":
    label() if sys.argv[1:] == ["label"] else (None if sys.argv[1:] == ["stress"] else run())


# ---------- Stresstest: dieselben echten Karten unter schwierigen Bedingungen ----------
def _glare(c):
    o = c.copy(); h, w = c.shape[:2]
    cv2.ellipse(o, (int(w * .62), int(h * .35)), (int(w * .22), int(h * .1)), -25, 0, 360, (255, 255, 255), -1)
    return cv2.addWeighted(cv2.GaussianBlur(o, (0, 0), 9), .55, c, .45, 0)


def _shift(c):
    h, w = c.shape[:2]
    m = np.float32([[1, 0, w * .035], [0, 1, h * .025]])  # Ecken 3 % daneben gesetzt
    return cv2.warpAffine(c, m, (w, h), borderMode=cv2.BORDER_REPLICATE)


STRESS = {
    "dunkel": lambda c: cv2.convertScaleAbs(c, alpha=.45, beta=0),
    "spiegelung": _glare,
    "unscharf": lambda c: cv2.GaussianBlur(c, (0, 0), 2.2),
    "verrutscht": _shift,
    "farbstich": lambda c: cv2.convertScaleAbs(c * np.array([.75, .95, 1.25]), alpha=1, beta=0),
}


def stress(rec=None):
    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    rec = rec or full_recognizer()
    items = [(s, m, labels[s]) for s, m in scans() if labels.get(s) and labels[s] != "empty"]
    total = 0
    for name, fn in STRESS.items():
        ok = 0
        for stamp, meta, want in items:
            r = rec.recognize(fn(cv2.resize(card_image(stamp, meta), (CARD_W, CARD_H))))
            ok += is_card(r) and key_of(r) == want
        total += ok
        print(f"  {name:11s} {ok}/{len(items)}")
    print(f"Stresstest gesamt: {total}/{len(items) * len(STRESS)}")
    return total


if __name__ == "__main__" and sys.argv[1:] == ["stress"]:
    stress()
