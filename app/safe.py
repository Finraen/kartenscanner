"""Herunterladen mit Obergrenze und Dateien nur im Ganzen ersetzen."""
import json, os, subprocess
from urllib.parse import urlsplit
import requests

IMG_HOSTS = ("cards.scryfall.io", "images.digimoncard.io")


def download(url, limit=100_000_000, session=requests, **kw):
    """Antwort als Bytes. Bricht ab, sobald sie größer als limit ist: eine gestörte Quelle soll nicht den Speicher füllen."""
    with session.get(url, stream=True, **kw) as r:
        r.raise_for_status()
        out = bytearray()
        for part in r.iter_content(65536):
            out += part
            if len(out) > limit:
                raise requests.RequestException("Antwort zu groß")
        return bytes(out)


def load_json(url, limit=100_000_000, session=requests, **kw):
    return json.loads(download(url, limit, session, **kw))


def image(url, session=requests, **kw):
    """Kartenbild, nur von den beiden Bildservern der Kartendaten."""
    u = urlsplit(url)
    if u.scheme != "https" or u.hostname not in IMG_HOSTS:
        raise requests.RequestException("fremde Bildadresse")
    return download(url, 10_000_000, session, allow_redirects=False, **kw)


def scryfall(url):
    """Folgeadressen aus einer Scryfall-Antwort nur dort abrufen, wo Scryfall seine Daten hat."""
    u = urlsplit(url)
    if u.scheme != "https" or not (u.hostname == "api.scryfall.com" or (u.hostname or "").endswith(".scryfall.io")):
        raise requests.RequestException("fremde Datenadresse")
    return url


def private(path):
    """Nur das eigene Windows-Konto (und die Verwaltung des PCs) darf die Datei lesen; sonst gelten die Rechte des Ordners."""
    if os.name != "nt" or not os.environ.get("USERNAME"):
        return
    me = f"{os.environ.get('USERDOMAIN', '.')}\\{os.environ['USERNAME']}"
    try:
        subprocess.run([os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "icacls.exe"), str(path), "/inheritance:r", "/grant:r", f"{me}:F", "*S-1-5-18:F", "*S-1-5-32-544:F"],
                       capture_output=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:  # z. B. USB-Stick ohne Dateirechte: die App läuft trotzdem
        print("Dateirechte nicht gesetzt:", e, flush=True)


def write(path, save):
    """Datei schreiben und erst dann tauschen: nach einem Absturz liegt dort die alte oder die neue, nie eine halbe."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        save(f)
    tmp.replace(path)


def write_json(path, data):
    write(path, lambda f: f.write(json.dumps(data, ensure_ascii=False).encode()))
