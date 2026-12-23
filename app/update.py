"""Neue Karten nachladen, ohne neue Programmversion, und nachsehen, ob es eine neue Version gibt.

Kartendaten: Kartenliste von Scryfall holen, nur die unbekannten Drucke ansehen, deren Bilder einmal durch das Bildmodell
schicken und hinten an den Index hängen. Geschrieben wird erst ganz am Ende; bricht das Laden ab, bleibt alles beim Alten.
"""
import json, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cv2
import numpy as np
import requests
import digimon
import edition
import fetch_data
import safe
from version import VERSION

DATA = Path(__file__).resolve().parent.parent / "data"
LATEST = "https://api.github.com/repos/Finraen/tcg-card-scanner/releases/latest"
state = {"state": "aus", "step": "", "done": 0, "total": 0, "new": 0}  # für die Oberfläche; state: aus, läuft, fertig, fehler


def newer(tag, than=VERSION):
    num = lambda s: tuple(int(x) for x in s.lstrip("v").split("."))
    try:
        return num(tag) > num(than)
    except ValueError:
        return False


def latest_version():
    """Neuere Version auf GitHub -> {version, url} oder None. Übertragen wird dabei nichts außer der Anfrage selbst."""
    d = safe.load_json(LATEST, 1_000_000, timeout=15, headers={"User-Agent": f"Kartenscanner/{VERSION}"})
    return {"version": d["tag_name"].lstrip("v"), "url": "https://github.com/Finraen/tcg-card-scanner/releases/latest"} if newer(d["tag_name"]) else None


def _image(card):
    try:
        img = cv2.imdecode(np.frombuffer(safe.image(card["img"], fetch_data.S, timeout=30), np.uint8), cv2.IMREAD_COLOR)
    except (requests.RequestException, cv2.error):
        img = None
    if card["game"] == "dcg":
        time.sleep(.7)  # DigimonCard.io erlaubt 15 Anfragen pro 10 s
    return card, img


def _german(sets):
    """Deutsche Drucke der angegebenen Sets über die Scryfall-Suche (statt der 200 MB großen Liste aller Sprachen)."""
    for s in sorted(sets):
        url, params = "https://api.scryfall.com/cards/search", {"q": f"lang:de set:{s}", "unique": "prints", "include_multilingual": "true"}
        while url:
            time.sleep(.15)
            try:
                d = safe.load_json(safe.scryfall(url), 20_000_000, fetch_data.S, params=params, timeout=30, allow_redirects=False)
            except requests.HTTPError as e:
                if e.response.status_code == 404:  # keine deutschen Karten in diesem Set
                    break
                raise
            yield from d["data"]
            url, params = d.get("next_page"), None


def run(embed, with_digimon):
    """Alles laden und schreiben -> Anzahl neuer Drucke. embed: Liste von Bildern -> Vektoren (vom Erkenner, mit dessen Sperre)."""
    old = json.loads((DATA / "cards.json").read_text(encoding="utf-8"))
    # Nach einem Absturz mitten im Speichern kann eine Datei länger sein: es gilt der gemeinsame Anfang, sonst verrutschen alle neuen Zeilen
    ids, index = json.loads((DATA / "index_ids.json").read_text()), np.load(DATA / "index.npy")
    n = min(len(ids), len(index)); ids, index = ids[:n], index[:n]
    have = {c["id"] for c in old["mtg"]} & set(ids)
    state.update(step="liste")
    rows = [r for c in fetch_data.stream_jsonl_gz(fetch_data.bulk_uri("unique_artwork")) if (r := fetch_data.card_row(c))]
    new = [r for r in rows if r["id"] not in have]

    state.update(step="texte")
    f = DATA / "details.json"
    before = json.loads(f.read_text(encoding="utf-8"))["mtg"] if f.exists() else {}
    texts, name_of = {}, {}
    for c in fetch_data.stream_jsonl_gz(fetch_data.bulk_uri("oracle_cards")):
        if c.get("layout") not in fetch_data.SKIP_LAYOUTS:
            name = c["name"].split(" // ")[0]
            texts.setdefault(name, {**fetch_data.detail_row(c), **{k: v for k, v in before.get(name, {}).items() if k.startswith("de_")}})
            name_of[fetch_data.oracle_id(c)] = name
    de = dict(old["de_names"])
    for c in _german({r["set"] for r in new}):
        oid = fetch_data.oracle_id(c)
        if n := c.get("printed_name") or (c.get("card_faces") or [{}])[0].get("printed_name"):
            de.setdefault(oid, n.split(" // ")[0])
        if (x := texts.get(name_of.get(oid))) and "de_text" not in x:
            fetch_data.add_german(x, c)

    dcg = digimon.fetch(fetch_data.S) if with_digimon else None
    todo = new + [c for c in (dcg or {"cards": []})["cards"] if c["id"] not in set(ids)]
    state.update(step="bilder", done=0, total=len(todo))
    vecs, got = [], []

    def add(batch):
        ok = [(c, i) for c, i in batch if i is not None]  # Bild (noch) nicht da: beim nächsten Update erneut versuchen
        if ok:
            vecs.append(embed([i for _, i in ok]).astype(np.float16)); got.extend(c["id"] for c, _ in ok)
        state["done"] += len(batch)
    # Magic-Bilder kommen vom CDN (4 gleichzeitig), Digimon einzeln nacheinander
    for game, workers in (("mtg", 4), ("dcg", 1)):
        part = [c for c in todo if c["game"] == game]
        with ThreadPoolExecutor(workers) as ex:
            for i in range(0, len(part), 32):
                add(list(ex.map(_image, part[i:i + 32])))

    printings = fetch_data.prints()  # letzter Download; ab hier wird nur noch geschrieben
    state.update(step="speichern")
    if got:
        safe.write(DATA / "index.npy", lambda f: np.save(f, np.concatenate([index, *vecs])))
        safe.write_json(DATA / "index_ids.json", ids + got)
    fresh = {r["id"]: r for r in rows}
    cards = [fresh.pop(c["id"], c) for c in old["mtg"]] + [r for r in new if r["id"] in fresh]
    safe.write_json(DATA / "cards.json", {"mtg": cards, "de_names": de, "date": time.strftime("%Y-%m-%d")})
    safe.write_json(f, {"mtg": texts})
    if dcg:
        digimon.save(dcg)
    edition.save(*printings)
    return len(got)


if __name__ == "__main__":
    assert newer("v1.10.0", "1.9.3") and newer("v2.0", "1.9.9") and not newer("v1.1.0", "1.1.0") and not newer("beta", "1.0.0")
    print("update ok")
