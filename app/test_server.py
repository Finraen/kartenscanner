"""Schnelltest für Zugangsschutz und Aufräumen: python app/test_server.py (rührt die echten Daten nicht an)"""
import asyncio, json, os, tempfile
from pathlib import Path
from starlette.requests import Request
from starlette.responses import PlainTextResponse
import server


def status(host, origin=None, client="127.0.0.1", path="/api/scan/info"):
    headers = [(b"host", host.encode())] + ([(b"origin", origin.encode())] if origin else [])
    req = Request({"type": "http", "method": "POST", "scheme": "http", "path": path, "query_string": b"", "headers": headers,
                   "client": (client, 1), "server": ("127.0.0.1", 8765)})

    async def ok(_):
        return PlainTextResponse("ok")
    return asyncio.run(server.local_only(req, ok)).status_code


assert status("127.0.0.1:8765") == status("localhost:8765") == 200
assert status("127.0.0.1:8765", "http://127.0.0.1:8765") == 200
assert status("192.168.1.5:8443", "https://192.168.1.5:8443", "192.168.1.9", "/api/ping") == 200  # Handy
assert status("boese.example:8765") == 403  # DNS-Rebinding
assert status("127.0.0.1:8765", "https://boese.example") == status("127.0.0.1:8765", "null") == 403  # fremde Webseite
assert status("192.168.1.5:8443", client="192.168.1.9") == 403  # Sammlung nur am PC
assert server.token_ok(server.TOKEN) and not server.token_ok("ä") and not server.token_ok("")

with tempfile.TemporaryDirectory() as tmp:
    server.DATA = Path(tmp)
    d = server.DATA / "scans"; d.mkdir()
    for n in ("20260101-000001.jpg", "20260101-000002.jpg", "20260101-000003.jpg"):
        (d / n).touch(); os.utime(d / n, (0, 0) if n[-5] != "3" else None)
    (d / "labels.json").write_text(json.dumps({"20260101-000001": "Sol Ring"}))
    server._prune_scans()
    assert sorted(f.name for f in d.glob("*.jpg")) == ["20260101-000001.jpg", "20260101-000003.jpg"]  # beschriftet oder frisch bleibt

    # Sprache: Umschalten lässt die Spiele stehen, gilt für PC- und Handyseite, und die Handyseite lädt neu (andere Version)
    server.lang.SETTINGS = server.DATA / "settings.json"
    server.lang.SETTINGS.write_text(json.dumps({"games": ["mtg"], "lang": "de"}))
    v = server.page_v()
    s = server.set_settings(server.Settings(lang="en"))
    assert s["games"] == ["mtg"] and s["lang"] == "en" and server.page_v() != v
    for page in (server.index(), server.phone_page(server.TOKEN)):
        assert '<html lang="en">' in page.body.decode()
    assert server.t("ja", "yes") == "yes"
    assert server.set_settings(server.Settings(games=["mtg"]))["lang"] == "en"
    server.lang.SETTINGS.write_text("kaputt")
    assert server.load_settings()["lang"] in ("de", "en")
print("server ok")
