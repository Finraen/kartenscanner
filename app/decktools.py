"""Deck-Werkzeuge: Regeln prüfen und ähnliche Karten aus der eigenen Sammlung finden."""
import math, re
from collections import Counter
from lang import t

FORMATS = ("standard", "pioneer", "modern", "legacy", "vintage", "pauper", "commander")  # Reihenfolge = Stellen in details["legal"]
TYPES = ("Creature", "Planeswalker", "Battle", "Instant", "Sorcery", "Artifact", "Enchantment", "Land")
WORDS = {"seven": 7, "nine": 9}


def cost(x):
    """Manawert; ältere Kartendaten haben nur die Manakosten, dann daraus rechnen."""
    if x.get("cmc") is not None:
        return x["cmc"]
    return sum(int(s) if s.isdigit() else 0 if s in "XYZ" else 2 if s[0] == "2" else 1 for s in re.findall(r"\{([^}]+)\}", (x.get("mana") or "").split(" // ")[0]))


def main_type(x):
    front = (x.get("type") or "").split(" // ")[0]
    return next((k for k in TYPES if k in front), "")


def copies(x, normal):
    """Wie oft eine Karte ins Deck darf: Standardländer und Karten mit eigener Regel öfter als sonst."""
    text = x.get("text") or ""
    if (x.get("type") or "").startswith("Basic") or "any number of cards named" in text:
        return 999
    m = re.search(r"up to (\w+) cards named", text)
    return WORDS.get(m.group(1), normal) if m else normal


def check(game, cards, details, fmt="", commander=()):
    """cards: [(Schlüssel, Bereich, Menge)] -> [{level: ok|warn|error, text, cards: [Schlüssel]}]"""
    out = []
    add = lambda level, de, en, keys=(): out.append({"level": level, "text": t(de, en), "cards": list(keys)})
    total = Counter()
    for k, _, q in cards:
        total[k] += q
    info = lambda k: details.get(k, {})
    if game == "dcg":
        eggs = sum(q for k, _, q in cards if info(k).get("type") == "Digi-Egg")
        main = sum(q for _, s, q in cards if s == "main") - eggs
        add("ok" if main == 50 else "error", f"Hauptdeck: {main} von 50 Karten", f"Main deck: {main} of 50 cards")
        add("ok" if eggs <= 5 else "error", f"Digi-Eier: {eggs}, höchstens 5", f"Digi-Eggs: {eggs}, at most 5")
        limit = lambda k: int(m.group(1)) if (m := re.search(r"up to (\d+) copies", str(info(k).get("effect") or ""))) else 4
        many = [k for k, n in total.items() if n > limit(k)]
        add("error" if many else "ok", "Mehr als 4 von einer Karte" if many else "Höchstens 4 von jeder Karte", "More than 4 of one card" if many else "At most 4 of each card", many)
        add("warn", "Die Liste verbotener Digimon-Karten kennt die App nicht", "The app does not know the list of restricted Digimon cards")
        return out

    main, side = sum(q for _, s, q in cards if s == "main"), sum(q for _, s, q in cards if s == "side")
    known = any(info(k).get("legal") for k in total)
    if fmt == "commander":
        add("ok" if main == 100 else "error", f"{main} von 100 Karten", f"{main} of 100 cards")
        if not commander:
            add("warn", "Kein Commander gewählt. Leg ihn unter „Bearbeiten“ fest", "No commander chosen. Set it under “Edit”")
        else:
            odd = [k for k in commander if "Legendary" not in (info(k).get("type") or "") and "can be your commander" not in (info(k).get("text") or "")]
            if odd:
                add("error", "Das ist kein möglicher Commander", "This card cannot be a commander", odd)
            if all("ci" in info(k) for k in commander):
                allowed = {c for k in commander for c in info(k)["ci"]}
                wrong = [k for k in total if set(info(k).get("ci", "")) - allowed]
                add("error" if wrong else "ok", "Farben passen nicht zum Commander" if wrong else "Farben passen zum Commander",
                    "Colors do not match the commander" if wrong else "Colors match the commander", wrong)
        many = [k for k, n in total.items() if n > copies(info(k), 1)]
        add("error" if many else "ok", "Karten mehrfach im Deck" if many else "Jede Karte nur einmal", "Cards more than once in the deck" if many else "Every card only once", many)
    else:
        add("ok" if main >= 60 else "error", f"Hauptdeck: {main}, mindestens 60 Karten", f"Main deck: {main}, at least 60 cards")
        if side:
            add("ok" if side <= 15 else "error", f"Sideboard: {side}, höchstens 15 Karten", f"Sideboard: {side}, at most 15 cards")
        many = [k for k, n in total.items() if n > copies(info(k), 4)]
        add("error" if many else "ok", "Mehr als 4 von einer Karte" if many else "Höchstens 4 von jeder Karte", "More than 4 of one card" if many else "At most 4 of each card", many)
    if fmt in FORMATS and known:
        pos = FORMATS.index(fmt)
        status = lambda k: (info(k).get("legal") or " " * 9)[pos]
        banned, notin = [k for k in total if status(k) == "b"], [k for k in total if status(k) == "n"]
        limited = [k for k, n in total.items() if status(k) == "r" and n > 1]
        if banned:
            add("error", "In diesem Format verboten", "Banned in this format", banned)
        if notin:
            add("error", "In diesem Format nicht erlaubt", "Not legal in this format", notin)
        if limited:
            add("error", "Nur einmal erlaubt", "Allowed only once", limited)
        if not (banned or notin or limited):
            add("ok", "Alle Karten sind in diesem Format erlaubt", "All cards are legal in this format")
    elif fmt:
        add("warn", "Für verbotene Karten zuerst die Kartendaten aktualisieren (Einstellungen)", "Update the card data first to check for banned cards (settings)")
    return out


def _words(x, name=""):
    text = " ".join(str(x.get(k) or "") for k in ("text", "effect", "inherited")).replace(name, "~") if name else str(x.get("text") or x.get("effect") or "")
    return re.findall(r"\{[^}]+\}|[a-z]+", re.sub(r"\([^)]*\)", " ", text).lower())


_idf = {}


def _weights(game, details):
    """Seltene Wörter zählen mehr als „the“ oder „you“. Einmal je Spiel über alle Kartentexte gerechnet."""
    if _idf.get(game, (None,))[0] is not details:
        n = Counter(w for x in details.values() for w in set(_words(x)))
        _idf[game] = (details, {w: math.log(len(details) / c) for w, c in n.items()})
    return _idf[game][1]


def similar(game, key, pool, details, colors, limit=6):
    """Karten aus `pool`, die etwas Ähnliches tun wie `key`: gleicher Kartentyp, passende Farben, ähnlicher Text und Preis im Spiel."""
    x = details.get(key)
    if not x:
        return []
    idf = _weights(game, details)
    vec = lambda k: {w: (1 + math.log(n)) * idf.get(w, 0) for w, n in Counter(_words(details[k], k.split(",")[0])).items()}
    kind = (lambda y: "Spell" if main_type(y) in ("Instant", "Sorcery") else main_type(y)) if game == "mtg" else lambda y: y.get("type")
    size = (lambda y: cost(y)) if game == "mtg" else lambda y: y.get("level") or y.get("cost") or 0
    a = vec(key)
    na = math.sqrt(sum(v * v for v in a.values())) or 1
    hits = []
    for k in pool:
        y = details.get(k)
        if k == key or not y or kind(y) != kind(x) or (game == "mtg" and set(y.get("ci", "")) - set(colors)):
            continue
        b = vec(k)
        nb = math.sqrt(sum(v * v for v in b.values())) or 1
        score = .75 * sum(v * b.get(w, 0) for w, v in a.items()) / na / nb + .25 / (1 + abs(float(size(x) or 0) - float(size(y) or 0)))
        hits.append((score, k))
    return [k for s, k in sorted(hits, reverse=True)[:limit] if s > .3]


if __name__ == "__main__":
    import lang
    lang.current = lambda: "de"
    D = {"Boss": {"type": "Legendary Creature — Elf", "ci": "G", "legal": "LLLLLLL", "text": ""},
         "Forest": {"type": "Basic Land — Forest", "ci": "G", "legal": "LLLLLLL"},
         "Bolt": {"type": "Instant", "ci": "R", "legal": "nnLLrbL", "mana": "{R}", "text": "Bolt deals 3 damage to any target."},
         "Shock": {"type": "Instant", "ci": "R", "legal": "LLLLLLL", "mana": "{R}", "text": "Shock deals 2 damage to any target."},
         "Opt": {"type": "Instant", "ci": "U", "legal": "LLLLLLL", "mana": "{U}", "text": "Scry 1. Draw a card."},
         "Rats": {"type": "Creature — Rat", "ci": "B", "text": "A deck can have any number of cards named Rats."},
         "Zwerge": {"type": "Creature", "ci": "R", "text": "A deck can have up to seven cards named Zwerge."}}
    errors = lambda *a, **k: {(e["text"], *e["cards"]) for e in check("mtg", *a, **k) if e["level"] == "error"}
    assert errors([("Boss", "main", 1), ("Forest", "main", 99)], D, "commander", ["Boss"]) == set()
    assert errors([("Boss", "main", 1), ("Forest", "main", 97), ("Bolt", "main", 2)], D, "commander", ["Boss"]) == {
        ("Farben passen nicht zum Commander", "Bolt"), ("Karten mehrfach im Deck", "Bolt")}
    assert errors([("Rats", "main", 40), ("Zwerge", "main", 7), ("Bolt", "main", 13)], D, "pauper") == {("Mehr als 4 von einer Karte", "Bolt"), ("In diesem Format verboten", "Bolt")}
    assert ("Nur einmal erlaubt", "Bolt") in errors([("Bolt", "main", 2)], D, "vintage")
    assert [e["level"] for e in check("dcg", [("A", "main", 50), ("E", "main", 5)], {"A": {"effect": "You can include up to 50 copies"}, "E": {"type": "Digi-Egg"}})] == ["ok", "ok", "error", "warn"]
    assert cost({"mana": "{X}{2}{U}{U/R}{2/W} // {R}"}) == 6 and cost({"cmc": 0, "mana": "{5}"}) == 0
    assert similar("mtg", "Bolt", ["Shock", "Opt", "Rats"], D, "RU")[0] == "Shock" and "Rats" not in similar("mtg", "Bolt", ["Rats"], D, "RB")
    print("decktools ok")
