"""Selbsttest der Erkennung ohne Handy: simulierte Handyfotos aus Index-Bildern + echte deutsche Scryfall-Scans.

python phase0/selftest.py [ANZAHL]
"""
import json, random, sys, time
from pathlib import Path
import cv2
import numpy as np
import requests
from recognize import full_recognizer, recognize_scan, DATA

random.seed(1)
S = requests.Session()
S.headers.update({"User-Agent": "KartenscannerPhase0/0.1", "Accept": "application/json"})


def fake_photo(card):
    """Karte leicht schräg, unscharf, andere Helligkeit, mit Rand – wie ein grober Handy-Ausschnitt. -> (Bild, Ecken)"""
    h, w = card.shape[:2]
    pad = int(w * .08)
    bg = np.full((h + 2 * pad, w + 2 * pad, 3), random.randint(20, 90), np.uint8)
    j = lambda: random.uniform(-.025, .025) * w
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32([[pad + j(), pad + j()], [pad + w + j(), pad + j()], [pad + w + j(), pad + h + j()], [pad + j(), pad + h + j()]])
    img = cv2.warpPerspective(card, cv2.getPerspectiveTransform(src, dst), bg.shape[1::-1], dst=bg, borderMode=cv2.BORDER_TRANSPARENT)
    img = cv2.convertScaleAbs(img, alpha=random.uniform(.75, 1.2), beta=random.uniform(-25, 25))
    img = cv2.GaussianBlur(img, (0, 0), random.uniform(.5, 1.6))
    quad = [pad, pad, pad + w, pad, pad + w, pad + h, pad, pad + h]  # Ecken wie vom Handy: ungefähr, nicht exakt
    return cv2.imdecode(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])[1], cv2.IMREAD_COLOR), quad


def german_samples(n):
    out = DATA / "test_de"
    out.mkdir(exist_ok=True)
    cards = S.get("https://api.scryfall.com/cards/search", params={"q": "lang:de game:paper -is:token year>=2015", "order": "random"}, timeout=30).json()["data"]
    res = []
    for c in cards[:n]:
        uris = c.get("image_uris") or c["card_faces"][0]["image_uris"]
        f = out / f"{c['id']}.jpg"
        if not f.exists():
            f.write_bytes(S.get(uris["normal"], timeout=30).content)
            time.sleep(.12)
        res.append((f, c["name"].split(" // ")[0]))
    return res


def main(n):
    rec = full_recognizer()
    ids = random.sample(rec.ids, n)
    ok = 0; t = time.time()
    for cid in ids:
        card = rec.cards[cid]
        r, _ = recognize_scan(rec, *fake_photo(cv2.imread(str(DATA / "img" / (cid.replace(":", "_") + ".jpg")))))
        good = r["name"] == card["name"] and (card["game"] == "mtg" or r["number"] == card["number"])
        ok += good
        if not good:
            print("  FALSCH:", card["name"], card.get("number", ""), "->", r["name"], r.get("number", ""), "| ocr:", r["ocr"], "| src:", r["source"])
    print(f"Simulierte Fotos: {ok}/{n} richtig, Ø {(time.time() - t) / n * 1000:.0f} ms")

    de = german_samples(25)
    ok = okl = 0
    for f, name in de:
        r, _ = recognize_scan(rec, *fake_photo(cv2.imread(str(f))))
        ok += r["name"] == name; okl += r["name"] == name and r["lang"] == "DE"
        if not (r["name"] == name and r["lang"] == "DE"):
            print("  DE FALSCH:", name, "->", r["name"], r["lang"], "| ocr:", r["ocr"], "| src:", r["source"])
    print(f"Deutsche Karten: Name {ok}/{len(de)}, Name+Sprache {okl}/{len(de)}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 200)
