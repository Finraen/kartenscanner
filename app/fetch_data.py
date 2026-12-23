"""Phase 0: Kartendaten + Bilder laden.

python app/fetch_data.py meta            -> Kartenlisten (MTG unique artwork, DE-Namen; Digimon -> data/digimon.json)
python app/fetch_data.py details         -> Magic-Kartentexte
python app/fetch_data.py images [SETS]   -> Bilder laden; SETS z.B. "blb,dsk,fdn" oder "all"
"""
import gzip, io, json, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests
import digimon
import edition
import safe
from decktools import FORMATS
from version import VERSION

DATA = Path(__file__).resolve().parent.parent / "data"
IMG = DATA / "img"
S = requests.Session()
S.headers.update({"User-Agent": f"Kartenscanner/{VERSION}", "Accept": "application/json;q=0.9,*/*;q=0.8"})
SKIP_LAYOUTS = {"token", "double_faced_token", "emblem", "art_series", "vanguard", "scheme", "planar"}


def bulk_uri(kind):
    for d in safe.load_json("https://api.scryfall.com/bulk-data", 1_000_000, S, timeout=30)["data"]:
        if d["type"] == kind:
            return d["jsonl_download_uri"]
    raise RuntimeError(kind)


def stream_jsonl_gz(url, limit=8_000_000_000):
    with S.get(safe.scryfall(url), stream=True, timeout=120, allow_redirects=False) as r:
        r.raise_for_status()
        if r.status_code != 200:  # Weiterleitung: nicht folgen, aber auch nicht als leere Liste durchgehen lassen
            raise requests.RequestException(f"Unerwartete Antwort {r.status_code}")
        r.raw.decode_content = False
        text = io.TextIOWrapper(gzip.GzipFile(fileobj=r.raw), encoding="utf-8")
        while line := text.readline(5_000_000):  # eine Karte je Zeile; die Grenze hält eine gestörte Datei auf
            limit -= len(line)
            if limit < 0:
                raise requests.RequestException("Antwort zu groß")
            if line.strip():
                yield json.loads(line)


def meta():
    DATA.mkdir(exist_ok=True)
    mtg = []
    for c in stream_jsonl_gz(bulk_uri("unique_artwork")):
        if row := card_row(c):
            mtg.append(row)
    print("MTG artworks:", len(mtg))

    # Deutsche Namen je oracle_id (für OCR-Abgleich und Sprache)
    de = {}
    for c in stream_jsonl_gz(bulk_uri("all_cards")):
        if c.get("lang") == "de":
            n = c.get("printed_name") or (c.get("card_faces") or [{}])[0].get("printed_name")
            oid = c.get("oracle_id") or (c.get("card_faces") or [{}])[0].get("oracle_id")
            if n and oid:
                de.setdefault(oid, n.split(" // ")[0])
    print("DE-Namen:", len(de))

    (DATA / "cards.json").write_text(json.dumps({"mtg": mtg, "de_names": de, "date": time.strftime("%Y-%m-%d")}), encoding="utf-8")
    # Digimon getrennt in data/digimon.json: wird nicht mitgeliefert, die App lädt es beim Empfänger selbst
    digimon.save(digimon.fetch(S))
    print("Digimon:", len(digimon.load()["cards"]))


def prints():
    """Alle Papierdrucke mit Set, Nummer und Cardmarket-Produkt, passend für edition.save (data/prints.json)."""
    rows, sets = [], {}
    for c in stream_jsonl_gz(bulk_uri("default_cards")):
        if card_row(c):
            rows.append(edition.row(c)); sets[c["set"]] = c["set_name"]
    print("Drucke:", len(rows))
    return rows, sets


def oracle_id(c):
    return c.get("oracle_id") or (c.get("card_faces") or [{}])[0].get("oracle_id")


def card_row(c):
    """Eintrag für cards.json; None für Spielsteine, reine Online-Karten und Karten ohne Bild."""
    uris = c.get("image_uris") or (c.get("card_faces") or [{}])[0].get("image_uris")
    if c.get("layout") in SKIP_LAYOUTS or "paper" not in c.get("games", []) or not uris:
        return None
    return {"id": "mtg:" + c["id"], "game": "mtg", "oracle_id": oracle_id(c), "name": c["name"].split(" // ")[0],
            "set": c["set"], "img": uris["normal"], **mtg_extras(c)}


def faces(c, key):
    return "\n—\n".join(str(f.get(key) or "").strip() for f in c.get("card_faces") or [c]).strip("—\n ")


def detail_row(c):
    """Eintrag für details.json. legal: ein Buchstabe je Format aus FORMATS (L erlaubt, n nicht dabei, b verboten, r nur einmal)."""
    f0 = (c.get("card_faces") or [c])[0]
    pt = f"{f0['power']}/{f0['toughness']}" if f0.get("power") is not None else (f"Loyalität {f0['loyalty']}" if f0.get("loyalty") else "")
    codes = {"legal": "L", "banned": "b", "restricted": "r"}
    return {"mana": c.get("mana_cost") or f0.get("mana_cost") or "", "type": c.get("type_line", ""), "text": faces(c, "oracle_text"), "pt": pt,
            "cmc": int(c.get("cmc") or 0), "ci": "".join(c.get("color_identity") or []),
            "legal": "".join(codes.get(c.get("legalities", {}).get(f), "n") for f in FORMATS)}


def add_german(x, c):
    """Deutschen Kartentext ergänzen, wenn dieser Druck einen hat."""
    if text := faces(c, "printed_text"):
        x["de_type"] = c.get("printed_type_line") or (c.get("card_faces") or [{}])[0].get("printed_type_line") or ""
        x["de_text"] = text


def mtg_extras(c):
    """Kartenfarben und Rang des Drucks: 0 = normaler Druck, höher = Promo, Vollbild, Showcase …"""
    face = (c.get("card_faces") or [{}])[0]
    special = (4 * bool(c.get("promo")) + 3 * bool(c.get("full_art")) + 3 * bool(c.get("textless"))
               + 2 * (c.get("border_color") in ("borderless", "gold", "silver"))
               + 2 * bool(set(c.get("frame_effects") or []) & {"showcase", "extendedart", "inverted", "etched"})
               + 5 * (c.get("set_type") in ("funny", "memorabilia", "promo", "token", "minigame")))
    return {"colors": c.get("colors") if c.get("colors") is not None else face.get("colors", []),
            "rank": special, "released": c.get("released_at", "")}


def details():
    """Magic-Kartentexte für die Großansicht -> data/details.json (Oracle-Text EN + deutscher Kartentext; Digimon: digimon.py)."""
    mtg, name_of = {}, {}
    for c in stream_jsonl_gz(bulk_uri("oracle_cards")):
        if c.get("layout") in SKIP_LAYOUTS:
            continue
        name = c["name"].split(" // ")[0]
        mtg.setdefault(name, detail_row(c))
        name_of[oracle_id(c)] = name
    print("MTG-Texte:", len(mtg))
    n_de = 0
    for c in stream_jsonl_gz(bulk_uri("all_cards")):
        if c.get("lang") != "de":
            continue
        name = name_of.get(oracle_id(c))
        if name and "de_text" not in mtg[name]:
            add_german(mtg[name], c)
            n_de += "de_text" in mtg[name]
    print("deutsche Texte:", n_de)
    (DATA / "details.json").write_text(json.dumps({"mtg": mtg}, ensure_ascii=False), encoding="utf-8")


def fetch(card):
    out = IMG / (card["id"].replace(":", "_") + ".jpg")
    if out.exists():
        return True
    for attempt in range(3):
        try:
            r = S.get(card["img"], timeout=30)
            if r.status_code == 200:
                out.write_bytes(r.content)
                return True
            if r.status_code == 404:
                return False
        except requests.RequestException:
            pass
        time.sleep(1 + attempt)
    return False


def images(sets):
    IMG.mkdir(parents=True, exist_ok=True)
    data = json.loads((DATA / "cards.json").read_text(encoding="utf-8"))
    cards = data["mtg"] + digimon.ensure()["cards"]
    if sets != "all":
        wanted = set(sets.lower().split(","))
        cards = [c for c in cards if c["set"].lower() in wanted]
    print("Lade", len(cards), "Bilder ...")
    ok = 0
    # Bilder kommen vom CDN (nicht API) – 8 parallele Verbindungen sind noch höflich
    with ThreadPoolExecutor(8) as ex:
        for i, r in enumerate(ex.map(fetch, cards), 1):
            ok += r
            if i % 500 == 0:
                print(i, "/", len(cards), flush=True)
    print("fertig:", ok, "von", len(cards))


if __name__ == "__main__":
    {"meta": lambda: meta(), "details": lambda: details(), "prints": lambda: edition.save(*prints()), "images": lambda: images(sys.argv[2] if len(sys.argv) > 2 else "all")}[sys.argv[1]]()
