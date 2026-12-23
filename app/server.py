"""Ein Prozess, zwei Eingänge: http://127.0.0.1:8765 fürs App-Fenster, https://<LAN-IP>:8443 fürs Handy."""
import asyncio, datetime, hashlib, ipaddress, json, os, secrets, socket, threading, time
from io import BytesIO
from pathlib import Path
from typing import Literal
import cv2
import numpy as np
import qrcode, qrcode.image.svg
import requests
import uvicorn
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import db
import digimon
import lang
import prices
from catalog import Catalog
from lang import t
from version import VERSION
from recognize import CARD_W, CARD_H, extract_card, find_card, is_card, recognize_scan, warp

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data"
DESK_PORT = int(os.environ.get("KS_DESK_PORT", 8765))    # andere Ports nur zum Testen neben der laufenden App
PHONE_PORT = int(os.environ.get("KS_PHONE_PORT", 8443))
_tok = DATA / "token.txt"  # bleibt über Neustarts gleich, damit das Handy nicht neu koppeln muss
if not _tok.exists():
    _tok.write_text(secrets.token_urlsafe(12))
TOKEN = _tok.read_text().strip()
PHONE_PATHS = ("/scan", "/api/recognize", "/api/calibrate", "/api/ping", "/static/", "/manifest.webmanifest")
phone_seen = 0.0  # Zeitpunkt des letzten Lebenszeichens vom Handy

cat = Catalog()
rec = None  # Erkennung lädt im Hintergrund (einige Sekunden)
app = FastAPI()
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


def token_ok(t):
    return secrets.compare_digest(t.encode(), TOKEN.encode())  # als Bytes: mit Umlauten im Text stürzt der Vergleich ab


def own_host(request):
    """Nur Aufrufe über localhost oder eine IP. Ein Domainname heißt: eine fremde Webseite hat ihn auf diesen PC umgebogen (DNS-Rebinding)."""
    try:
        name = request.url.hostname or ""
        return name == "localhost" or bool(ipaddress.ip_address(name))
    except ValueError:
        return False


@app.middleware("http")
async def local_only(request: Request, call_next):
    origin = request.headers.get("origin")  # schickt der Browser mit, wenn eine Webseite etwas ändern will
    if not own_host(request) or (origin and origin.split("://")[-1] != request.headers.get("host")):
        return PlainTextResponse("Fremde Webseite", 403)
    # Alles außer der Handy-Scanseite ist nur vom PC selbst erreichbar
    if request.client.host not in ("127.0.0.1", "::1") and not request.url.path.startswith(PHONE_PATHS):
        return PlainTextResponse("Nur am PC", 403)
    r = await call_next(request)
    r.headers["X-Frame-Options"] = "DENY"  # sonst könnte eine fremde Webseite die App unsichtbar einbetten und Klicks umlenken
    return r


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.168.0.1", 1))  # sendet nichts, bestimmt nur die Route
        return s.getsockname()[0]
    except OSError:  # kein Netzwerk: App läuft trotzdem, nur das Handy kann sich nicht verbinden
        return "127.0.0.1"
    finally:
        s.close()


def ensure_cert(ip):
    """Selbstsigniertes Zertifikat für die LAN-IP – iOS gibt die Kamera nur über HTTPS frei."""
    crt, key = DATA / f"cert_{ip}.pem", DATA / f"key_{ip}.pem"
    if crt.exists() and key.exists():
        return crt, key
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    k = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Kartenscanner")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=825))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip)), x509.DNSName("localhost")]), False)
            .sign(k, hashes.SHA256()))
    crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return crt, key


def card_view(game, key):
    if game == "dcg":
        c = cat.dcg.get(key) or {"name": key, "img": None, "number": key, "colors": []}
        return {"key": key, "name": c["name"], "number": key, "img": c["img"], "colors": c["colors"], "price": prices.get(game, key)}
    c = cat.mtg_card(key) or {"name": key, "de": None, "img": None, "colors": []}
    return {"key": key, "name": key, "de": c["de"], "img": c["img"], "colors": c["colors"], "price": prices.get(game, key)}


# ---------- Seiten & Bilder ----------
@app.get("/")
def index():
    # React-Oberfläche, gebaut mit `npm run build` in app/web
    html = (ROOT / "static" / "dist" / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(in_lang(html), headers={"Cache-Control": "no-cache"})


@app.get("/scan")
def phone_page(token: str = Query("", alias="t")):
    if not token_ok(token):
        raise HTTPException(403, t("QR-Code am PC neu scannen", "Scan the QR code on the PC again"))
    # nie zwischenspeichern: sonst zeigt das iPhone (v. a. als Home-Bildschirm-App) nach einem Update die alte Seite
    return HTMLResponse(in_lang(_html).replace("__PAGE_V__", page_v()), headers={"Cache-Control": "no-store"})


# Handyseite mit eingebauter Version: die Seite fragt per Ping nach und lädt sich nach einem Update selbst neu.
# Alte Seiten ohne Version bekommen 403 und zeigen dann „QR-Code am PC neu scannen“ (iOS-Home-App lädt sonst nie neu).
_html = (ROOT / "static" / "scan.html").read_text(encoding="utf-8")
_html_v = hashlib.sha1(_html.encode()).hexdigest()[:8]


def page_v():
    return f"{_html_v}-{lang.current()}"  # mit Sprache: nach dem Umschalten am PC lädt sich die Handyseite neu


def in_lang(html):
    return html.replace('<html lang="de">', f'<html lang="{lang.current()}">', 1)


def phone_auth(x_token, x_page=None):
    if not token_ok(x_token) or (x_page is not None and x_page != page_v()):
        raise HTTPException(403)


@app.get("/manifest.webmanifest")
def manifest():
    # Kein start_url: iOS nimmt dann die aktuelle Adresse samt Token, die App startet ohne neuen QR-Scan
    return JSONResponse({"name": "Kartenscanner", "short_name": "Scanner", "display": "standalone", "orientation": "portrait",
                         "background_color": "#161A35", "theme_color": "#161A35",
                         "icons": [{"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png"}]})


_img_lock = threading.Lock()
_img_last = 0.0


def _polite(url):
    """DigimonCard.io erlaubt 15 Anfragen pro 10 s: Bilder von dort nacheinander mit 0,7 s Abstand laden."""
    global _img_last
    if "digimoncard.io" not in url:
        return
    with _img_lock:
        time.sleep(max(0.0, _img_last + 0.7 - time.time()))
        _img_last = time.time()


@app.get("/img/{cid}.jpg")
def image(cid: str):
    f = DATA / "img" / (cid.replace(":", "_") + ".jpg")
    if f.parent != DATA / "img":
        raise HTTPException(404)
    if not f.is_file():
        # Nur Adressen aus dem Katalog laden (keine beliebigen URLs); ohne Internet bleibt das Bild einfach leer
        url = cat.img_url.get(cid)
        if not url:
            raise HTTPException(404)
        _polite(url)
        try:
            r = requests.get(url, timeout=15, headers={"User-Agent": f"Kartenscanner/{VERSION}"})
            r.raise_for_status()
        except requests.RequestException:
            raise HTTPException(404)
        f.parent.mkdir(exist_ok=True)
        tmp = f.with_suffix(".part"); tmp.write_bytes(r.content); tmp.replace(f)
    return FileResponse(f, headers={"Cache-Control": "max-age=604800"})


# ---------- Decks ----------
class DeckImport(BaseModel):
    text: str
    name: str = ""
    game: str | None = None


@app.get("/api/decks")
def decks(game: str):
    with db.conn() as c:
        have = db.owned(c, game)
        out = []
        for d in c.execute("SELECT * FROM decks WHERE game=? ORDER BY created DESC", (game,)):
            rows = c.execute("SELECT key, SUM(qty) q FROM deck_cards WHERE deck_id=? GROUP BY key ORDER BY MIN(pos)", (d["id"],)).fetchall()
            total = sum(r["q"] for r in rows)
            got = sum(min(r["q"], have.get(r["key"], 0)) for r in rows)
            views = [card_view(game, r["key"]) for r in rows]
            # Pixelkarte für die Deck-Kachel: ein Pixel pro Karte, in Kartenfarbe, besessene an
            pixels = [{"colors": v["colors"], "on": i < have.get(r["key"], 0)} for r, v in zip(rows, views) for i in range(r["q"])]
            # Wert: ganzes Deck und die fehlenden Karten, je zum „ab“-Preis
            value = sum(r["q"] * (v["price"] or 0) for r, v in zip(rows, views))
            missing_value = sum(max(0, r["q"] - have.get(r["key"], 0)) * (v["price"] or 0) for r, v in zip(rows, views))
            out.append({"id": d["id"], "name": d["name"], "kind": d["kind"], "total": total, "owned": got,
                        "value": round(value, 2), "missing_value": round(missing_value, 2),
                        "covers": [v["img"] for v in views[:3]], "pixels": pixels})
    return out


@app.post("/api/decks/import")
def deck_import(body: DeckImport):
    if len(body.text) > 200_000:
        raise HTTPException(413)
    game, entries, unknown = cat.parse(body.text, body.game)
    if not entries:
        raise HTTPException(400, t("Keine Karten erkannt. Bitte die Liste als Text exportieren (z. B. „4 Lightning Bolt“).", "No cards recognized. Please export the list as text (e.g. “4 Lightning Bolt”)."))
    with db.conn() as c:
        did = db.save_deck(c, game, body.name.strip()[:80] or t("Neues Deck", "New deck"), entries)
    return {"id": did, "game": game, "cards": len(entries), "unknown": unknown[:50]}


@app.get("/api/decks/{did}")
def deck(did: int):
    with db.conn() as c:
        d = c.execute("SELECT * FROM decks WHERE id=?", (did,)).fetchone()
        if not d:
            raise HTTPException(404)
        have = db.owned(c, d["game"])
        cards = []
        for r in c.execute("SELECT key, section, SUM(qty) q FROM deck_cards WHERE deck_id=? GROUP BY key, section ORDER BY MIN(pos)", (did,)):
            cards.append({**card_view(d["game"], r["key"]), "section": r["section"], "need": r["q"], "have": have.get(r["key"], 0)})
    return {"id": did, "name": d["name"], "game": d["game"], "kind": d["kind"], "cards": cards}


@app.delete("/api/decks/{did}")
def deck_delete(did: int):
    with db.conn() as c:
        c.execute("DELETE FROM decks WHERE id=?", (did,))
    return {"ok": True}


@app.get("/api/decks/{did}/missing")
def deck_missing(did: int):
    """Klartext zum Einfügen bei Cardmarket (Wants-Liste anlegen → als Text hinzufügen)."""
    d = deck(did)
    need = {}
    for c in d["cards"]:  # Haupt- und Sideboard zusammen, Besitz nur einmal anrechnen
        need.setdefault(c["key"], [c, 0])[1] += c["need"]
    lines, cost = [], 0.0
    for c, q in need.values():
        miss = q - c["have"]
        if miss > 0:
            cost += miss * (c["price"] or 0)
            # shortcut: Format „4 Name“ bzw. „4 Name (BT1-010)“ – mit echter Cardmarket-Wants-Liste gegenprüfen
            lines.append(f"{miss} {c['name']}" + (f" ({c['number']})" if d["game"] == "dcg" else ""))
    return {"text": "\n".join(lines), "cards": len(lines), "total": sum(int(l.split(" ", 1)[0]) for l in lines), "cost": round(cost, 2)}


def _deck_counts(c, did):
    return {r["key"]: r["q"] for r in c.execute("SELECT key, SUM(qty) q FROM deck_cards WHERE deck_id=? GROUP BY key", (did,))}


@app.get("/api/compare/{target}/{base}")
def compare(target: int, base: int):
    """Vom Deck `base` (was du hast) zum Deck `target` (so soll es werden): rein, raus, bleibt."""
    with db.conn() as c:
        want = c.execute("SELECT * FROM decks WHERE id=?", (target,)).fetchone()
        b = c.execute("SELECT * FROM decks WHERE id=?", (base,)).fetchone()
        if not want or not b or want["game"] != b["game"] or target == base:
            raise HTTPException(400, t("Bitte zwei verschiedene Decks desselben Spiels wählen", "Please choose two different decks of the same game"))
        tq, bq, have = _deck_counts(c, target), _deck_counts(c, base), db.owned(c, want["game"])
        order = [r["key"] for r in c.execute("SELECT key FROM deck_cards WHERE deck_id=? GROUP BY key ORDER BY MIN(pos)", (target,))]
    game = want["game"]
    add, remove, keep, lines = [], [], 0, []
    for k in order:
        n = tq[k] - bq.get(k, 0)
        keep += min(tq[k], bq.get(k, 0))
        if n > 0:
            # Die Karten im Basisdeck stecken schon dort -> nur der Rest der Sammlung ist frei
            free = max(0, have.get(k, 0) - bq.get(k, 0))
            item = {**card_view(game, k), "need": n, "have": min(n, free)}
            add.append(item)
            if n > item["have"]:
                lines.append(f"{n - item['have']} {item['name']}" + (f" ({item['number']})" if game == "dcg" else ""))
    for k, q in bq.items():
        n = q - tq.get(k, 0)
        if n > 0:
            remove.append({**card_view(game, k), "need": n})
    return {"target": {"id": target, "name": want["name"]}, "base": {"id": base, "name": b["name"]}, "game": game,
            "add": add, "remove": remove, "keep": keep, "text": "\n".join(lines),
            "buy_total": sum(i["need"] - i["have"] for i in add),
            "buy_cost": round(sum((i["need"] - i["have"]) * (i["price"] or 0) for i in add), 2)}


# ---------- Sammlung ----------
class CollectionChange(BaseModel):
    game: str
    key: str
    lang: str = "EN"
    delta: int


@app.get("/api/collection")
def collection(game: str, q: str = ""):
    with db.conn() as c:
        rows = c.execute("SELECT key, lang, qty FROM collection WHERE game=? AND qty>0 ORDER BY key", (game,)).fetchall()
    items = {}
    for r in rows:
        it = items.setdefault(r["key"], {**card_view(game, r["key"]), "langs": {}})
        it["langs"][r["lang"]] = r["qty"]
    qf = q.casefold().strip()
    res = [i for i in items.values() if not qf or qf in i["name"].casefold() or qf in (i.get("de") or "").casefold() or qf in i["key"].casefold()]
    return {"items": res, "total": sum(sum(i["langs"].values()) for i in res),
            "value": round(sum(sum(i["langs"].values()) * (i["price"] or 0) for i in res), 2), "prices_date": prices.date()}


@app.post("/api/collection")
def collection_change(ch: CollectionChange):
    if ch.game not in ("mtg", "dcg") or ch.lang not in ("DE", "EN") or abs(ch.delta) > 99:
        raise HTTPException(400)
    with db.conn() as c:
        db.add_to_collection(c, ch.game, ch.key, ch.lang, ch.delta)
    return {"ok": True}


_details = None


def details_store():
    """Kartentexte (data/details.json) – erst beim ersten Aufruf laden, die Datei ist groß."""
    global _details
    if _details is None:
        f = DATA / "details.json"
        _details = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"mtg": {}}
        _details["dcg"] = (digimon.load() or {}).get("details", {})
    return _details


@app.get("/api/card")
def card_detail(game: str, key: str):
    """Großansicht: Bild, Texte, Werte und Bestand pro Sprache. key als Parameter, weil Kartennamen „/“ enthalten können."""
    if game not in ("mtg", "dcg"):
        raise HTTPException(404)
    with db.conn() as c:
        langs = {r["lang"]: r["qty"] for r in c.execute("SELECT lang, qty FROM collection WHERE game=? AND key=? AND qty>0", (game, key))}
    return {**card_view(game, key), "game": game, "details": details_store()[game].get(key, {}), "langs": langs}


@app.get("/api/search")
def search(game: str, q: str):
    """Karten zum manuellen Hinzufügen finden."""
    qf = q.casefold().strip()
    if len(qf) < 2:
        return []
    if game == "dcg":
        hits = [k for k, v in cat.dcg.items() if qf in k.casefold() or qf in v["name"].casefold()]
    else:
        hits = [n for n in cat.mtg if qf in n.casefold() or qf in (cat.de_of.get(n) or "").casefold()]
    return [card_view(game, k) for k in sorted(hits, key=len)[:24]]


# ---------- Scan-Sitzung ----------
@app.get("/api/status")
def status():
    return {"ready": rec is not None, "phone": time.time() - phone_seen < 30, "version": VERSION}


@app.get("/api/scan/info")
def scan_info():
    # &v=: neue Adresse je Version, sonst nimmt Safari eine alte, früher ohne Cache-Header gelieferte Seite aus dem Speicher
    url = f"https://{lan_ip()}:{PHONE_PORT}/scan?t={TOKEN}&v={page_v()}"
    svg = BytesIO()
    qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=1).save(svg)
    return {"url": url, "qr": svg.getvalue().decode(), "ready": rec is not None,
            "phone": time.time() - phone_seen < 30}  # Handy gilt als verbunden, wenn es sich in den letzten 30 s gemeldet hat


def _save_calib(body, out):
    """Kamerabild vom Einrichten aufheben (nur die letzten 20), damit Fehler beim Ausrichten nachvollziehbar sind."""
    d = DATA / "scans" / "calib"; d.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    (d / f"{stamp}.jpg").write_bytes(body); (d / f"{stamp}.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    for old in sorted(d.glob("*.jpg"))[:-20]:
        old.unlink(); old.with_suffix(".json").unlink(missing_ok=True)


@app.post("/api/calibrate")
async def calibrate(request: Request, x_token: str = Header(""), x_page: str = Header("")):
    """Automatisch einrichten: im ganzen Kamerabild die Karte suchen und die Ecken in Kartenreihenfolge zurückgeben.
    Die Ausrichtung (welche Ecke oben links ist) entscheidet die Erkennung: von den Drehungen mit Hochformat gewinnt die bessere."""
    phone_auth(x_token, x_page)
    if rec is None:
        raise HTTPException(503, t("Erkennung lädt noch", "Recognition is still loading"))
    body = await request.body()
    if len(body) > 8_000_000:
        raise HTTPException(413)
    img = cv2.imdecode(np.frombuffer(body, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, t("kein Bild", "not an image"))
    q = find_card(img, min_area=.02, max_area=.9)
    if q is None:
        _save_calib(body, {"found": False})
        return {"found": False}
    h, w = img.shape[:2]
    best = None
    for k in range(4):
        order = np.roll(q, -k, axis=0)
        upright = np.linalg.norm(order[1] - order[0]) <= np.linalg.norm(order[3] - order[0])  # Oberkante kürzer als Seite
        r = await asyncio.to_thread(rec.recognize, warp(img, order, (CARD_W, CARD_H)))
        # Texterkennung bestätigt > Hochformat > Bildvergleich. Der gefundene Rahmen kann falsch sein (Bildfeld, Fach),
        # deshalb wird jede Drehung probiert, statt nur der Form des Rahmens zu glauben.
        rank = (r["source"] != "bild", upright, r["art_score"])
        if best is None or rank > best[0]:
            best = (rank, order, r)
    _, order, r = best
    # Füllgrad über die knappere Achse: hochkant im Hochformat-Bild begrenzt sonst die Höhe, und der Zoom schneidet die Karte ab
    fill = max(float(np.ptp(order[:, 0])) / w, float(np.ptp(order[:, 1])) / h)
    out = {"found": True, "quad": [[float(x) / w, float(y) / h] for x, y in order], "fill": fill, "card": r.get("number") or r.get("name")}
    _save_calib(body, out)
    return out


@app.post("/api/ping")
def ping(x_token: str = Header("")):
    global phone_seen
    phone_auth(x_token)
    phone_seen = time.time()
    return {"ok": True, "v": page_v()}


@app.get("/api/scan/session")
def scan_session():
    with db.conn() as c:
        rows = c.execute("SELECT * FROM scans ORDER BY id DESC").fetchall()
    return [{"id": r["id"], "time": r["time"], "game": r["game"], "lang": r["lang"], "unsure": bool(r["unsure"]),
             "alts": [{**card_view(g, k), "game": g} for g, k in json.loads(r["alts"] or "[]")] if r["unsure"] else [],
             **card_view(r["game"], r["key"])} for r in rows]


class ScanFix(BaseModel):
    game: str
    key: str


@app.post("/api/scan/{sid}/correct")
async def scan_correct(sid: int, fix: ScanFix):
    """Scan korrigieren und das Foto als Vorbild für die richtige Karte lernen."""
    if fix.game not in ("mtg", "dcg") or (fix.game == "dcg" and fix.key not in cat.dcg) or (fix.game == "mtg" and fix.key not in cat.mtg):
        raise HTTPException(400, t("Unbekannte Karte", "Unknown card"))
    with db.conn() as c:
        row = c.execute("SELECT * FROM scans WHERE id=?", (sid,)).fetchone()
        if not row:
            raise HTTPException(404)
        lang = row["lang"] if fix.game == "mtg" and row["lang"] in ("DE", "EN") else "EN"
        c.execute("UPDATE scans SET game=?, key=?, lang=?, unsure=0 WHERE id=?", (fix.game, fix.key, lang, sid))
    learned = False
    if rec is not None and row["stamp"] and (DATA / "scans" / f"{row['stamp']}.jpg").exists():
        meta = json.loads((DATA / "scans" / f"{row['stamp']}.json").read_text(encoding="utf-8"))
        quad = [float(n) for n in meta.get("quad", "").split(",")] if meta.get("quad") else None
        card = extract_card(cv2.imread(str(DATA / "scans" / f"{row['stamp']}.jpg")), quad)
        learned = await asyncio.to_thread(rec.learn, card, fix.game, fix.key)
        meta["corrected"] = {"game": fix.game, "key": fix.key}  # für den Prüfstand: die richtige Antwort
        (DATA / "scans" / f"{row['stamp']}.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "learned": learned}


@app.delete("/api/scan/{sid}")
def scan_delete(sid: int):
    with db.conn() as c:
        c.execute("DELETE FROM scans WHERE id=?", (sid,))
    return {"ok": True}


class ScanCommit(BaseModel):
    deck: str | None = None  # gesetzt: zusätzlich ein Deck aus den gescannten Karten anlegen
    game: str = "mtg"


@app.post("/api/scan/commit")
def scan_commit(body: ScanCommit | None = None):
    body = body or ScanCommit()
    with db.conn() as c:
        # Deck-Modus: nur Karten des gewählten Spiels; andere bleiben in der Sitzung liegen
        q = "SELECT id, game, key, lang FROM scans" + (" WHERE game=?" if body.deck else "")
        rows = c.execute(q, (body.game,) if body.deck else ()).fetchall()
        if not rows:
            raise HTTPException(400, t("Noch keine Karten gescannt", "No cards scanned yet"))
        for r in rows:
            db.add_to_collection(c, r["game"], r["key"], r["lang"] if r["lang"] in ("DE", "EN") else "EN", 1)
        deck_id = None
        if body.deck:
            counts = {}
            for r in rows:
                counts[r["key"]] = counts.get(r["key"], 0) + 1
            deck_id = db.save_deck(c, body.game, body.deck.strip()[:80] or t("Gescanntes Deck", "Scanned deck"),
                                   [(n, k, "main") for k, n in counts.items()], kind="built")
        c.executemany("DELETE FROM scans WHERE id=?", [(r["id"],) for r in rows])
    return {"added": len(rows), "deck_id": deck_id}


DUP_WINDOW = 1.5  # Sekunden; im Testlauf lagen zwischen zwei Karten ≥ 2 s, Doppelauslöser bei ~1 s


@app.post("/api/recognize")
async def api_recognize(request: Request, x_token: str = Header(""), x_quad: str = Header(""), x_page: str = Header("")):
    phone_auth(x_token, x_page)
    global phone_seen
    phone_seen = time.time()
    if rec is None:
        raise HTTPException(503, t("Erkennung lädt noch", "Recognition is still loading"))
    body = await request.body()
    if len(body) > 8_000_000:
        raise HTTPException(413)
    img = cv2.imdecode(np.frombuffer(body, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, t("kein Bild", "not an image"))
    try:
        quad = [float(n) for n in x_quad.split(",")] if x_quad else []
    except ValueError:
        raise HTTPException(400, "X-Quad ungültig")
    if len(quad) == 8 and not all(0 <= n <= max(img.shape) * 1.1 for n in quad):
        quad = []  # Ecken außerhalb des Bildes: ignorieren, Karte selbst suchen
    r, card = await asyncio.to_thread(recognize_scan, rec, img, quad or None)
    r["card"] = is_card(r)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    r["unsure"] = r["source"] == "bild"  # nur Bildvergleich, keine Texterkennung bestätigt
    if r["card"]:
        key = r["number"] if r["game"] == "dcg" else r["name"]
        with db.conn() as c:
            last = c.execute("SELECT id, time, game, key FROM scans ORDER BY id DESC LIMIT 1").fetchone()
            # Karte rutscht noch ins Fach -> Handy löst zweimal kurz hintereinander aus; ein echtes zweites Exemplar braucht länger
            r["dup"] = bool(last and (last["game"], last["key"]) == (r["game"], key) and time.time() - last["time"] < DUP_WINDOW)
            r["scan_id"] = last["id"] if r["dup"] else c.execute(
                "INSERT INTO scans (time, game, key, lang, stamp, unsure, alts) VALUES (?,?,?,?,?,?,?)",
                (time.time(), r["game"], key, r["lang"], stamp, int(r["unsure"]), json.dumps(r["alt_keys"]))).lastrowid
        # Sicher über Nummer/Titel erkannt, aber Bildvergleich schwach (Sonderdruck, Hülle, Licht): Foto als Vorbild lernen
        if r["source"] in ("ocr-nummer", "ocr-name", "bild+ocr") and r["art_score"] < .8:
            r["learned"] = await asyncio.to_thread(rec.learn, card, r["game"], key)
    (DATA / "scans").mkdir(exist_ok=True)
    cv2.imwrite(str(DATA / "scans" / f"{stamp}.jpg"), img)  # Rohbilder zum Nachjustieren der Erkennung
    # Ecken mitspeichern, damit sich ein Fehlscan später genau so nachstellen lässt
    (DATA / "scans" / f"{stamp}.json").write_text(json.dumps({**r, "quad": x_quad}, ensure_ascii=False), encoding="utf-8")
    return r


GAMES = ("mtg", "dcg")


def load_settings():
    s = lang.saved()
    # Neu installiert: nur Magic. Digimon schaltet man in den Einstellungen dazu, erst dann lädt die Digimon-Liste
    games = [g for g in s.get("games", ["mtg"]) if g in GAMES] or ["mtg"]
    return {"games": games, "lang": lang.current()}


class Settings(BaseModel):  # nur was mitkommt, wird geändert
    games: list[str] | None = None
    lang: Literal["de", "en"] | None = None


@app.get("/api/settings")
def get_settings():
    return {**load_settings(), "version": VERSION, "digimon": digimon_state}


# Digimon-Liste: nur laden, wenn Digimon eingeschaltet ist (siehe digimon.py). Zustand für die Oberfläche.
digimon_state = "aus"
_dcg_lock = threading.Lock()


def _use_dcg(data):
    global _details
    cat.set_dcg(data["cards"])
    if _details is not None:
        _details["dcg"] = data["details"]
    if rec is not None:
        rec.set_dcg(data["cards"])
        rec.set_games(load_settings()["games"])


def start_digimon():
    global digimon_state
    if "dcg" not in load_settings()["games"] or digimon_state in ("lädt", "bereit"):
        return
    digimon_state = "lädt"

    def run():
        global digimon_state
        try:
            data = digimon.ensure()
            with _dcg_lock:
                _use_dcg(data)
                digimon_state = "bereit"
        except Exception as e:  # ohne Internet: beim nächsten Start oder Einschalten erneut versuchen
            print("Digimon-Liste nicht geladen:", e, flush=True)
            digimon_state = "fehler"
    threading.Thread(target=run, daemon=True).start()


@app.post("/api/settings")
def set_settings(s: Settings):
    new = lang.saved()
    if s.lang:
        new["lang"] = s.lang
    if s.games is not None:
        new["games"] = [g for g in GAMES if g in s.games]
    games = new.get("games", ["mtg"])
    if not games:
        raise HTTPException(400, t("Mindestens ein Spiel auswählen", "Select at least one game"))
    lang.SETTINGS.write_text(json.dumps(new), encoding="utf-8")
    if rec is not None:
        rec.set_games(games)
    start_digimon()
    return get_settings()


def _load_recognizer():
    global rec
    from recognize import Recognizer
    r = Recognizer()
    with _dcg_lock:  # Digimon-Liste kann vorher oder nachher fertig werden
        if digimon_state == "bereit":
            r.set_dcg(digimon.load()["cards"])
        r.set_games(load_settings()["games"])
        rec = r  # erst nach der Einstellung freigeben, sonst erkennt der erste Scan noch alle Spiele


def _prune_scans(days=60):
    """Rohbilder der Scans nur 60 Tage behalten (je ~0,3 MB), sonst wächst der Ordner mit jeder Sammlung."""
    cut = time.time() - days * 86400
    try:  # beschriftete Scans gehören zum Prüfstand (bench.py) und bleiben
        keep = json.loads((DATA / "scans" / "labels.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        keep = {}
    for f in (DATA / "scans").glob("2*.*"):
        if f.stem not in keep and f.stat().st_mtime < cut:
            f.unlink(missing_ok=True)


def run_servers():
    """Startet beide Eingänge in einem Hintergrund-Thread; kehrt sofort zurück."""
    db.init()
    db.backup()
    _prune_scans()
    prices.start()
    start_digimon()
    threading.Thread(target=_load_recognizer, daemon=True).start()
    ip = lan_ip()
    crt, key = ensure_cert(ip)
    desk = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=DESK_PORT, log_level="warning"))
    phone = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=PHONE_PORT, ssl_certfile=str(crt), ssl_keyfile=str(key), log_level="warning"))
    for s in (desk, phone):
        s.install_signal_handlers = lambda: None  # läuft im Thread, nicht im Hauptthread
    async def both():
        await asyncio.gather(desk.serve(), phone.serve())
    thread = threading.Thread(target=lambda: asyncio.run(both()), daemon=True)
    thread.start()
    while not desk.started:
        if not thread.is_alive():
            raise RuntimeError(t(f"Server konnte nicht starten (Port {DESK_PORT} oder {PHONE_PORT} belegt?)", f"The server could not start (port {DESK_PORT} or {PHONE_PORT} in use?)"))
        time.sleep(0.05)
    return f"http://127.0.0.1:{DESK_PORT}/"
