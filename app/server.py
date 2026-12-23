"""Ein Prozess, zwei Eingänge: http://127.0.0.1:8765 fürs App-Fenster, https://<LAN-IP>:8443 fürs Handy."""
import asyncio, csv, datetime, functools, hashlib, ipaddress, json, os, re, secrets, socket, sqlite3, sys, threading, time, traceback
from io import BytesIO
from pathlib import Path
from typing import Literal
os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", "60000000")  # gegen Bilder, die klein aussehen und beim Öffnen Gigabytes belegen; muss vor cv2 stehen
import cv2
import numpy as np
import qrcode, qrcode.image.svg
import requests
import uvicorn
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from uvicorn.protocols.http.h11_impl import H11Protocol

import db
import decktools
import digimon
import edition
import lang
import prices
import safe
import transfer
import update
from catalog import Catalog
from lang import t
from version import VERSION
from recognize import CARD_W, CARD_H, extract_card, find_card, imread, is_card, read_learned, recognize_scan, warp, write_learned

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data"
DESK_PORT = int(os.environ.get("KS_DESK_PORT", 8765))    # andere Ports nur zum Testen neben der laufenden App
PHONE_PORT = int(os.environ.get("KS_PHONE_PORT", 8443))


def load_key(f):
    """Handy-Schlüssel; bleibt über Neustarts gleich, damit das Handy nicht neu koppeln muss. Ist die Datei leer oder kaputt, gibt es
    einen neuen: ein leerer Schlüssel würde jeden im WLAN hereinlassen."""
    try:
        key = f.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:  # neu, oder der Ordner kommt von einem anderen PC und die Datei gehört dort einem anderen Konto
        key = ""
    return key if re.fullmatch(r"[\w-]{16,100}", key, re.A) else new_key(f)


def new_key(f):
    f.unlink(missing_ok=True)
    f.write_text(key := secrets.token_urlsafe(12))
    safe.private(f)
    return key


TOKEN = load_key(DATA / "token.txt")
safe.private(DATA / "token.txt")
PHONE_PATHS = ("/scan", "/view", "/api/view", "/api/undo", "/api/edition", "/api/recognize", "/api/calibrate", "/api/ping", "/static/", "/manifest.webmanifest")
phone_seen = 0.0  # Zeitpunkt des letzten Lebenszeichens vom Handy

cat = Catalog()
edition.load()
rec = None  # Erkennung lädt im Hintergrund (einige Sekunden)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)  # die Hilfeseiten von FastAPI würden Skripte aus dem Internet laden
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


def token_ok(t):
    return bool(TOKEN) and secrets.compare_digest(t.encode(), TOKEN.encode())  # als Bytes: mit Umlauten im Text stürzt der Vergleich ab


MAX_BODY = 20_000_000  # größte Anfrage in Bytes; Kamerabilder sind auf 8 MB begrenzt, Importe auf 5 Mio. Zeichen
CSP = ("default-src 'self'; script-src 'self'{nonce}; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
HEADERS = {"X-Frame-Options": "DENY",  # sonst könnte eine fremde Webseite die App unsichtbar einbetten und Klicks umlenken
           "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",  # der Handy-Schlüssel steht in der Adresse
           "Cross-Origin-Resource-Policy": "same-origin", "Cross-Origin-Opener-Policy": "same-origin",
           "Content-Security-Policy": CSP.format(nonce="")}


def own_page(html):
    """Handyseite ausliefern: es läuft nur ihr eigenes Skript (Einmal-Kennung), eingeschleuster Code nicht."""
    n = secrets.token_urlsafe(16)
    return HTMLResponse(in_lang(html).replace("<script>", f'<script nonce="{n}">', 1),
                        headers={"Cache-Control": "no-store", "Content-Security-Policy": CSP.format(nonce=f" 'nonce-{n}'")})


class SizeLimit:
    """Zu große Anfragen abbrechen, bevor sie den Arbeitsspeicher füllen, auch wenn sie ihre Größe verschweigen."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        size = dict(scope["headers"]).get(b"content-length", b"0")
        if not size.isdigit() or int(size[:12]) > MAX_BODY:
            return await PlainTextResponse("Zu groß", 413)(scope, receive, send)
        got = 0

        async def limited():
            nonlocal got
            m = await receive()
            got += len(m.get("body", b""))
            if got > MAX_BODY:
                raise HTTPException(413)
            return m
        await self.app(scope, limited, send)


@app.exception_handler(OverflowError)
@app.exception_handler(RecursionError)
@app.exception_handler(csv.Error)
@app.exception_handler(UnicodeEncodeError)
async def bad_input(request, e):
    return JSONResponse({"detail": t("Damit kann die App nichts anfangen. Bitte die Datei oder Eingabe prüfen.", "The app cannot read this. Please check the file or input.")}, 400)


HOST = re.compile(r"(localhost|[\d.]+|\[[\da-f:.]+\])(:\d{1,5})?", re.I | re.A)


def own_host(request):
    """Nur Aufrufe über localhost oder eine IP. Ein Domainname heißt: eine fremde Webseite hat ihn auf diesen PC umgebogen (DNS-Rebinding).
    Gelesen wird die Kopfzeile selbst: request.url setzt bei unlesbaren Namen stillschweigend die eigene Adresse ein."""
    m = HOST.fullmatch(request.headers.get("host", ""))
    try:
        return bool(m) and (m[1].lower() == "localhost" or bool(ipaddress.ip_address(m[1].strip("[]"))))
    except ValueError:
        return False


@app.middleware("http")
async def local_only(request: Request, call_next):
    origin = request.headers.get("origin")  # schickt der Browser mit, wenn eine Webseite etwas ändern will
    if not own_host(request) or (origin and origin.split("://")[-1] != request.headers.get("host")):
        return PlainTextResponse("Fremde Webseite", 403)
    path = request.url.path
    # Eine fremde Seite darf auf die Seiten hier verlinken, aber nichts von hier einbinden, abfragen oder berechnen lassen
    if request.headers.get("sec-fetch-site") in ("cross-site", "same-site") and (request.headers.get("sec-fetch-mode") != "navigate" or path.startswith("/api/")):
        return PlainTextResponse("Fremde Webseite", 403)
    # Alles außer der Handy-Scanseite ist nur vom PC selbst erreichbar
    # (Kartenbilder für die Sammlung am Handy nur mit Schlüssel)
    if request.client.host not in ("127.0.0.1", "::1") and not path.startswith(PHONE_PATHS) \
            and not (path.startswith("/img/") and token_ok(request.query_params.get("t", ""))):
        return PlainTextResponse("Nur am PC", 403)
    # Schlüssel hier schon prüfen, bevor irgendetwas vom Inhalt gelesen wird
    if request.client.host not in ("127.0.0.1", "::1") and path.startswith("/api/") and not token_ok(request.headers.get("x-token", "")):
        return PlainTextResponse("Schlüssel fehlt", 403)
    r = await call_next(request)
    for k, v in HEADERS.items():
        r.headers.setdefault(k, v)
    return r


app.add_middleware(SizeLimit)  # zuletzt hinzugefügt = zuerst dran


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
    try:
        if crt.read_bytes() and key.read_bytes():
            safe.private(key)
            return crt, key
    except OSError:  # fehlt, oder gehört einem Konto auf einem anderen PC
        key.unlink(missing_ok=True)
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
    safe.private(key)
    return crt, key


def card_view(game, key):
    if game == "dcg":
        c = cat.dcg.get(key) or {"name": key, "img": None, "number": key, "colors": []}
        return {"key": key, "name": c["name"], "number": key, "img": c["img"], "colors": c["colors"], "price": prices.get(game, key)}
    c = cat.mtg_card(key) or {"name": key, "de": None, "img": None, "colors": []}
    return {"key": key, "name": key, "de": c["de"], "img": c["img"], "colors": c["colors"], "price": prices.get(game, key)}


def known(game, key):
    return key in (cat.dcg if game == "dcg" else cat.mtg if game == "mtg" else ())


def print_view(key, ed, foil):
    """Ein Druck für die Oberfläche: Setname, Nummer, Preis. ed leer = Edition offen."""
    p = edition.find(key, ed) if ed else None
    return {"ed": ed, "foil": bool(foil), "set": edition.set_name(p["set"]) if p else "", "nr": p["nr"] if p else "",
            "price": prices.of_print(key, p["cm"] if p else 0, foil)}


def worth(prints, key, n):
    """Wert von n Exemplaren: bekannte Drucke mit ihrem eigenen Preis, der Rest mit dem günstigsten."""
    known = prints.get(key, [])
    return sum(x["qty"] * (print_view(key, x["ed"], x["foil"])["price"] or 0) for x in known) + max(0, n - sum(x["qty"] for x in known)) * (prices.get("mtg", key) or 0)


def need_card(game, key):
    if not known(game, key):
        raise HTTPException(400, t("Unbekannte Karte", "Unknown card"))


def facts(game, key):
    """Kartentyp und Kosten für Filter und Auswertung."""
    x = details_store()[game].get(key, {})
    if game == "dcg":
        return {"type": x.get("type") or "", "cmc": x.get("cost")}
    return {"type": decktools.main_type(x), "cmc": decktools.cost(x) if x else None}


def pick_folder():
    """Ordner-Auswahl von Windows; main.py setzt sie, wenn es ein Fenster gibt."""
    return None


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
    return own_page(_html.replace("__PAGE_V__", page_v()))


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
            data = safe.image(url, timeout=15, headers={"User-Agent": f"Kartenscanner/{VERSION}"})
        except requests.RequestException:
            raise HTTPException(404)
        f.parent.mkdir(exist_ok=True)
        safe.write(f, lambda out: out.write(data))
    return FileResponse(f, headers={"Cache-Control": "max-age=604800"})


# ---------- Decks ----------
class DeckImport(BaseModel):
    text: str
    name: str = ""
    game: str | None = None


ARCHIDEKT = re.compile(r"^https?://(?:www\.)?archidekt\.com/decks/(\d+)", re.I)


def fetch_deck(url):
    """Deck-Link -> (Name, Liste als Text). Nur Archidekt: das Team duldet einzelne Abfragen mit eigener Kennung
    (archidekt.com/forum/thread/3476605). Moxfield und digimoncard.io erlauben es nicht oder haben keinen Zugang dafür."""
    m = ARCHIDEKT.match(url)
    if not m:
        raise HTTPException(400, t("Links gehen nur mit Archidekt. Bei Moxfield und digimoncard.io bitte die Liste als Text exportieren und hier einfügen.",
                                   "Links only work with Archidekt. For Moxfield and digimoncard.io, please export the list as text and paste it here."))
    try:
        d = safe.load_json(f"https://archidekt.com/api/decks/{m.group(1)}/", 20_000_000, timeout=20, headers={"User-Agent": f"Kartenscanner/{VERSION}"})
        out = {c["name"] for c in d.get("categories") or [] if not c.get("includedInDeck", True)}
        parts = {"Commander": [], "Deck": [], "Sideboard": []}
        for c in d["cards"]:
            cats = c.get("categories") or []
            if c.get("deletedAt") or (cats and cats[0] in out):
                continue
            part = next((p for p in ("Commander", "Sideboard") if p in cats), "Deck")
            parts[part].append(f"{int(c['quantity'])} {c['card']['oracleCard']['name']}")
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(400, t("Das Deck konnte nicht geladen werden. Ist es öffentlich und der PC online?", "The deck could not be loaded. Is it public and the PC online?"))
    return str(d.get("name") or ""), "\n".join(x for p, lines in parts.items() if lines for x in (p, *lines))


MAX_DECK = 5000  # Karten je importiertem Deck
MAX_PIXELS = 500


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
            # (höchstens MAX_PIXELS: ein absurd großes Deck soll sich trotzdem noch öffnen und löschen lassen)
            pixels = [{"colors": v["colors"], "on": i < have.get(r["key"], 0)} for r, v in zip(rows[:MAX_PIXELS], views) for i in range(min(r["q"], MAX_PIXELS))][:MAX_PIXELS]
            # Wert: ganzes Deck und die fehlenden Karten, je zum „ab“-Preis
            value = sum(r["q"] * (v["price"] or 0) for r, v in zip(rows, views))
            missing_value = sum(max(0, r["q"] - have.get(r["key"], 0)) * (v["price"] or 0) for r, v in zip(rows, views))
            out.append({"id": d["id"], "name": d["name"], "kind": d["kind"], "total": total, "owned": got,
                        "value": round(value, 2), "missing_value": round(missing_value, 2),
                        "covers": [v["img"] for v in views[:3]], "pixels": pixels})
    return out


@app.post("/api/decks/import")
def deck_import(body: DeckImport):
    text, name, game = body.text, body.name.strip(), body.game
    if re.match(r"^\s*https?://\S+\s*$", text):
        title, text = fetch_deck(text.strip())
        name, game = name or title, "mtg"
    if len(text) > 200_000:
        raise HTTPException(413, t("Der Text ist zu lang für ein Deck", "The text is too long for a deck"))
    game, entries, unknown = cat.parse(text, game)
    if (n := sum(q for q, _, _ in entries)) > MAX_DECK:
        raise HTTPException(400, t(f"Das sind {n} Karten, zu viele für ein Deck. Eine ganze Sammlung kannst du unter „Sammlung“ importieren.", f"That is {n} cards, too many for a deck. You can import a whole collection under “Collection”."))
    if not entries:
        raise HTTPException(400, t("Keine Karten erkannt. Bitte die Liste als Text exportieren (z. B. „4 Lightning Bolt“).", "No cards recognized. Please export the list as text (e.g. “4 Lightning Bolt”)."))
    with db.conn() as c:
        did = db.save_deck(c, game, name[:80] or t("Neues Deck", "New deck"), entries)
    return {"id": did, "game": game, "cards": len(entries), "unknown": unknown[:50], "unknown_total": len(unknown)}


@app.get("/api/decks/{did}")
def deck(did: int):
    with db.conn() as c:
        d = c.execute("SELECT * FROM decks WHERE id=?", (did,)).fetchone()
        if not d:
            raise HTTPException(404, t("Dieses Deck gibt es nicht mehr", "This deck no longer exists"))
        have = db.owned(c, d["game"])
        used = db.in_decks(c, d["game"])
        cards = []
        for r in c.execute("SELECT key, section, SUM(qty) q FROM deck_cards WHERE deck_id=? GROUP BY key, section ORDER BY MIN(pos)", (did,)):
            cards.append({**card_view(d["game"], r["key"]), **facts(d["game"], r["key"]), "section": r["section"], "need": r["q"], "have": have.get(r["key"], 0),
                          "elsewhere": [x for x in used.get(r["key"], []) if x["id"] != did]})
    return {"id": did, "name": d["name"], "game": d["game"], "kind": d["kind"], "cards": cards,
            "notes": d["notes"], "format": d["format"], "commander": json.loads(d["commander"])}


class DeckEdit(BaseModel):  # nur was mitkommt, wird geändert
    name: str | None = None
    notes: str | None = None
    kind: Literal["list", "built"] | None = None
    format: Literal["", "standard", "pioneer", "modern", "legacy", "vintage", "pauper", "commander"] | None = None
    commander: list[str] | None = None


@app.patch("/api/decks/{did}")
def deck_edit(did: int, e: DeckEdit):
    new = {k: v for k, v in e.model_dump().items() if v is not None}
    if "name" in new:
        new["name"] = new["name"].strip()[:80]
        if not new["name"]:
            raise HTTPException(400, t("Das Deck braucht einen Namen", "The deck needs a name"))
    if "notes" in new:
        new["notes"] = new["notes"][:5000]
    if "commander" in new:
        for k in new["commander"][:2]:
            need_card("mtg", k)
        new["commander"] = json.dumps(new["commander"][:2])
    with db.conn() as c:
        for k, v in new.items():  # Spaltennamen stammen aus DeckEdit, nicht vom Aufrufer
            c.execute(f"UPDATE decks SET {k}=? WHERE id=?", (v, did))
    return deck(did)


class DeckCard(BaseModel):
    key: str
    section: Literal["main", "side"] = "main"
    qty: int


@app.post("/api/decks/{did}/card")
def deck_card(did: int, e: DeckCard):
    """Menge einer Karte im Deck setzen; 0 nimmt sie heraus."""
    if not 0 <= e.qty <= 999:
        raise HTTPException(400)
    with db.conn() as c:
        d = c.execute("SELECT game FROM decks WHERE id=?", (did,)).fetchone()
        if not d:
            raise HTTPException(404)
        pos = c.execute("SELECT MIN(pos) p FROM deck_cards WHERE deck_id=? AND key=? AND section=?", (did, e.key, e.section)).fetchone()["p"]
        if pos is None:
            need_card(d["game"], e.key)
            pos = c.execute("SELECT COALESCE(MAX(pos), -1) + 1 p FROM deck_cards WHERE deck_id=?", (did,)).fetchone()["p"]
        c.execute("DELETE FROM deck_cards WHERE deck_id=? AND key=? AND section=?", (did, e.key, e.section))
        if e.qty:
            c.execute("INSERT INTO deck_cards VALUES (?,?,?,?,?)", (did, e.key, e.section, e.qty, pos))
        elif not c.execute("SELECT 1 FROM deck_cards WHERE deck_id=? AND key=?", (did, e.key)).fetchone():  # auch kein Commander mehr
            old = json.loads(c.execute("SELECT commander FROM decks WHERE id=?", (did,)).fetchone()["commander"])
            c.execute("UPDATE decks SET commander=? WHERE id=?", (json.dumps([k for k in old if k != e.key]), did))
    return deck(did)


@app.get("/api/decks/{did}/check")
def deck_check(did: int):
    d = deck(did)
    out = decktools.check(d["game"], [(c["key"], c["section"], c["need"]) for c in d["cards"]], details_store()[d["game"]], d["format"], d["commander"])
    name = {c["key"]: c["name"] for c in d["cards"]}
    return [{**e, "cards": [name.get(k, k) for k in e["cards"]]} for e in out]


@app.get("/api/similar")
def similar(game: str, key: str, deck_id: int):
    """Ersatz für eine fehlende Karte: ähnliche aus der eigenen Sammlung, die nicht schon im Deck sind."""
    d = deck(deck_id)
    if d["game"] != game:
        raise HTTPException(400)
    with db.conn() as c:
        have, used = db.owned(c, game), db.in_decks(c, game)
    colors = "".join(x.get("ci", "") for c in d["cards"] for x in [details_store()[game].get(c["key"], {})]) if game == "mtg" else ""
    hits = decktools.similar(game, key, set(have) - {c["key"] for c in d["cards"]}, details_store()[game], colors)
    return [{**card_view(game, k), "have": have[k], "elsewhere": [x for x in used.get(k, []) if x["id"] != deck_id]} for k in hits]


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
def collection(game: str, q: str = "", text: bool = False):
    """text: auch die Kartentexte mitschicken; nur die Textsuche braucht sie, bei großen Sammlungen sind es viele MB."""
    with db.conn() as c:
        rows = c.execute("SELECT key, lang, qty FROM collection WHERE game=? AND qty>0 ORDER BY key", (game,)).fetchall()
        known_prints = db.prints(c) if game == "mtg" else {}
        used, places = db.in_decks(c, game), {r["key"]: r["place"] for r in c.execute("SELECT key, place FROM places WHERE game=?", (game,))}
    items = {}
    for r in rows:
        x = details_store().get(game, {}).get(r["key"], {})
        it = items.setdefault(r["key"], {**card_view(game, r["key"]), **facts(game, r["key"]), "langs": {}, "place": places.get(r["key"], ""), "decks": used.get(r["key"], []),
                                         **({"text": "\n".join(str(x[k]) for k in ("type", "text", "de_type", "de_text", "effect", "inherited") if x.get(k))} if text else {})})
        it["langs"][r["lang"]] = r["qty"]
    for k, it in items.items():
        n = sum(it["langs"].values())
        it["value"] = worth(known_prints, k, n) if game == "mtg" else n * (it["price"] or 0)
        it["prints"] = [{**print_view(k, x["ed"], x["foil"]), "lang": x["lang"], "qty": x["qty"]} for x in known_prints.get(k, [])]
        if it["prints"]:
            it["price"] = round(it["value"] / n, 2) or None  # auf der Karte steht der Preis deiner Exemplare, bei mehreren der Schnitt
    qf = q.casefold().strip()
    res = [i for i in items.values() if not qf or qf in i["name"].casefold() or qf in (i.get("de") or "").casefold() or qf in i["key"].casefold()]
    return {"items": res, "total": sum(sum(i["langs"].values()) for i in res),
            "value": round(sum(i["value"] for i in res), 2), "prices_date": prices.date()}


@app.post("/api/collection")
def collection_change(ch: CollectionChange):
    if ch.game not in ("mtg", "dcg") or ch.lang not in ("DE", "EN") or abs(ch.delta) > 99:
        raise HTTPException(400)
    if ch.delta > 0:  # abziehen geht immer, auch wenn eine Karte aus der Liste verschwunden ist
        need_card(ch.game, ch.key)
    with db.conn() as c:
        db.add_to_collection(c, ch.game, ch.key, ch.lang, ch.delta)
    return {"ok": True}


_details = None
_details_lock = threading.Lock()


def details_store():
    """Kartentexte (data/details.json) – erst beim ersten Aufruf laden, die Datei ist groß."""
    global _details
    if (d := _details) is None:
        with _details_lock:
            if (d := _details) is None:
                f = DATA / "details.json"
                d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"mtg": {}}
                d["dcg"] = (digimon.load() or {}).get("details", {})
                _details = d  # erst fertig freigeben: andere Anfragen laufen gleichzeitig
    return d


@app.get("/api/card")
def card_detail(game: str, key: str):
    """Großansicht: Bild, Texte, Werte und Bestand pro Sprache. key als Parameter, weil Kartennamen „/“ enthalten können."""
    if game not in ("mtg", "dcg"):
        raise HTTPException(404)
    with db.conn() as c:
        langs = {r["lang"]: r["qty"] for r in c.execute("SELECT lang, qty FROM collection WHERE game=? AND key=? AND qty>0", (game, key))}
        place = c.execute("SELECT place FROM places WHERE game=? AND key=?", (game, key)).fetchone()
        wish = c.execute("SELECT target FROM wishes WHERE game=? AND key=?", (game, key)).fetchone()
        decks = db.in_decks(c, game).get(key, [])
        mine = db.prints(c).get(key, []) if game == "mtg" else []
    return {"prints": [{**print_view(key, x["ed"], x["foil"]), "lang": x["lang"], "qty": x["qty"]} for x in mine], **card_view(game, key), "game": game, "details": details_store()[game].get(key, {}), "langs": langs,
            "place": place["place"] if place else "", "decks": decks, "wish": {"target": wish["target"]} if wish else None}


class PrintChange(BaseModel):
    key: str
    lang: Literal["DE", "EN"]
    ed: str = ""
    foil: bool = False
    delta: Literal[-1, 1]


@app.get("/api/prints")
def print_list(key: str):
    """Alle Drucke einer Magic-Karte zur Auswahl, neueste Sets zuerst (so liegen sie in den Daten nicht, deshalb nach Setname)."""
    return sorted(({**{k: v for k, v in print_view(key, p["ed"], False).items() if k in ("ed", "set", "nr")}, "finishes": p["foil"]} for p in edition.prints(key)),
                  key=lambda p: (p["set"], p["nr"].zfill(6)))


def check_print(key, ed, foil):
    p = edition.find(key, ed) if ed else None
    if not known("mtg", key) or (ed and not p) or (not ed and not foil) or (p and ("f" if foil else "n") not in p["foil"]):
        raise HTTPException(400, t("Diesen Druck gibt es nicht", "This printing does not exist"))


@app.post("/api/prints")
def print_change(b: PrintChange):
    """Ein Exemplar einer Edition zuordnen oder die Zuordnung wieder lösen. Der Bestand selbst ändert sich dabei nie."""
    if b.delta > 0:
        check_print(b.key, b.ed, b.foil)
    with db.conn() as c:
        if not db.set_print(c, b.key, b.lang, b.ed, b.foil, b.delta):
            raise HTTPException(400, t("Alle Exemplare in dieser Sprache haben schon eine Edition", "All copies in this language already have an edition"))
    return {"ok": True}


class Place(BaseModel):
    game: str
    key: str
    place: str


@app.post("/api/place")
def set_place(p: Place):
    need_card(p.game, p.key)
    place = p.place.strip()[:40]
    with db.conn() as c:
        c.execute("DELETE FROM places WHERE game=? AND key=?", (p.game, p.key))
        if place:
            c.execute("INSERT INTO places VALUES (?,?,?)", (p.game, p.key, place))
    return {"ok": True}


# ---------- Wunschliste ----------
class Wish(BaseModel):
    game: str
    key: str
    on: bool = True
    target: float | None = None


@app.get("/api/wishes")
def wishes(game: str):
    with db.conn() as c:
        have = db.owned(c, game)
        rows = c.execute("SELECT key, target FROM wishes WHERE game=? ORDER BY created DESC", (game,)).fetchall()
    out = []
    for r in rows:
        v = card_view(game, r["key"])
        out.append({**v, "target": r["target"], "have": have.get(r["key"], 0), "hit": bool(r["target"] and v["price"] and v["price"] <= r["target"])})
    return out


@app.post("/api/wishes")
def set_wish(w: Wish):
    need_card(w.game, w.key)
    if w.target is not None and not 0 < w.target < 1e6:
        raise HTTPException(400, t("Der Zielpreis muss größer als 0 sein", "The target price must be above 0"))
    with db.conn() as c:
        if w.on:
            c.execute("INSERT INTO wishes VALUES (?,?,?,?) ON CONFLICT(game, key) DO UPDATE SET target = excluded.target", (w.game, w.key, w.target, time.time()))
        else:
            c.execute("DELETE FROM wishes WHERE game=? AND key=?", (w.game, w.key))
    return {"ok": True}


# ---------- Preisverlauf ----------
def record_prices():
    day = prices.date()
    if day:
        with db.conn() as c:
            mine = db.prints(c)
            for g in GAMES:
                db.log_prices(c, g, day, lambda k: prices.get(g, k), lambda k, n: worth(mine if g == "mtg" else {}, k, n) if g == "mtg" else n * (prices.get(g, k) or 0))


@app.get("/api/history")
def history(game: str, days: int = 30):
    """Wert der Sammlung je Tag, dazu die Karten mit den größten Änderungen im Zeitraum (nur Karten, die du jetzt hast)."""
    record_prices()  # der letzte Punkt soll zur heutigen Sammlung passen
    start = (datetime.date.today() - datetime.timedelta(days=min(max(days, 1), 3650))).isoformat()
    with db.conn() as c:
        points = [dict(r) for r in c.execute("SELECT day, value, cards FROM value_log WHERE game=? AND day>=? ORDER BY day", (game, start))]
        have = db.owned(c, game)
        first = db.prices_on(c, game, start)  # Preis am Anfang des Zeitraums, sonst der älteste bekannte
    moves = [{**card_view(game, k), "old": first[k], "diff": round(p - first[k], 2)} for k in have if k in first and (p := prices.get(game, k)) is not None and p != first[k]]
    moves.sort(key=lambda m: m["diff"])
    return {"points": points, "up": [m for m in reversed(moves) if m["diff"] > 0][:8], "down": [m for m in moves if m["diff"] < 0][:8]}


# ---------- Export, Import, Tausch ----------
def _file(text, name, mime="text/csv"):
    return Response(text.encode("utf-8-sig" if mime == "text/csv" else "utf-8"), media_type=f"{mime}; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/export")
def export(game: Literal["mtg", "dcg"], fmt: Literal["csv", "txt"] = "csv"):
    with db.conn() as c:
        rows = c.execute("SELECT c.key, c.lang, c.qty, p.place FROM collection c LEFT JOIN places p ON p.game=c.game AND p.key=c.key "
                         "WHERE c.game=? AND c.qty>0 ORDER BY c.key", (game,)).fetchall()
        mine = db.prints(c) if game == "mtg" and fmt == "csv" else {}
    split = []
    for r in map(dict, rows):  # je bekanntem Druck eine Zeile, der Rest ohne Edition
        for x in (x for x in mine.get(r["key"], []) if x["lang"] == r["lang"]):
            s, _, nr = x["ed"].partition("/")
            split.append({"qty": x["qty"], "lang": r["lang"], "place": r["place"], "name": r["key"] if known(game, r["key"]) else transfer.plain(r["key"]), "set": s, "number": nr, "foil": x["foil"]})
            r["qty"] -= x["qty"]
        if r["qty"] > 0:
            split.append(r)
    rows = [r if "set" in r else {"qty": r["qty"], "lang": r["lang"], "place": r["place"], "name": card_view(game, r["key"])["name"] if known(game, r["key"]) else transfer.plain(r["key"]), "number": r["key"] if game == "dcg" else None} for r in split]
    name = f"kartenscanner-{'digimon' if game == 'dcg' else 'magic'}-{time.strftime('%Y-%m-%d')}.{fmt}"
    if fmt == "csv":
        return _file(transfer.to_csv(rows), name)
    return _file("\n".join(f"{r['qty']} {r['name']}" + (f" ({r['number']})" if r["number"] else "") for r in rows), name, "text/plain")


class CollectionImport(BaseModel):
    game: Literal["mtg", "dcg"]
    text: str
    lang: Literal["DE", "EN"] = "EN"  # nur für Listen ohne Sprachspalte
    replace: bool = False


@app.post("/api/import")
def import_collection(body: CollectionImport):
    if len(body.text) > 5_000_000:
        raise HTTPException(413)
    rows, unknown = transfer.parse(body.text, cat, body.game, body.lang)
    if not rows:
        raise HTTPException(400, t("Keine Karten erkannt. Gebraucht wird eine CSV-Datei mit Spalten wie Count und Name oder eine Liste wie „4 Lightning Bolt“.",
                                   "No cards recognized. Needed: a CSV file with columns like Count and Name, or a list like “4 Lightning Bolt”."))
    db.backup("vorher")
    find = functools.cache(edition.find)
    with db.conn() as c:
        if body.replace:
            c.execute("DELETE FROM collection WHERE game=?", (body.game,))
            if body.game == "mtg":
                c.execute("DELETE FROM prints")
        for k, lg, q, place, ed, foil in rows:
            db.add_to_collection(c, body.game, k, lg, q)
            ed = ed if ed and find(k, ed) else ""
            if body.game == "mtg" and (ed or foil):  # fremde Set-Kürzel, die es nicht gibt: Edition bleibt offen
                db.set_print(c, k, lg, ed, foil, q)
            if place:
                c.execute("INSERT OR REPLACE INTO places VALUES (?,?,?)", (body.game, k, place))
    return {"added": sum(r[2] for r in rows), "unknown": unknown[:50], "unknown_total": len(unknown)}


def _wanted(c, game, have):
    """Was dir fehlt: je Karte das Deck mit der größten Lücke, dazu die Wunschliste."""
    want = {}
    for r in c.execute("SELECT key, SUM(qty) q FROM deck_cards k JOIN decks d ON d.id = k.deck_id WHERE d.game=? GROUP BY d.id, key", (game,)):
        if (n := r["q"] - have.get(r["key"], 0)) > 0:
            want[r["key"]] = max(n, want.get(r["key"], 0))
    for r in c.execute("SELECT key FROM wishes WHERE game=?", (game,)):
        if not have.get(r["key"]):
            want.setdefault(r["key"], 1)
    return want


def _spare(c, game, keep):
    return transfer.surplus(db.owned(c, game), db.in_decks(c, game), min(max(keep, 0), 99))


@app.get("/api/trade")
def trade(game: Literal["mtg", "dcg"], keep: int = 1):
    with db.conn() as c:
        spare = _spare(c, game, keep)
    cards = sorted(({**card_view(game, k), "n": n} for k, n in spare.items()), key=lambda x: -(x["price"] or 0))
    return {"cards": cards, "total": sum(x["n"] for x in cards), "value": round(sum(x["n"] * (x["price"] or 0) for x in cards), 2),
            "text": "\n".join(f"{x['n']} {x['name']}" + (f" ({x['number']})" if game == "dcg" else "") for x in cards)}


@app.get("/api/trade/file")
def trade_file(name: str = "", keep: int = 1):
    """Datei für Freunde: was du übrig hast und was dir fehlt, sonst nichts (keine Decks, kein Lagerort)."""
    with db.conn() as c:
        d = {"app": "kartenscanner", "version": 1, "name": name.strip()[:40],
             "have": {g: _spare(c, g, keep) for g in GAMES}, "want": {g: _wanted(c, g, db.owned(c, g)) for g in GAMES}}
    return _file(json.dumps(d, ensure_ascii=False), "kartenscanner-tausch.json", "application/json")


class TradeFile(BaseModel):
    text: str
    keep: int = 1


@app.post("/api/trade/match")
def trade_match(body: TradeFile):
    if len(body.text) > 5_000_000:
        raise HTTPException(413)
    try:
        friend = transfer.read_trade(body.text)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        raise HTTPException(400, t("Das ist keine Tauschdatei vom Kartenscanner", "This is not a Kartenscanner trade file"))
    give, get = [], []
    with db.conn() as c:
        for g in GAMES:
            mine, want = _spare(c, g, body.keep), _wanted(c, g, db.owned(c, g))
            both = lambda a, b: [{**card_view(g, k), "game": g, "n": min(n, b[k])} for k, n in a.items() if k in b and known(g, k)]
            give += both(mine, friend["want"][g]); get += both(friend["have"][g], want)
    by_price = lambda x: -(x["price"] or 0)
    return {"name": friend["name"], "give": sorted(give, key=by_price), "get": sorted(get, key=by_price)}


# ---------- Sicherungen und Umzug ----------
class Restore(BaseModel):
    file: str


@app.get("/api/backups")
def backups():
    return db.backups()


@app.post("/api/backups/restore")
def restore(body: Restore):
    if body.file not in {b["file"] for b in db.backups()}:  # nur Dateien aus dem Sicherungsordner
        raise HTTPException(404)
    take_over(db.DB.parent / "backups" / body.file)
    return {"ok": True}


def take_over(file):
    try:
        db.replace_with(file)
    except sqlite3.Error as e:
        print("Datenbank nicht übernommen:", e, flush=True)
        raise HTTPException(400, t("Diese Sammlung ist beschädigt oder stammt nicht vom Kartenscanner. Es wurde nichts geändert.",
                                   "This collection is damaged or was not made by Kartenscanner. Nothing was changed."))


def old_versions():
    """Andere Kartenscanner-Ordner neben diesem (so entpackt man neue Versionen meistens)."""
    home, out = DATA.resolve().parent, []
    for f in home.parent.glob("*/data/sammlung.db"):
        if f.resolve() != db.DB.resolve() and "kartenscanner" in f.parent.parent.name.lower():
            out.append(_old_version(f.parent.parent))
    return sorted((x for x in out if x), key=lambda x: -x["time"])


def _old_version(folder):
    f = Path(folder) / "data" / "sammlung.db"
    try:
        n = db._count(f)
        return {"path": str(folder), "time": f.stat().st_mtime, **n} if n["cards"] or n["decks"] else None
    except (sqlite3.Error, OSError, ValueError, OverflowError):
        return None


@app.get("/api/move")
def move_list():
    return old_versions()


class Move(BaseModel):
    path: str | None = None  # ohne Pfad: Ordner im Windows-Fenster wählen


@app.post("/api/move")
def move(body: Move):
    """Sammlung, Decks, Einstellungen und gelernte Fotos aus einer alten Version übernehmen. Ob die App online geht, bleibt, wie es hier steht.
    Handy-Schlüssel und Zertifikat nicht: wer sie aus dem alten Ordner kennt, käme sonst auch hier hinein. Das Handy koppelt einmal neu."""
    if body.path is not None and body.path not in {x["path"] for x in old_versions()}:
        raise HTTPException(400)
    folder = body.path or pick_folder()
    if not folder:
        return {"ok": False}
    old = Path(folder)
    old = old.parent if old.name == "data" else old
    if not _old_version(old) or (old / "data" / "sammlung.db").resolve() == db.DB.resolve():
        raise HTTPException(400, t("In diesem Ordner liegt keine Kartenscanner-Sammlung", "There is no Kartenscanner collection in this folder"))
    n = _old_version(old)
    take_over(old / "data" / "sammlung.db")
    try:
        new = Settings.model_validate_json((old / "data" / "settings.json").read_bytes())
        lang.SETTINGS.write_text(json.dumps({**lang.saved(), **new.model_dump(exclude_none=True, exclude={"online"})}), encoding="utf-8")
    except (OSError, ValueError):  # keine oder unbrauchbare Einstellungen: die jetzigen bleiben
        pass
    vecs, ids = read_learned(old / "data")
    if ids:
        write_learned(DATA, vecs, ids)
    record_prices()
    if online() or digimon.load():
        start_digimon()
    threading.Thread(target=_load_recognizer, daemon=True).start()
    return {"ok": True, **n}


# ---------- Neue Karten und neue Version ----------
new_version = None


def look_for_version():
    global new_version
    try:
        new_version = update.latest_version()
    except Exception as e:  # ohne Internet: einfach kein Hinweis
        print("Versionsprüfung nicht möglich:", e, flush=True)


@app.get("/api/update")
def update_state():
    return {**update.state, "date": cat.date, "new_version": new_version, "version": VERSION}


@app.post("/api/update")
def update_start():
    if rec is None:
        raise HTTPException(503, t("Erkennung lädt noch", "Recognition is still loading"))
    if update.state["state"] != "läuft":
        update.state.update(state="läuft", step="liste", done=0, total=0, new=0)
        threading.Thread(target=_update_cards, daemon=True).start()
    return update_state()


def _update_cards():
    global cat, _details
    try:
        prices.start()
        n = update.run(rec.embed, "dcg" in load_settings()["games"])
        with _dcg_lock:
            fresh = Catalog()
            if d := digimon.load():
                fresh.set_dcg(d["cards"])
            cat = fresh
            with _details_lock:
                _details = None
        if not _load_recognizer():
            raise RuntimeError("Erkennung mit den neuen Karten nicht geladen")
        update.state.update(state="fertig", new=n)
    except Exception:
        traceback.print_exc()
        update.state.update(state="fehler")


# ---------- Halterung für andere Handys ----------
@app.get("/api/holder/{part}.stl")
def holder(part: Literal["platte", "unterteil", "saeule", "einsatz"], length: float = 155, width: float = 75.5, lens_left: float = 20.75, lens_top: float = 26.5,
           bump_left: float = 2.75, bump_top: float = 3.5, bump_w: float = 70, bump_h: float = 46.5):
    if (hw := str(ROOT.parent / "hardware")) not in sys.path:
        sys.path.append(hw)  # in der EXE liegt das Modul schon bei den anderen
    import scanner_v2 as s  # erst hier: die 3D-Bausteine braucht sonst niemand
    try:
        if part == "platte":
            mesh = s.plate(s.Phone(length, width, lens_left, lens_top, bump_left, bump_top, bump_w, bump_h))[0]
        else:
            mesh = {"unterteil": s.base, "saeule": lambda: s.pillar()[0], "einsatz": s.liner}[part]()
        assert mesh.is_watertight
    except (ValueError, AssertionError):
        raise HTTPException(400, t("Mit diesen Maßen geht die Platte nicht auf. Bitte die Werte prüfen.", "The plate does not work with these dimensions. Please check the values."))
    return Response(mesh.export(file_type="stl"), media_type="model/stl", headers={"Content-Disposition": f'attachment; filename="kartenscanner-{part}.stl"'})


# ---------- Sammlung am Handy ansehen ----------
@app.get("/view")
def view_page(token: str = Query("", alias="t")):
    if not token_ok(token):
        raise HTTPException(403, t("QR-Code am PC neu scannen", "Scan the QR code on the PC again"))
    return own_page((ROOT / "static" / "view.html").read_text(encoding="utf-8"))


@app.get("/api/view")
def view_data(x_token: str = Header("")):
    phone_auth(x_token)
    out = {}
    for g in load_settings()["games"]:
        c = collection(g)
        out[g] = {"total": c["total"], "value": c["value"],
                  "cards": [{**{k: i.get(k) for k in ("key", "name", "de", "number", "img", "price", "place")}, "n": sum(i["langs"].values()), "decks": [d["name"] for d in i["decks"]]} for i in c["items"]],
                  "decks": [{"id": d["id"], "name": d["name"], "total": d["total"], "owned": d["owned"],
                             "cards": [{**{k: x.get(k) for k in ("key", "name", "de", "number", "img", "price")}, "n": x["need"], "have": x["have"]} for x in deck(d["id"])["cards"]]} for d in decks(g)]}
    return out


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
    return {"ready": rec is not None, "failed": rec_failed, "phone": time.time() - phone_seen < 30, "version": VERSION}


@app.get("/api/scan/info")
def scan_info():
    # &v=: neue Adresse je Version, sonst nimmt Safari eine alte, früher ohne Cache-Header gelieferte Seite aus dem Speicher
    url = f"https://{lan_ip()}:{PHONE_PORT}/scan?t={TOKEN}&v={page_v()}"
    svg = BytesIO()
    qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=1).save(svg)
    return {"url": url, "qr": svg.getvalue().decode(), "ready": rec is not None, "failed": rec_failed,
            "phone": time.time() - phone_seen < 30}  # Handy gilt als verbunden, wenn es sich in den letzten 30 s gemeldet hat


@app.post("/api/pair/reset")
def pair_reset():
    """Neuer Handy-Schlüssel: jeder bisher gekoppelte Browser und jeder alte QR-Code ist sofort ausgesperrt."""
    global TOKEN, phone_seen
    TOKEN, phone_seen = new_key(DATA / "token.txt"), 0.0
    return {"ok": True}


async def photo(request):
    """Kamerabild aus der Anfrage lesen -> (Bytes, Bild)."""
    body = await request.body()
    if len(body) > 8_000_000:
        raise HTTPException(413)
    try:
        img = cv2.imdecode(np.frombuffer(body, np.uint8), cv2.IMREAD_COLOR)
    except cv2.error:  # leer oder mehr Bildpunkte als erlaubt
        img = None
    if img is None:
        raise HTTPException(400, t("kein Bild", "not an image"))
    return body, img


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
    body, img = await photo(request)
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
             **card_view(r["game"], r["key"]), **scan_print(r)} for r in rows]


def scan_print(r):
    """Edition und Foil eines Scans; der Preis zählt nur, wenn davon etwas bekannt ist."""
    if r["game"] != "mtg":
        return {}
    v = print_view(r["key"], r["ed"], r["foil"])
    return v if r["ed"] or r["foil"] else {**v, "price": prices.get("mtg", r["key"])}


# ---------- Edition eines Scans ----------
_reading = {}  # Scan -> laufende Aufgabe, die die Edition liest


def read_edition(sid, img, quad, name):
    """Edition im Hintergrund lesen: das Ergebnis der Karte soll nicht darauf warten."""
    def work():
        p, foil = edition.read(rec, img, quad, name)
        if p:
            with db.conn() as c:  # nur, wenn der Scan inzwischen nicht korrigiert wurde
                c.execute("UPDATE scans SET ed=?, foil=? WHERE id=? AND game='mtg' AND key=?", (p["ed"], int(foil), sid, name))

    async def run():
        try:
            await asyncio.to_thread(work)
        except Exception as e:  # die Edition ist Zugabe, der Scan selbst ist schon gespeichert
            print("Edition nicht gelesen:", e, flush=True)
        finally:
            if _reading.get(sid) is task:
                del _reading[sid]
    task = _reading[sid] = asyncio.get_running_loop().create_task(run())


class ScanEdition(BaseModel):
    id: int
    foil: bool | None = None


@app.post("/api/edition")
async def scan_edition(body: ScanEdition, x_token: str = Header("")):
    """Fürs Handy: Edition eines Scans abwarten, mit foil gesetzt die Foil-Angabe ändern. Gilt nur für die offene Sitzung."""
    phone_auth(x_token)
    return await _scan_edition(body)


@app.post("/api/scan/edition")
async def scan_edition_pc(body: ScanEdition):
    return await _scan_edition(body)


async def _scan_edition(body):
    if task := _reading.get(body.id):
        await asyncio.wait([task], timeout=20)
    with db.conn() as c:
        if body.foil is not None:
            c.execute("UPDATE scans SET foil=? WHERE id=? AND game='mtg'", (int(body.foil), body.id))
        r = c.execute("SELECT * FROM scans WHERE id=?", (body.id,)).fetchone()
    if not r:
        raise HTTPException(404, t("Diese Karte ist nicht mehr in der Sitzung", "This card is no longer in the session"))
    return scan_print(r)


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
        c.execute("UPDATE scans SET game=?, key=?, lang=?, unsure=0, ed='', foil=0 WHERE id=?", (fix.game, fix.key, lang, sid))
    learned = False
    stamp = row["stamp"] or ""
    if rec is not None and db.STAMP.fullmatch(stamp) and (img := imread(DATA / "scans" / f"{stamp}.jpg")) is not None:
        meta = json.loads((DATA / "scans" / f"{stamp}.json").read_text(encoding="utf-8"))
        quad = [float(n) for n in meta.get("quad", "").split(",")] if meta.get("quad") else None
        if quad:  # so gedreht, wie der Scan erkannt wurde
            quad = np.roll(np.float32(quad).reshape(4, 2), -meta.get("turn", 0), axis=0).flatten().tolist()
        card = extract_card(img, quad)
        if fix.game == "mtg" and quad:
            read_edition(sid, img, quad, fix.key)
        learned = await asyncio.to_thread(rec.learn, card, fix.game, fix.key)
        meta["corrected"] = {"game": fix.game, "key": fix.key}  # für den Prüfstand: die richtige Antwort
        (DATA / "scans" / f"{stamp}.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "learned": learned}


class ScanIds(BaseModel):
    ids: list[int]


@app.post("/api/scan/discard")
def scan_discard(body: ScanIds):
    """Nachgezählte Karten aus der Sitzung nehmen, ohne sie in die Sammlung zu legen."""
    with db.conn() as c:
        c.executemany("DELETE FROM scans WHERE id=?", [(i,) for i in body.ids])
    return {"ok": True}


class Undo(BaseModel):
    id: int


@app.post("/api/undo")
def scan_undo(body: Undo, x_token: str = Header("")):
    """Letzten Scan vom Handy aus zurücknehmen; gilt nur für die offene Sitzung, nie für die Sammlung."""
    phone_auth(x_token)
    with db.conn() as c:
        n = c.execute("DELETE FROM scans WHERE id=?", (body.id,)).rowcount
    return {"ok": bool(n)}


def scan_extra(c, game, key, sid):
    """Was das Handy zur Karte zeigt: Preis, wie viele du schon hast (Sammlung und Sitzung) und welchem Deck sie noch fehlt."""
    before = db.owned(c, game).get(key, 0) + c.execute("SELECT COUNT(*) n FROM scans WHERE game=? AND key=? AND id<?", (game, key, sid)).fetchone()["n"]
    need = c.execute("SELECT d.name, SUM(k.qty) q FROM decks d JOIN deck_cards k ON k.deck_id=d.id WHERE d.game=? AND k.key=? GROUP BY d.id ORDER BY d.created DESC", (game, key))
    v = card_view(game, key)
    return {"have": before, "price": v["price"], "colors": v["colors"], "missing_in": [r["name"] for r in need if r["q"] > before]}


_removed = {}  # zuletzt am PC entfernte Scans, für „Rückgängig“


@app.delete("/api/scan/{sid}")
def scan_delete(sid: int):
    with db.conn() as c:
        if row := c.execute("SELECT * FROM scans WHERE id=?", (sid,)).fetchone():
            _removed[sid] = dict(row)
            for old in list(_removed)[:-50]:
                del _removed[old]
        c.execute("DELETE FROM scans WHERE id=?", (sid,))
    return {"ok": True}


@app.post("/api/scan/{sid}/restore")
def scan_restore(sid: int):
    row = _removed.pop(sid, None)
    if not row:
        raise HTTPException(404, t("Diese Karte lässt sich nicht mehr zurückholen", "This card can no longer be restored"))
    with db.conn() as c:  # die Spaltennamen stammen aus der eigenen Tabelle
        c.execute(f"INSERT INTO scans ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", list(row.values()))
    return {"ok": True}


class ScanCommit(BaseModel):
    deck: str | None = None  # gesetzt: zusätzlich ein Deck aus den gescannten Karten anlegen
    game: str = "mtg"


@app.post("/api/scan/commit")
async def scan_commit(body: ScanCommit | None = None):
    body = body or ScanCommit()
    if _reading:  # die letzte Karte wird vielleicht noch auf ihre Edition geprüft
        await asyncio.wait(list(_reading.values()), timeout=10)
    with db.conn() as c:
        c.execute("BEGIN IMMEDIATE")  # lesen und einsortieren am Stück: eine gerade gelöschte Karte darf nicht mehr mitzählen
        # Deck-Modus: nur Karten des gewählten Spiels; andere bleiben in der Sitzung liegen
        q = "SELECT id, game, key, lang, ed, foil FROM scans" + (" WHERE game=?" if body.deck else "")
        rows = c.execute(q, (body.game,) if body.deck else ()).fetchall()
        if not rows:
            raise HTTPException(400, t("Noch keine Karten gescannt", "No cards scanned yet"))
        for r in rows:
            lg = r["lang"] if r["lang"] in ("DE", "EN") else "EN"
            db.add_to_collection(c, r["game"], r["key"], lg, 1)
            if r["game"] == "mtg" and (r["ed"] or r["foil"]):
                db.set_print(c, r["key"], lg, r["ed"], r["foil"], 1)
        deck_id = None
        if body.deck:
            counts = {}
            for r in rows:
                counts[r["key"]] = counts.get(r["key"], 0) + 1
            deck_id = db.save_deck(c, body.game, body.deck.strip()[:80] or t("Gescanntes Deck", "Scanned deck"),
                                   [(n, k, "main") for k, n in counts.items()], kind="built")
        c.executemany("DELETE FROM scans WHERE id=?", [(r["id"],) for r in rows])
    return {"added": len(rows), "deck_id": deck_id}


def refine(sid, r):
    """Zweites oder drittes Bild einer unsicheren Karte: übernehmen, wenn jetzt der Text gelesen wurde."""
    if not r["card"] or r["unsure"]:
        return {"refined": False}
    key = r["number"] if r["game"] == "dcg" else r["name"]
    with db.conn() as c:
        row = c.execute("SELECT * FROM scans WHERE id=?", (sid,)).fetchone()
        better = row and (row["unsure"] or (row["lang"] == "?" and row["key"] == key and r["lang"] != "?"))
        if not better:
            return {"refined": False}
        c.execute("UPDATE scans SET game=?, key=?, lang=?, unsure=0, alts=NULL, ed='', foil=0 WHERE id=?", (r["game"], key, r["lang"], sid))
        return {**r, "refined": True, "scan_id": sid, "dup": False, **scan_extra(c, r["game"], key, sid)}


DUP_WINDOW = 1.5  # Sekunden; im Testlauf lagen zwischen zwei Karten ≥ 2 s, Doppelauslöser bei ~1 s


@app.post("/api/recognize")
async def api_recognize(request: Request, x_token: str = Header(""), x_quad: str = Header(""), x_page: str = Header(""), x_refine: str = Header("")):
    phone_auth(x_token, x_page)
    global phone_seen
    phone_seen = time.time()
    if rec is None:
        raise HTTPException(503, t("Erkennung lädt noch", "Recognition is still loading"))
    _, img = await photo(request)
    try:
        quad = [float(n) for n in x_quad.split(",")] if x_quad else []
    except ValueError:
        raise HTTPException(400, "X-Quad ungültig")
    if len(quad) != 8 or not all(0 <= n <= max(img.shape) * 1.1 for n in quad):
        quad = []  # keine vier Ecken im Bild: Karte selbst suchen
    r, card = await asyncio.to_thread(recognize_scan, rec, img, quad or None)
    r["card"] = is_card(r)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    r["unsure"] = r["source"] == "bild"  # nur Bildvergleich, keine Texterkennung bestätigt
    if x_refine:  # weiteres Bild derselben, noch unklaren Karte: zählt nur, wenn es Klarheit bringt
        r = refine(int(x_refine) if x_refine.isdigit() else 0, r)
        if r["refined"] and r["game"] == "mtg" and quad:
            read_edition(r["scan_id"], img, np.roll(np.float32(quad).reshape(4, 2), -r["turn"], axis=0), r["name"])
        return r
    if r["card"]:
        key = r["number"] if r["game"] == "dcg" else r["name"]
        with db.conn() as c:
            last = c.execute("SELECT id, time, game, key FROM scans ORDER BY id DESC LIMIT 1").fetchone()
            # Karte rutscht noch ins Fach -> Handy löst zweimal kurz hintereinander aus; ein echtes zweites Exemplar braucht länger
            r["dup"] = bool(last and (last["game"], last["key"]) == (r["game"], key) and time.time() - last["time"] < DUP_WINDOW)
            r["scan_id"] = last["id"] if r["dup"] else c.execute(
                "INSERT INTO scans (id, time, game, key, lang, stamp, unsure, alts) VALUES (?,?,?,?,?,?,?,?)",
                (db.scan_id(c), time.time(), r["game"], key, r["lang"], stamp, int(r["unsure"]), json.dumps(r["alt_keys"]))).lastrowid
            r.update(scan_extra(c, r["game"], key, r["scan_id"]))
        if r["game"] == "mtg" and quad and not r["dup"] and not r["unsure"]:
            read_edition(r["scan_id"], img, np.roll(np.float32(quad).reshape(4, 2), -r["turn"], axis=0), key)
        # Sicher über Nummer/Titel erkannt, aber Bildvergleich schwach (Sonderdruck, Hülle, Licht): Foto als Vorbild lernen
        if r["source"] in ("ocr-nummer", "ocr-name", "bild+ocr") and r["art_score"] < .8:
            r["learned"] = await asyncio.to_thread(rec.learn, card, r["game"], key)
    (DATA / "scans").mkdir(exist_ok=True)
    cv2.imencode(".jpg", img)[1].tofile(DATA / "scans" / f"{stamp}.jpg")  # Rohbilder zum Nachjustieren; nicht cv2.imwrite: scheitert an Umlauten im Ordnernamen
    # Ecken mitspeichern, damit sich ein Fehlscan später genau so nachstellen lässt
    (DATA / "scans" / f"{stamp}.json").write_text(json.dumps({**r, "quad": x_quad if quad else ""}, ensure_ascii=False), encoding="utf-8")
    return r


GAMES = ("mtg", "dcg")


def online():
    """Darf die App von selbst etwas laden (Preise, Versionsnummer, fehlende Digimon-Liste)? Beim allerersten Start erst nach der Einrichtungshilfe."""
    return lang.saved().get("online", True) and not first_run()


def first_run():
    if lang.saved().get("setup_done"):
        return False
    with db.conn() as c:
        return not c.execute("SELECT (SELECT COUNT(*) FROM collection) + (SELECT COUNT(*) FROM decks) + (SELECT COUNT(*) FROM scans)").fetchone()[0]


_went_online = False


def go_online():
    """Einmal je Programmstart Preise und Versionsnummer holen, wenn das erlaubt ist."""
    global _went_online
    if online() and not _went_online:
        _went_online = True
        prices.start()
        threading.Thread(target=look_for_version, daemon=True).start()


def load_settings():
    s = lang.saved()
    # Neu installiert: nur Magic. Digimon schaltet man in den Einstellungen dazu, erst dann lädt die Digimon-Liste
    have = s.get("games")
    games = [g for g in GAMES if isinstance(have, list) and g in have] or ["mtg"]
    return {"games": games, "lang": lang.current()}


class Settings(BaseModel):  # nur was mitkommt, wird geändert
    games: list[str] | None = None
    lang: Literal["de", "en"] | None = None
    setup_done: bool | None = None
    online: bool | None = None


@app.get("/api/settings")
def get_settings():
    return {**load_settings(), "version": VERSION, "online": lang.saved().get("online", True), "digimon": digimon_state, "setup": first_run()}


# Digimon-Liste: nur laden, wenn Digimon eingeschaltet ist (siehe digimon.py). Zustand für die Oberfläche.
digimon_state = "aus"
_dcg_lock = threading.Lock()


def _use_dcg(data):
    global _details
    cat.set_dcg(data["cards"])
    with _details_lock:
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
    if s.setup_done is not None:
        new["setup_done"] = s.setup_done
    if s.online is not None:
        new["online"] = s.online
    if s.games is not None:
        new["games"] = [g for g in GAMES if g in s.games]
    games = new.get("games", ["mtg"])
    if not games:
        raise HTTPException(400, t("Mindestens ein Spiel auswählen", "Select at least one game"))
    lang.SETTINGS.write_text(json.dumps(new), encoding="utf-8")
    if rec is not None:
        rec.set_games(games)
    if s.games is not None:
        start_digimon()
    go_online()
    return get_settings()


rec_failed = False


def _load_recognizer():
    global rec, rec_failed
    from recognize import Recognizer
    try:
        r = Recognizer()
    except Exception:  # sonst stünde für immer „Erkennung lädt“ da
        traceback.print_exc()
        rec_failed = rec is None  # beim Nachladen läuft die bisherige Erkennung weiter
        return False
    with _dcg_lock:  # Digimon-Liste kann vorher oder nachher fertig werden
        if digimon_state == "bereit":
            r.set_dcg(digimon.load()["cards"])
        r.set_games(load_settings()["games"])
        rec, rec_failed = r, False  # erst nach der Einstellung freigeben, sonst erkennt der erste Scan noch alle Spiele
    return True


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


class PhoneProtocol(H11Protocol):
    """Der Handy-Eingang ist für das ganze WLAN offen: begrenzt viele Verbindungen, und wer 20 s lang keine Anfrage schickt, fliegt raus."""
    def connection_made(self, transport):
        super().connection_made(transport)
        mine = [c for c in self.connections if c.client and self.client and c.client[0] == self.client[0]]
        if len(self.connections) > 64 or len(mine) > 24:
            transport.abort()  # shortcut: zählt erst nach dem TLS-Handschlag; davor begrenzt nur dessen Zeitlimit (run_servers)
        else:
            self.loop.call_later(20, lambda: self.cycle is None and transport.abort())


def run_servers():
    """Startet beide Eingänge in einem Hintergrund-Thread; kehrt sofort zurück."""
    db.init()
    db.backup()
    _prune_scans()
    prices.on_change = record_prices
    prices.start(False)
    go_online()
    if online() or digimon.load():
        start_digimon()
    threading.Thread(target=_load_recognizer, daemon=True).start()
    ip = lan_ip()
    crt, key = ensure_cert(ip)
    desk = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=DESK_PORT, http="h11", proxy_headers=False, log_level="warning"))
    phone = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=PHONE_PORT, ssl_certfile=str(crt), ssl_keyfile=str(key), http=PhoneProtocol, proxy_headers=False, log_level="warning"))
    for s in (desk, phone):
        s.install_signal_handlers = lambda: None  # läuft im Thread, nicht im Hauptthread
    async def both():
        loop = asyncio.get_running_loop(); listen = loop.create_server  # uvicorn reicht das Zeitlimit für den TLS-Handschlag nicht durch (sonst 60 s)
        loop.create_server = lambda *a, ssl=None, **k: listen(*a, ssl=ssl, **k, **({"ssl_handshake_timeout": 8} if ssl else {}))
        await asyncio.gather(desk.serve(), phone.serve())
    thread = threading.Thread(target=lambda: asyncio.run(both()), daemon=True)
    thread.start()
    while not (desk.started and phone.started):
        if not thread.is_alive():
            raise RuntimeError(t(f"Server konnte nicht starten (Port {DESK_PORT} oder {PHONE_PORT} belegt?)", f"The server could not start (port {DESK_PORT} or {PHONE_PORT} in use?)"))
        time.sleep(0.05)
    return f"http://127.0.0.1:{DESK_PORT}/"
