"""Kartenkatalog (aus data/cards.json) und Decklisten-Parser für Moxfield, Archidekt, digimoncard.io u. a."""
import json, re, time
from pathlib import Path
from rapidfuzz import fuzz, process

DATA = Path(__file__).resolve().parent.parent / "data"
DCG_NUM = re.compile(r"\b([A-Z]{1,4}\d{0,2}-\d{3})\b")
SECTION = re.compile(r"^\s*(?://\s*)?(sideboard|maybeboard|commander|companion|deck|mainboard|main|considering|tokens?)\s*:?\s*(?:\(\d+\))?\s*$", re.I)
# "4 Lightning Bolt", "4x Lightning Bolt (2X2) 117 *F*", "1x Sol Ring (cmm) 400 [Ramp] ^Have^"
MAX_GUESS = 1000  # so oft wird je Liste nach Tippfehlern gesucht (je etwa 2 ms); danach zählen nur noch genaue Namen
MAX_LINE = 300  # längere Zeilen sind keine Karte
MTG_LINE = re.compile(r"^\s*(\d{1,4})\s*x?\s+(.+?)\s*(?:\([A-Za-z0-9]{2,6}\)\s*[\w★-]*)?\s*(?:\*[A-Z]+\*)?\s*(?:\[.*?\])?\s*(?:\^.*?\^)?\s*$")


class Catalog:
    def __init__(self):
        data = json.loads((DATA / "cards.json").read_text(encoding="utf-8"))
        # Bildadresse je Druck: Bilder werden erst beim ersten Anzeigen geladen und dann lokal behalten
        self.img_url = {c["id"]: c["img"] for c in data["mtg"]}
        self.date = data.get("date")  # Stand der Kartendaten; ältere Dateien haben keinen
        self.mtg = {}
        # Bild pro Name: normaler Druck vor Promo/Vollbild/Showcase, bei Gleichstand der neueste
        prints = sorted(sorted(data["mtg"], key=lambda c: c.get("released", ""), reverse=True), key=lambda c: c.get("rank", 0))
        for c in prints:
            self.mtg.setdefault(c["name"], {"name": c["name"], "img": c["id"], "oracle_id": c["oracle_id"], "colors": c.get("colors", [])})
        de = data["de_names"]
        self.de_of = {}   # englischer Name -> deutscher Name
        self.by_de = {}   # deutscher Name (klein) -> englischer Name
        for e in self.mtg.values():
            if e["oracle_id"] in de:
                self.de_of[e["name"]] = de[e["oracle_id"]]
                self.by_de.setdefault(de[e["oracle_id"]].casefold(), e["name"])
        self.by_en = {n.casefold(): n for n in self.mtg}
        self.dcg = {}  # kommt erst mit set_dcg (Digimon-Liste wird bei Bedarf geladen, siehe digimon.py)

    def set_dcg(self, cards):
        self.img_url.update({c["id"]: c["img"] for c in cards})
        self.dcg = {c["number"]: {"name": c["name"], "img": c["id"], "number": c["number"], "colors": c.get("colors", [])} for c in cards}

    def mtg_card(self, name):
        e = self.mtg.get(name)
        return e and {"name": name, "de": self.de_of.get(name), "img": e["img"], "colors": e["colors"]}

    def resolve_mtg(self, raw, guesses):
        """Name -> englischer Name oder None. guesses: [n], so oft darf für diese Liste noch nach Tippfehlern gesucht werden."""
        n = raw.strip().split(" // ")[0].split(" / ")[0].strip()
        f = n.casefold()
        if f in self.by_en:
            return self.by_en[f]
        if f in self.by_de:
            return self.by_de[f]
        if guesses[0] <= 0 or len(f) >= 200:
            return None
        guesses[0] -= 1
        hit = process.extractOne(f, self.by_en.keys(), scorer=fuzz.ratio, score_cutoff=92)
        return self.by_en[hit[0]] if hit else None

    def parse(self, text, game=None):
        """-> (game, [(menge, schlüssel, bereich)], [nicht erkannte Zeilen])"""
        lines = [l for l in text.replace("\r", "").split("\n") if l.strip()]
        if not game:
            game = "dcg" if sum(any(n in self.dcg for n in DCG_NUM.findall(l[:MAX_LINE])) for l in lines) > len(lines) / 3 else "mtg"
        entries, unknown, section, guesses = {}, [], "main", [MAX_GUESS]
        for line in lines:
            line = " ".join(line[:MAX_LINE + 1].split())  # viele Leerzeichen hintereinander würden MTG_LINE sekundenlang aufhalten
            if len(line) > MAX_LINE:
                unknown.append(line[:120])
                continue
            s = SECTION.match(line)
            if s:
                word = s.group(1).lower()
                section = "side" if word in ("sideboard", "maybeboard", "considering", "companion") else None if word.startswith("token") else "cmd" if word == "commander" and game == "mtg" else "main"
                continue
            if section is None:  # Spielsteine gehören nicht zum Deck
                continue
            if game == "dcg":
                num = DCG_NUM.search(line.upper())
                qty = re.match(r"^\s*(\d{1,4})", line)
                if num and num.group(1) in self.dcg:
                    k = (num.group(1), section)
                    entries[k] = entries.get(k, 0) + (int(qty.group(1)) if qty else 1)
                else:
                    unknown.append(line.strip())
                continue
            m = MTG_LINE.match(line)
            # erst der ganze Rest der Zeile: „Hazmat Suit (Used)“ hat Klammern im Namen
            name = m and (self.by_en.get(line.partition(" ")[2].casefold()) or self.resolve_mtg(m.group(2), guesses))
            if name:
                k = (name, "cmd" if "[Commander" in line else section)  # Archidekt schreibt die Kategorie in eckige Klammern
                entries[k] = entries.get(k, 0) + int(m.group(1))
            else:
                unknown.append(line.strip())
        return game, [(q, k, s) for (k, s), q in entries.items()], unknown


if __name__ == "__main__":
    cat = Catalog()
    g, e, u = cat.parse("1x Sol Ring (cmm) 400 [Ramp]\n4 Blitzschlag\n2 Lightning Bolt (2X2) 117 *F*\n\nSIDEBOARD:\n1 Fable of the Mirror-Breaker // Reflection of Kiki-Jiki\n1 Gibtsnicht Karte")
    assert g == "mtg" and ("Lightning Bolt" in [k for _, k, _ in e]) and u == ["1 Gibtsnicht Karte"], (e, u)
    assert sum(q for q, k, s in e if k == "Lightning Bolt") == 6, e
    assert any(k.startswith("Fable") and s == "side" for _, k, s in e), e
    e = cat.parse("Commander\n1 Sol Ring\n\nDeck\n1 Lightning Bolt\n1x Counterspell (cmm) 1 [Commander{top}]")[1]
    assert {k: s for _, k, s in e} == {"Sol Ring": "cmd", "Lightning Bolt": "main", "Counterspell": "cmd"}, e
    cat.set_dcg([{"id": "dcg:" + n, "number": n, "name": n, "img": ""} for n in ("BT1-009", "BT1-010", "BT1-011")])
    g, e, u = cat.parse("4 Agumon BT1-010\n4 (BT1-009)\n2 Greymon BT1-011")
    assert g == "dcg" and len(e) == 3 and not u, (e, u)
    t0 = time.time(); assert len(cat.parse("1 Gibtsnicht\n" * 14000 + "9" * 9000 + " Opt", "mtg")[2]) == 14001 and time.time() - t0 < 5  # Unsinn hält die App nicht auf
    for bad in ("1 a" + " " * 9000 + "b", "1 " + "[" * 290, "1 " + "[^" * 140, "1 (a) *A* " * 28, "1 " + "a " * 140):
        t0 = time.time(); cat.parse(bad, "mtg"); assert time.time() - t0 < .5, bad[:20]
    t0 = time.time(); cat.parse("\n".join(f"1 Lightning Bolx{i % 10}" for i in range(20000)), "mtg"); assert time.time() - t0 < 6  # auch Treffer zählen
    assert cat.parse("1 Hazmat Suit (Used)\nCompanion\n1 Opt\nTokens\n1 Goblin")[1:] == ([(1, "Hazmat Suit (Used)", "main"), (1, "Opt", "side")], [])
    assert cat.parse("1 Opt (PLST) MH2-267")[0] == "mtg"
    print("Parser ok:", e)
