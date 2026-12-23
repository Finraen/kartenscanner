"""Schnelltest für Zugangsschutz und Aufräumen: python app/test_server.py (rührt die echten Daten nicht an)"""
import asyncio, json, os, tempfile
from pathlib import Path
from starlette.requests import Request
from starlette.responses import PlainTextResponse
import server


def status(host, origin=None, client="127.0.0.1", path="/api/scan/info", **more):
    headers = [(b"host", host.encode())] + ([(b"origin", origin.encode())] if origin else []) + [(k.replace("_", "-").encode(), v.encode()) for k, v in more.items()]
    req = Request({"type": "http", "method": "POST", "scheme": "http", "path": path, "query_string": b"", "headers": headers,
                   "client": (client, 1), "server": ("127.0.0.1", 8765)})

    async def ok(_):
        return PlainTextResponse("ok")
    return asyncio.run(server.local_only(req, ok)).status_code


assert status("127.0.0.1:8765") == status("localhost:8765") == 200
assert status("127.0.0.1:8765", "http://127.0.0.1:8765") == 200
assert status("192.168.1.5:8443", "https://192.168.1.5:8443", "192.168.1.9", "/api/ping", x_token=server.TOKEN) == 200  # Handy
assert status("192.168.1.5:8443", client="192.168.1.9", path="/api/undo") == status("192.168.1.5:8443", client="192.168.1.9", path="/api/undo", x_token="x") == 403  # ohne Schlüssel gar nichts
assert status("127.0.0.1:8765", sec_fetch_site="cross-site", sec_fetch_mode="no-cors") == 403  # eingebunden von fremder Seite
assert status("127.0.0.1:8765", sec_fetch_site="same-origin", sec_fetch_mode="cors") == 200


async def sized(chunks, length=None):
    """Größenbremse: was kommt an, wenn jemand zu viel schickt?"""
    todo, seen, sent = list(chunks), [], []
    async def app(scope, receive, send):
        for _ in chunks:
            seen.append(await receive())
    async def receive():
        return {"type": "http.request", "body": todo.pop(0), "more_body": bool(todo)}
    async def send(m):
        sent.append(m)
    try:
        await server.SizeLimit(app)({"type": "http", "headers": [(b"content-length", length)] if length else []}, receive, send)
    except server.HTTPException as e:
        return e.status_code, len(seen)
    return sent[0]["status"] if sent else 200, len(seen)
part = b"x" * (server.MAX_BODY // 2)
assert asyncio.run(sized([part, part])) == (200, 2)
assert asyncio.run(sized([part, part, part])) == (413, 2)  # Größe verschwiegen
assert asyncio.run(sized([b""], b"900000000")) == asyncio.run(sized([b""], b"-1")) == (413, 0)
page = server.own_page("<html><script>1</script>")
nonce = page.headers["content-security-policy"].split("'nonce-")[1].split("'")[0]
assert f'<script nonce="{nonce}">'.encode() in page.body and "unsafe-inline" not in page.headers["content-security-policy"].split("script-src")[1].split(";")[0]
assert status("boese.example:8765") == 403  # DNS-Rebinding
for bad in ("a{b.boese.example:8765", 'a"b:8765', "a`b", "", "127.0.0.1.boese.example", "127.0.0.1:8765@boese.example", "1.2.3"):
    assert status(bad) == 403, bad  # unlesbarer Name: nicht als eigene Adresse durchwinken
assert status("[::1]:8765") == 200
assert status("127.0.0.1:8765", sec_fetch_site="cross-site", sec_fetch_mode="navigate") == 403  # fremder Link auf eine Schnittstelle
assert status("127.0.0.1:8765", path="/", sec_fetch_site="cross-site", sec_fetch_mode="navigate") == 200  # auf die Seite selbst: ja
assert status("127.0.0.1:8765", "https://boese.example") == status("127.0.0.1:8765", "null") == 403  # fremde Webseite
assert status("192.168.1.5:8443", client="192.168.1.9") == 403  # Sammlung nur am PC
assert server.token_ok(server.TOKEN) and not server.token_ok("ä") and not server.token_ok("")

with tempfile.TemporaryDirectory() as tmp:
    server.DATA = Path(tmp)
    f = server.DATA / "token.txt"
    for bad in ("", "  \n", "kurz", "ä" * 20):  # leerer Schlüssel hieße: jeder im WLAN darf
        f.write_text(bad, encoding="utf-8")
        assert len(server.load_key(f)) == 16 and server.load_key(f) == f.read_text()
    server.TOKEN, key = "", server.TOKEN
    assert not server.token_ok("")
    server.TOKEN = key
    old_key = server.TOKEN
    server.pair_reset()  # neu gekoppelt: der alte Schlüssel gilt nicht mehr, der neue übersteht den Neustart
    assert not server.token_ok(old_key) and server.token_ok(server.TOKEN) and server.load_key(f) == server.TOKEN
    server.safe.private(f); assert f.read_text() == server.TOKEN  # gesperrt nur für andere Konten
    crt, pem = server.ensure_cert("127.0.0.1")
    was = pem.read_bytes(); pem.unlink(); server.ensure_cert("127.0.0.1")
    assert pem.read_bytes() != was and server.ensure_cert("127.0.0.1")[1].read_bytes() == pem.read_bytes()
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

    # ---- Sammlung, Decks und Tausch auf einer leeren Datenbank ----
    from fastapi import HTTPException
    db = server.db
    db.DB = server.DATA / "sammlung.db"
    db.init()
    server.lang.SETTINGS.write_text(json.dumps({"games": ["mtg", "dcg"], "lang": "de"}))

    def refused(code, f, *a, **k):
        try:
            f(*a, **k)
        except HTTPException as e:
            return e.status_code == code
        return False

    def stock(key, game="mtg"):
        with db.conn() as c:
            return db.owned(c, game).get(key, 0)
    price = {"Sol Ring": 1.0, "Opt": 0.1}
    server.prices.get = lambda g, k: price.get(k)
    server.prices.date = lambda: day
    day = str(server.datetime.date.today())

    # Allererster Start: nichts geht ins Netz, bevor die Einrichtungshilfe durch ist; der Schalter gilt danach
    assert server.first_run() and not server.online()
    server.lang.SETTINGS.write_text(json.dumps({"games": ["mtg", "dcg"], "lang": "de", "setup_done": True, "online": False}))
    assert not server.first_run() and not server.online()
    server.lang.SETTINGS.write_text(json.dumps({"games": ["mtg", "dcg"], "lang": "de"}))

    # Import, Export und zurück
    r = server.import_collection(server.CollectionImport(game="mtg", text="Count,Name,Language,Place\n5,Sol Ring,German,Box 2\n1,Opt,English,\n1,Gibtsnicht,,"))
    assert r["added"] == 6 and r["unknown_total"] == 1 and stock("Sol Ring") == 5
    csv = server.export("mtg").body.decode("utf-8-sig")
    server.import_collection(server.CollectionImport(game="mtg", text=csv, replace=True))
    assert stock("Sol Ring") == 5 and server.card_detail("mtg", "Sol Ring")["place"] == "Box 2"
    assert refused(400, server.import_collection, server.CollectionImport(game="mtg", text="nur Quatsch")) and stock("Sol Ring") == 5

    # Deck anlegen, bearbeiten, prüfen, Karten zuordnen
    did = server.deck_import(server.DeckImport(name="Test", text="Commander\n1 Sliver Overlord\n\nDeck\n3 Sol Ring\n2 Counterspell"))["id"]
    d = server.deck(did)
    assert d["commander"] == ["Sliver Overlord"] and d["format"] == "commander"
    d = server.deck_edit(did, server.DeckEdit(name=" Neu ", notes="x", kind="built"))
    assert (d["name"], d["notes"], d["kind"], d["commander"]) == ("Neu", "x", "built", ["Sliver Overlord"])
    assert refused(400, server.deck_edit, did, server.DeckEdit(name="  ")) and refused(400, server.deck_card, did, server.DeckCard(key="Gibtsnicht", qty=1))
    server.deck_card(did, server.DeckCard(key="Opt", qty=2))
    d = server.deck_card(did, server.DeckCard(key="Counterspell", qty=0))
    assert {c["key"]: c["need"] for c in d["cards"]} == {"Sliver Overlord": 1, "Sol Ring": 3, "Opt": 2}
    assert any("Sol Ring" in e["cards"] for e in server.deck_check(did) if e["level"] == "error")
    other = server.deck_import(server.DeckImport(name="Zwei", text="1 Sol Ring"))["id"]
    assert server.deck(other)["cards"][0]["elsewhere"] == [{"id": did, "name": "Neu", "qty": 3}]
    assert refused(400, server.fetch_deck, "https://moxfield.com/decks/abc") and refused(400, server.fetch_deck, "https://archidekt.com.boese.example/decks/1")

    # Wunschliste, Preisverlauf, Tausch
    server.set_wish(server.Wish(game="mtg", key="Sol Ring", target=1.5))
    assert server.wishes("mtg")[0]["hit"] and refused(400, server.set_wish, server.Wish(game="mtg", key="Sol Ring", target=-1))
    server.record_prices()
    price["Sol Ring"], day = 3.0, "2999-01-01"
    h = server.history("mtg", 30)
    with db.conn() as c:
        assert db.prices_on(c, "mtg", "2000-01-01")["Sol Ring"] == 1 and db.prices_on(c, "mtg")["Sol Ring"] == 3  # davor: der älteste; sonst der letzte
    assert "text" not in server.collection("mtg")["items"][0] and "text" in server.collection("mtg", text=True)["items"][0]  # Kartentexte nur auf Wunsch
    assert [p["value"] for p in h["points"]] == [5.1, 15.1] and h["up"][0]["key"] == "Sol Ring" and h["up"][0]["diff"] == 2
    assert [(x["key"], x["n"]) for x in server.trade("mtg", 1)["cards"]] == [("Sol Ring", 2)]
    mine = json.loads(server.trade_file("Finn").body)
    assert mine["have"]["mtg"] == {"Sol Ring": 2} and mine["want"]["mtg"] == {"Sliver Overlord": 1, "Opt": 1}
    friend = json.dumps({"app": "kartenscanner", "name": "F", "have": {"mtg": {"Opt": 9, "Gibtsnicht": 1}}, "want": {"mtg": {"Sol Ring": 1}}})
    m = server.trade_match(server.TradeFile(text=friend))
    assert [(x["key"], x["n"]) for x in m["give"] + m["get"]] == [("Sol Ring", 1), ("Opt", 1)]
    assert refused(400, server.trade_match, server.TradeFile(text="[1]"))

    # Handy: Hinweis, zweites Bild, Zurücknehmen (nur Sitzung, nie Sammlung)
    with db.conn() as c:
        sid = c.execute("INSERT INTO scans (time, game, key, lang, unsure) VALUES (1, 'mtg', 'Opt', '?', 1)").lastrowid
        x = server.scan_extra(c, "mtg", "Opt", sid)
    assert x["have"] == 1 and x["missing_in"] == ["Neu"]
    assert not server.refine(sid, {"card": {"id": "x"}, "unsure": True, "game": "mtg", "name": "Opt", "lang": "EN"})["refined"]
    assert server.refine(sid, {"card": {"id": "x"}, "unsure": False, "game": "mtg", "name": "Sol Ring", "lang": "DE"})["refined"]
    assert not server.refine(sid, {"card": {"id": "x"}, "unsure": False, "game": "mtg", "name": "Opt", "lang": "EN"})["refined"]  # steht jetzt fest
    assert refused(403, server.scan_undo, server.Undo(id=sid), "falsch")
    assert server.scan_undo(server.Undo(id=sid), server.TOKEN)["ok"] and not server.scan_undo(server.Undo(id=sid), server.TOKEN)["ok"]
    assert stock("Sol Ring") == 5 and refused(403, server.view_data, "falsch")
    assert status("192.168.1.5:8443", client="192.168.1.9", path="/api/export") == status("192.168.1.5:8443", client="192.168.1.9", path="/img/x.jpg") == 403

    # Edition und Foil: Bestand bleibt führend, Preise je Druck, Abziehen löst Zuordnungen, CSV hin und zurück
    ed = server.edition
    ed._data = {"sets": {"cmm": "Commander Masters", "ltc": "Tales"}, "cards": {"Sol Ring": "cmm 703 5 nf|ltc 284 6 n"}}
    price["Sol Ring"] = 1.0
    server.prices._prices["prints"] = {"5": [2.0, 50.0], "6": [3.0, None]}
    with db.conn() as c:
        before = [tuple(r) for r in c.execute("SELECT * FROM collection")]
        c.execute("DELETE FROM collection"); db.add_to_collection(c, "mtg", "Sol Ring", "DE", 3)
    put = lambda e, foil, delta=1: server.print_change(server.PrintChange(key="Sol Ring", lang="DE", ed=e, foil=foil, delta=delta))
    put("cmm/703", True); put("ltc/284", False)
    assert server.collection("mtg")["value"] == 50 + 3 + 1  # Foil, normal, offen (günstigster Preis)
    assert refused(400, put, "ltc/284", True) and refused(400, put, "xyz/1", False) and refused(400, put, "", False)
    put("", True)
    assert refused(400, put, "cmm/703", False)  # kein offenes Exemplar mehr
    out = server.export("mtg").body.decode("utf-8-sig")
    server.import_collection(server.CollectionImport(game="mtg", text=out, replace=True))
    with db.conn() as c:
        assert {(x["ed"], x["foil"], x["qty"]) for x in db.prints(c)["Sol Ring"]} == {("cmm/703", True, 1), ("ltc/284", False, 1), ("", True, 1)} and db.owned(c, "mtg")["Sol Ring"] == 3
        db.add_to_collection(c, "mtg", "Sol Ring", "DE", -2)
        assert sum(x["qty"] for x in db.prints(c)["Sol Ring"]) == 1
        c.execute("INSERT INTO scans (id, time, game, key, lang, ed, foil) VALUES (900, 1, 'mtg', 'Sol Ring', 'EN', 'cmm/703', 0)")
    import asyncio
    assert asyncio.run(server.scan_edition(server.ScanEdition(id=900, foil=True), server.TOKEN))["price"] == 50
    try:
        asyncio.run(server.scan_edition(server.ScanEdition(id=900), "falsch")); raise SystemExit("ohne Schlüssel")
    except HTTPException as e:
        assert e.status_code == 403
    asyncio.run(server.scan_commit())
    with db.conn() as c:
        assert {"lang": "EN", "ed": "cmm/703", "foil": True, "qty": 1} in db.prints(c)["Sol Ring"]
        c.execute("DELETE FROM collection"); c.execute("DELETE FROM prints")
        c.executemany("INSERT INTO collection VALUES (?,?,?,?)", before)

    # Sicherung zurückholen und Umzug aus einer alten Version (ohne die neuen Spalten)
    file = db.backup("vorher").name
    for _ in range(12):  # Programmstarts verdrängen die Sicherung vor dem Import nicht
        db.backup()
    assert file in {b["file"] for b in db.backups()} and len(db.backups()) >= 11
    server.import_collection(server.CollectionImport(game="mtg", text="1 Opt", replace=True))
    server.restore(server.Restore(file=file))
    assert stock("Sol Ring") == 5
    assert refused(404, server.restore, server.Restore(file="../sammlung.db"))
    assert refused(400, server.move, server.Move(path="C:/Windows"))
    old = Path(tmp) / "alt.db"
    c = server.sqlite3.connect(old)
    c.executescript("CREATE TABLE collection (game TEXT, key TEXT, lang TEXT, qty INTEGER, PRIMARY KEY (game, key, lang));"
                    "CREATE TABLE decks (id INTEGER PRIMARY KEY, game TEXT, name TEXT, created REAL);"
                    "CREATE TABLE deck_cards (deck_id INTEGER, key TEXT, section TEXT, qty INTEGER, pos INTEGER);"
                    "INSERT INTO collection VALUES ('mtg','Opt','EN',7); INSERT INTO decks VALUES (1,'mtg','Alt',1);")
    c.commit(); c.close()
    db.replace_with(old)
    assert stock("Opt") == 7 and stock("Sol Ring") == 0 and server.deck(1)["notes"] == ""
    (Path(tmp) / "kaputt.db").write_text("kein sqlite")
    try:
        db.replace_with(Path(tmp) / "kaputt.db"); raise SystemExit("kaputte Datei angenommen")
    except server.sqlite3.Error:
        assert stock("Opt") == 7

    # Fremde Datenbanken: gebastelte Sichten, falsche Werte und endlose Abfragen ändern nichts und halten nichts auf
    base = ("CREATE TABLE decks (id INTEGER PRIMARY KEY, game TEXT, name TEXT, created REAL);"
            "CREATE TABLE deck_cards (deck_id INTEGER, key TEXT, section TEXT, qty INTEGER, pos INTEGER);")
    table = "CREATE TABLE collection (game TEXT, key TEXT, lang TEXT, qty INTEGER);"
    endless = "CREATE VIEW collection AS WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n) SELECT 'mtg' game, 'Opt' key, 'EN' lang, x qty FROM n;"
    scans = "CREATE TABLE scans (id INTEGER PRIMARY KEY, time REAL, game TEXT, key TEXT, lang TEXT, stamp TEXT);"
    for i, sql in enumerate((base + endless, base + table + "INSERT INTO collection VALUES ('mtg','Opt','EN','viele');", base + table + "INSERT INTO collection VALUES ('mtg','Opt','EN',-5);",
                             base + table + scans + "INSERT INTO scans VALUES (1,1,'mtg','Opt','EN','../../token');",
                             base + table + "CREATE TABLE prints (key TEXT, lang TEXT, ed TEXT, foil INTEGER, qty INTEGER); INSERT INTO prints VALUES ('Opt','EN','a/1',0,3);",
                             base + table + "INSERT INTO collection VALUES ('mtg','Opt','EN',4000000000000);", base + table + "INSERT INTO collection VALUES ('mtg','Opt','EN',9e999);")):
        bad = Path(tmp) / f"boese{i}.db"
        c = server.sqlite3.connect(bad); c.executescript(sql); c.commit(); c.close()
        t0 = server.time.time()
        assert refused(400, server.take_over, bad) and stock("Opt") == 7 and server.time.time() - t0 < 5, i
        server._old_version(bad.parent)

    # Umzug: Einstellungen kommen mit, aber die alte Version schaltet das Netz nicht wieder ein
    home = Path(tmp) / "alt"; (home / "data").mkdir(parents=True)
    old.replace(home / "data" / "sammlung.db"); (home / "data" / "settings.json").write_text('{"lang": "en", "online": true}')
    server.lang.SETTINGS.write_text(json.dumps({"games": ["mtg"], "lang": "de", "online": False}))
    pick, server.pick_folder, load, server._load_recognizer = server.pick_folder, lambda: str(home), server._load_recognizer, lambda: True
    assert server.move(server.Move())["ok"] and server.lang.saved()["lang"] == "en" and server.lang.saved()["online"] is False
    server.pick_folder, server._load_recognizer = pick, load

    # Gelernte Vorbilder: nur in der richtigen Form, ungleiche Längen werden gekürzt
    import numpy as np
    v = np.eye(3, 384, dtype=np.float32)
    server.write_learned(Path(tmp), v, ["mtg:a", "mtg:b"])
    assert server.read_learned(Path(tmp))[1] == ["mtg:a", "mtg:b"] and len(server.read_learned(Path(tmp))[0]) == 2
    for bad in (v * 1000, v * np.nan, np.ones((3, 5), np.float32), np.array([{"x": 1}], dtype=object)):
        np.save(Path(tmp) / "learned.npy", bad, allow_pickle=True)
        assert server.read_learned(Path(tmp))[1] == []

    # Doppelklick beim Zuordnen: ein Exemplar bekommt nur eine Edition
    from concurrent.futures import ThreadPoolExecutor
    with db.conn() as c:
        c.execute("DELETE FROM collection"); c.execute("DELETE FROM prints"); db.add_to_collection(c, "mtg", "Sol Ring", "DE", 1)
    def click(_):
        try:
            put("cmm/703", False); return 1
        except HTTPException:
            return 0
    with ThreadPoolExecutor(8) as ex:
        assert sum(ex.map(click, range(8))) == 1

    # Entfernter Scan: zurückholen geht, und seine Kennung wird nie neu vergeben
    with db.conn() as c:
        a = db.scan_id(c); c.execute("INSERT INTO scans (id, time, game, key, lang) VALUES (?, 1, 'mtg', 'Opt', 'EN')", (a,))
    server.scan_delete(a)
    server.time.sleep(.002)
    with db.conn() as c:
        assert db.scan_id(c) > a
    server.scan_restore(a)
    assert [s["id"] for s in server.scan_session()] == [a] and refused(404, server.scan_restore, a)
    server.scan_delete(a)

    # Zu große Decks, herausgenommener Commander, Tabellenformeln
    assert refused(400, server.deck_import, server.DeckImport(text="9999 Opt")) and refused(413, server.deck_import, server.DeckImport(text="1 Opt\n" * 40000))
    n = server.deck_import(server.DeckImport(text="Commander\n1 Sliver Overlord\nDeck\n1 Opt"))["id"]
    assert server.deck_card(n, server.DeckCard(key="Sliver Overlord", qty=0))["commander"] == []
    with db.conn() as c:
        c.execute("UPDATE deck_cards SET qty=2000000000 WHERE deck_id=?", (n,))  # liegt so ein Deck schon da, muss es sich öffnen und löschen lassen
    assert len(server.decks("mtg")[0]["pixels"]) == server.MAX_PIXELS and server.deck(n)
    server.deck_delete(n)
    with db.conn() as c:
        c.execute("INSERT INTO collection VALUES ('mtg', ';=cmd|x', 'EN', 1)")
    assert ";" not in server.export("mtg").body.decode("utf-8-sig")
    csv_of = lambda n: server.transfer.to_csv([{"qty": 1, "name": n, "lang": "EN", "number": "", "place": ""}])
    assert "1,+2 Mace," in csv_of("+2 Mace") and "'+1+cmd|x" in csv_of("+1+cmd|x") and "'=1" in csv_of("=1")
    for bad in ("http://api.scryfall.com/x", "https://scryfall.io.boese.example/x", "https://boese.example/api.scryfall.com", "https://api.scryfall.com@boese.example/"):
        try:
            server.safe.scryfall(bad); raise SystemExit(bad)
        except server.requests.RequestException:
            pass
    assert server.safe.scryfall("https://data.scryfall.io/a.gz")

    # Korrigierter Scan: gelernt wird das Bild so gedreht, wie es erkannt wurde
    import cv2
    shot = np.zeros((880, 630, 3), np.uint8); shot[:200] = 255  # oben hell
    stamp = "20260101-000009"
    cv2.imwrite(str(server.DATA / "scans" / f"{stamp}.jpg"), shot)
    corners = "629,0,629,879,0,879,0,0"  # Rahmen um eine Ecke verdreht eingerichtet; mit turn=3 steht die Karte richtig
    (server.DATA / "scans" / f"{stamp}.json").write_text(json.dumps({"quad": corners, "turn": 3}))
    with db.conn() as c:
        c.execute("INSERT INTO scans (id, time, game, key, lang, stamp, unsure) VALUES (77, 1, 'mtg', 'Opt', 'DE', ?, 1)", (stamp,))
    learned = []
    server.rec = type("R", (), {"learn": lambda self, card, g, k: learned.append((card, g, k)) or True})()
    server.read_edition = lambda *a: None
    assert asyncio.run(server.scan_correct(77, server.ScanFix(game="mtg", key="Sol Ring")))["learned"]
    card, g, k = learned[0]
    assert (g, k) == ("mtg", "Sol Ring") and card[:60].mean() > 200 and card[-200:].mean() < 20
    server.rec = None

    # Bilder nur von den bekannten Servern, Antworten nur bis zur Obergrenze
    for bad in ("http://cards.scryfall.io/a.jpg", "https://192.168.1.1/", "https://cards.scryfall.io.boese.example/a.jpg", "https://cards.scryfall.io@boese.example/"):
        try:
            server.safe.image(bad); raise SystemExit(bad)
        except server.requests.RequestException:
            pass
    c = None
    __import__("gc").collect()  # offene Verbindungen aus abgefangenen Fehlern schließen, sonst lässt Windows den Ordner nicht löschen
print("server ok")
