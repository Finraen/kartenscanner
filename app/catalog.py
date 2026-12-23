"""Kartenkatalog (aus data/cards.json) und Decklisten-Parser für Moxfield, Archidekt, digimoncard.io u. a."""
import json, re
from pathlib import Path
from rapidfuzz import fuzz, process

DATA = Path(__file__).resolve().parent.parent / "data"
DCG_NUM = re.compile(r"\b([A-Z]{1,4}\d{0,2}-\d{3})\b")
SECTION = re.compile(r"^\s*(?://\s*)?(sideboard|maybeboard|commander|companion|deck|mainboard|main|considering|tokens?)\s*:?\s*(?:\(\d+\))?\s*$", re.I)
# "4 Lightning Bolt", "4x Lightning Bolt (2X2) 117 *F*", "1x Sol Ring (cmm) 400 [Ramp] ^Have^"
MTG_LINE = re.compile(r"^\s*(\d+)\s*x?\s+(.+?)\s*(?:\([A-Za-z0-9]{2,6}\)\s*[\w★-]*)?\s*(?:\*[A-Z]+\*)?\s*(?:\[.*?\])?\s*(?:\^.*?\^)?\s*$")


class Catalog:
    def __init__(self):
        data = json.loads((DATA / "cards.json").read_text(encoding="utf-8"))
        # Bildadresse je Druck: Bilder werden erst beim ersten Anzeigen geladen und dann lokal behalten
        self.img_url = {c["id"]: c["img"] for c in data["mtg"]}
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

    def resolve_mtg(self, raw):
        n = raw.strip().split(" // ")[0].split(" / ")[0].strip()
        f = n.casefold()
        if f in self.by_en:
            return self.by_en[f]
        if f in self.by_de:
            return self.by_de[f]
        hit = process.extractOne(f, self.by_en.keys(), scorer=fuzz.ratio, score_cutoff=92)
        return self.by_en[hit[0]] if hit else None

    def parse(self, text, game=None):
        """-> (game, [(menge, schlüssel, bereich)], [nicht erkannte Zeilen])"""
        lines = [l for l in text.replace("\r", "").split("\n") if l.strip()]
        if not game:
            game = "dcg" if sum(bool(DCG_NUM.search(l)) for l in lines) > len(lines) / 3 else "mtg"
        entries, unknown, section = {}, [], "main"
        for line in lines:
            s = SECTION.match(line)
            if s:
                section = "side" if s.group(1).lower() in ("sideboard", "maybeboard", "considering") else "main"
                continue
            if game == "dcg":
                num = DCG_NUM.search(line.upper())
                qty = re.match(r"^\s*(\d+)", line)
                if num and num.group(1) in self.dcg:
                    k = (num.group(1), section)
                    entries[k] = entries.get(k, 0) + (int(qty.group(1)) if qty else 1)
                else:
                    unknown.append(line.strip())
                continue
            m = MTG_LINE.match(line)
            name = m and self.resolve_mtg(m.group(2))
            if name:
                k = (name, section)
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
    cat.set_dcg([{"id": "dcg:" + n, "number": n, "name": n, "img": ""} for n in ("BT1-009", "BT1-010", "BT1-011")])
    g, e, u = cat.parse("4 Agumon BT1-010\n4 (BT1-009)\n2 Greymon BT1-011")
    assert g == "dcg" and len(e) == 3 and not u, (e, u)
    print("Parser ok:", e)
