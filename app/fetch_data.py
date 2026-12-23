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

DATA = Path(__file__).resolve().parent.parent / "data"
IMG = DATA / "img"
S = requests.Session()
S.headers.update({"User-Agent": "KartenscannerPhase0/0.1", "Accept": "application/json;q=0.9,*/*;q=0.8"})
SKIP_LAYOUTS = {"token", "double_faced_token", "emblem", "art_series", "vanguard", "scheme", "planar"}


def bulk_uri(kind):
    for d in S.get("https://api.scryfall.com/bulk-data", timeout=30).json()["data"]:
        if d["type"] == kind:
            return d["jsonl_download_uri"]
    raise RuntimeError(kind)


def stream_jsonl_gz(url):
    with S.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        r.raw.decode_content = False
        for line in io.TextIOWrapper(gzip.GzipFile(fileobj=r.raw), encoding="utf-8"):
            if line.strip():
                yield json.loads(line)


def meta():
    DATA.mkdir(exist_ok=True)
    mtg = []
    for c in stream_jsonl_gz(bulk_uri("unique_artwork")):
        if c.get("layout") in SKIP_LAYOUTS or "paper" not in c.get("games", []):
            continue
        uris = c.get("image_uris") or (c.get("card_faces") or [{}])[0].get("image_uris")
        if not uris:
            continue
        mtg.append({"id": "mtg:" + c["id"], "game": "mtg", "oracle_id": c.get("oracle_id") or c["card_faces"][0].get("oracle_id"),
                    "name": c["name"].split(" // ")[0], "set": c["set"], "img": uris["normal"], **mtg_extras(c)})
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

    (DATA / "cards.json").write_text(json.dumps({"mtg": mtg, "de_names": de}), encoding="utf-8")
    # Digimon getrennt in data/digimon.json: wird nicht mitgeliefert, die App lädt es beim Empfänger selbst
    digimon.save(digimon.fetch(S))
    print("Digimon:", len(digimon.load()["cards"]))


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
    def faces(c, *keys):
        fs = c.get("card_faces") or [c]
        return "\n—\n".join(" ".join(str(f.get(k) or "") for k in keys).strip() for f in fs).strip("—\n ")
    mtg, name_of = {}, {}
    for c in stream_jsonl_gz(bulk_uri("oracle_cards")):
        if c.get("layout") in SKIP_LAYOUTS:
            continue
        name = c["name"].split(" // ")[0]
        f0 = (c.get("card_faces") or [c])[0]
        pt = f"{f0['power']}/{f0['toughness']}" if f0.get("power") is not None else (f"Loyalität {f0['loyalty']}" if f0.get("loyalty") else "")
        mtg.setdefault(name, {"mana": c.get("mana_cost") or f0.get("mana_cost") or "", "type": c.get("type_line", ""),
                              "text": faces(c, "oracle_text"), "pt": pt})
        name_of[c.get("oracle_id") or f0.get("oracle_id")] = name
    print("MTG-Texte:", len(mtg))
    n_de = 0
    for c in stream_jsonl_gz(bulk_uri("all_cards")):
        if c.get("lang") != "de":
            continue
        name = name_of.get(c.get("oracle_id") or (c.get("card_faces") or [{}])[0].get("oracle_id"))
        if name and "de_text" not in mtg[name]:
            text = faces(c, "printed_text")
            if text:
                mtg[name]["de_type"] = (c.get("printed_type_line") or (c.get("card_faces") or [{}])[0].get("printed_type_line") or "")
                mtg[name]["de_text"] = text
                n_de += 1
    print("deutsche Texte:", n_de)
    (DATA / "details.json").write_text(json.dumps({"mtg": mtg}, ensure_ascii=False), encoding="utf-8")


def extras():
    """Ergänzt eine vorhandene cards.json um Farben und Druck-Rang (Magic), ohne alle Sprachen neu zu laden."""
    data = json.loads((DATA / "cards.json").read_text(encoding="utf-8"))
    by_id = {}
    for c in stream_jsonl_gz(bulk_uri("unique_artwork")):
        by_id["mtg:" + c["id"]] = mtg_extras(c)
    for m in data["mtg"]:
        m.update(by_id.get(m["id"], {"colors": [], "rank": 9, "released": ""}))
    (DATA / "cards.json").write_text(json.dumps(data), encoding="utf-8")
    print("ergänzt:", sum(1 for m in data["mtg"] if m["id"] in by_id), "MTG")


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
    {"meta": lambda: meta(), "extras": lambda: extras(), "details": lambda: details(), "images": lambda: images(sys.argv[2] if len(sys.argv) > 2 else "all")}[sys.argv[1]]()
