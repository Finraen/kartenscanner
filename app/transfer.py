"""Sammlung als Tabelle oder Text hinaus und herein, Tauschliste und Tauschabgleich mit Freunden."""
import csv, io, json, re
from catalog import MAX_GUESS

GERMAN = {"de", "ger", "german", "deutsch"}
# Spaltennamen aus Moxfield, Archidekt, ManaBox, Deckbox, Excel … -> unsere
COLUMNS = {"qty": ("count", "quantity", "qty", "amount", "anzahl", "menge"), "name": ("name", "card name", "card", "karte", "kartenname"),
           "lang": ("language", "lang", "sprache"), "number": ("collector number", "card number", "number", "nummer", "kartennummer"),
           "place": ("place", "lagerort"), "set": ("set code", "edition code", "edition", "set"), "foil": ("foil", "finish")}
BASICS = {p + n for n in ("Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes") for p in ("", "Snow-Covered ")}


def plain(s):
    """Text, den Excel sonst als Formel ausführen würde (=, +, -, @), mit ' entschärfen; der Lagerort kann aus einer fremden Datei stammen."""
    s = re.sub(r"[\t\r\n]+", " ", s).replace(";", ",").strip()  # trennt die Tabelle an diesen Zeichen, stünde dahinter wieder eine Formel
    return "'" + s if s[:1] in ("=", "+", "-", "@") else s


def to_csv(rows):
    """rows: [{qty, name, lang, number, place, set, foil}] -> CSV mit den Spaltennamen, die auch Moxfield und Archidekt benutzen."""
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["Count", "Name", "Edition", "Condition", "Language", "Foil", "Collector Number", "Place"])
    for r in rows:
        name = r["name"] if re.fullmatch(r"\+\d+ [A-Za-z' ]+", r["name"]) else plain(r["name"])  # „+2 Mace“ heißt wirklich so
        w.writerow([r["qty"], name, plain(r.get("set") or ""), "", "German" if r["lang"] == "DE" else "English", "foil" if r.get("foil") else "", plain(r["number"] or ""), plain(r["place"] or "")])
    return out.getvalue()


def parse(text, cat, game, lang="EN"):
    """CSV (mit Kopfzeile) oder einfache Kartenliste -> ([(Schlüssel, Sprache, Menge, Lagerort, „set/nr“, Foil)], [nicht erkannte Zeilen])"""
    text = text.lstrip("\ufeff").strip()
    head = text.split("\n", 1)[0].strip().lower()
    sep = max(",;\t", key=head.count)
    names = [h.strip(' "\r') for h in head.split(sep)]
    col = {k: next((names.index(a) for a in alias if a in names), None) for k, alias in COLUMNS.items()}
    if col["name"] is None and col["number"] is None:  # keine Tabelle: Liste wie „4 Lightning Bolt“
        _, entries, unknown = cat.parse(text, game)
        return [(k, "EN" if game == "dcg" else lang, q, "", "", False) for q, k, _ in entries], unknown
    rows, unknown, guesses = [], [], [MAX_GUESS]
    for line in list(csv.reader(io.StringIO(text), delimiter=sep))[1:]:
        get = lambda k: line[col[k]].strip() if col[k] is not None and col[k] < len(line) else ""
        if not any(x.strip() for x in line):
            continue
        n = get("number").upper()
        key = (n if n in cat.dcg else None) if game == "dcg" else cat.resolve_mtg(re.sub(r"^'(?=[=+\-@])", "", get("name")), guesses) if get("name") else None
        try:
            qty = int(float(get("qty") or 1))
        except (ValueError, OverflowError):
            qty = 0
        if key and 0 < qty <= 9999:
            rows.append((key, "DE" if game == "mtg" and get("lang").lower() in GERMAN else "EN", qty, re.sub(r"^'(?=[=+\-@])", "", get("place"))[:40],
                         f"{get('set').lower()}/{get('number')}" if game == "mtg" and get("set") and get("number") else "", game == "mtg" and get("foil").lower() in ("foil", "etched", "true", "yes", "1")))
        elif qty != 0 or not key:  # Menge 0 heißt „nicht im Besitz“ und ist kein Fehler
            unknown.append(sep.join(line)[:120])
    return rows, unknown


def surplus(owned, in_decks, keep):
    """Was übrig ist: Bestand minus die Karten in gebauten Decks, aber mindestens `keep` Stück bleiben. Standardländer zählen nicht."""
    out = {}
    for k, n in owned.items():
        used = sum(d["qty"] for d in in_decks.get(k, []))
        if k not in BASICS and (left := n - max(used, keep)) > 0:
            out[k] = left
    return out


def read_trade(text):
    """Tauschdatei eines Freundes prüfen; fremde Datei, deshalb nur die erwarteten Felder in der erwarteten Form übernehmen."""
    d = json.loads(text)
    if not isinstance(d, dict) or d.get("app") != "kartenscanner":
        raise ValueError
    side = lambda s: {g: {str(k): min(int(n), 9999) for k, n in d[s].get(g, {}).items() if int(n) > 0} for g in ("mtg", "dcg")}
    return {"name": str(d.get("name") or "")[:40], "have": side("have"), "want": side("want")}


if __name__ == "__main__":
    class Cat:  # kleiner Ersatzkatalog
        dcg = {"BT1-010": {}}
        resolve_mtg = staticmethod(lambda n, guesses: {"blitzschlag": "Lightning Bolt", "lightning bolt": "Lightning Bolt", "fire, ice": "Fire, Ice"}.get(n.lower()))
        parse = staticmethod(lambda t, g: (g, [(4, "Lightning Bolt", "main")], []))
    rows = [{"qty": 2, "name": "Fire, Ice", "lang": "DE", "number": "12a", "place": '=Box "rot"', "set": "apc", "foil": True}, {"qty": 1, "name": "Lightning Bolt", "lang": "EN", "number": None, "place": ""}]
    assert parse(to_csv(rows), Cat, "mtg") == ([("Fire, Ice", "DE", 2, '=Box "rot"', "apc/12a", True), ("Lightning Bolt", "EN", 1, "", "", False)], [])  # hin und zurück
    assert "'=Box" in to_csv(rows)  # keine Formel für Excel
    for bad in ("x;=1+1", "\n=1+1", "\t@A1", " =1"):
        assert not re.search(r"(^|[;\t\n])\s*[=+\-@]", plain(bad)), bad
    assert parse("\ufeffAnzahl;Name;Sprache\r\n3;Blitzschlag;Deutsch\r\n0;Blitzschlag;\r\nx;Gibtsnicht;", Cat, "mtg") == ([("Lightning Bolt", "DE", 3, "", "", False)], ["x;Gibtsnicht;"])
    assert parse("Quantity,Name,Card Number\n2,Agumon,bt1-010", Cat, "dcg") == ([("BT1-010", "EN", 2, "", "", False)], [])
    assert parse("4 Lightning Bolt", Cat, "mtg", "DE") == ([("Lightning Bolt", "DE", 4, "", "", False)], [])
    assert surplus({"A": 5, "B": 1, "Island": 9, "C": 3}, {"A": [{"qty": 3}], "C": [{"qty": 3}]}, 1) == {"A": 2}
    assert read_trade('{"app":"kartenscanner","name":"X","have":{"mtg":{"A":2}},"want":{}}')["have"] == {"mtg": {"A": 2}, "dcg": {}}
    for bad in ("[]", "{}", "kaputt", '{"app":"kartenscanner"}'):
        try:
            read_trade(bad); raise SystemExit("nicht abgelehnt: " + bad)
        except (ValueError, KeyError):
            pass
    print("transfer ok")
