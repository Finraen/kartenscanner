"""Erkennung: Bild-Fingerabdruck (DINOv2, ONNX/DirectML) + OCR (RapidOCR) für Name, Sprache, Digimon-Nummer.

python app/recognize.py build        -> Index aus data/img bauen
python app/recognize.py query BILD   -> eine Karte erkennen
"""
import functools, json, re, sys, threading, time, unicodedata
from pathlib import Path
import cv2
import numpy as np
import onnxruntime as ort
from rapidfuzz import fuzz, process
import safe

DATA = Path(__file__).resolve().parent.parent / "data"
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)
CARD_W, CARD_H = 488, 680  # Scryfall "normal"; alle Bilder werden darauf normiert
VEC = 384  # Zahlen je Bild (DINOv2 small)
DE_TYPE_WORDS = ("kreatur", "spontanzauber", "hexerei", "verzauberung", "artefakt", "standardland", "legendar")
# BT1-010, EX10-074, Starter ST14-08; bis 4 Ziffern, weil das Seltenheits-Symbol dahinter oft als 0 gelesen wird („BT9-1090“)
DCG_NUM = re.compile(r"([A-Z]{1,4}\d{0,2})\s?-\s?(\d{2,4})")


# Höhen (Anteil der Kartenhöhe), an denen die Titelzeile gelesen wird, wenn der erste Versuch danebenlag
TITLE_ROWS = ((0, .07), (.015, .075), (.03, .09), (.045, .105), (.06, .12), (.03, .12))

_CLAHE = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))


def norm(t):
    """OCR verliert Umlaute, Satzzeichen und Leerzeichen -> vor dem Vergleich alles entfernen."""
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(ch for ch in t if ch.isalnum() and not unicodedata.combining(ch))


def _session():
    providers = [p for p in ("DmlExecutionProvider", "CPUExecutionProvider") if p in ort.get_available_providers()]
    return ort.InferenceSession(str(DATA / "models" / "dinov2_small.onnx"), providers=providers)


def art_region(card_bgr):
    """Bildbereich ohne Titel/Regeltext -> sprachunabhängig (DE und EN haben dasselbe Artwork)."""
    c = cv2.resize(card_bgr, (CARD_W, CARD_H))
    return c[int(CARD_H * .10):int(CARD_H * .56), int(CARD_W * .07):int(CARD_W * .93)]


def _prep(card_bgr):
    a = cv2.cvtColor(cv2.resize(art_region(card_bgr), (224, 224), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
    return ((a.astype(np.float32) / 255 - MEAN) / STD).transpose(2, 0, 1)


def embed(sess, cards_bgr):
    out = sess.run(None, {sess.get_inputs()[0].name: np.stack([_prep(c) for c in cards_bgr])})[0]
    v = out[:, 0, :]  # CLS-Token
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def imread(path):
    """Bild oder None. Nicht cv2.imread: das scheitert unter Windows an Umlauten im Ordnernamen."""
    try:
        return cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
    except (OSError, cv2.error):
        return None


def read_learned(folder):
    """Gelernte Vorbilder (learned.npy + learned_ids.json) -> (Vektoren, Kennungen). Kaputtes zählt wie nichts gelernt; die Dateien
    können aus einem anderen Ordner übernommen sein."""
    try:
        ids = json.loads((folder / "learned_ids.json").read_text(encoding="utf-8"))
        v = np.load(folder / "learned.npy", mmap_mode="r")  # mmap: eine erfundene Größe im Dateikopf belegt keinen Speicher
        if v.ndim == 2 and v.shape[1] == VEC and v.dtype.kind == "f" and isinstance(ids, list) and all(isinstance(i, str) for i in ids):
            n = min(len(v), len(ids), 100_000)
            v = np.array(v[:n], np.float32)
            if np.all(np.abs(np.linalg.norm(v, axis=1) - 1) < .01):  # NaN fällt hier auch durch
                return v, ids[:n]
    except (OSError, ValueError, EOFError, RecursionError):
        pass
    return np.zeros((0, VEC), np.float32), []


def write_learned(folder, vecs, ids):
    safe.write(folder / "learned.npy", lambda f: np.save(f, vecs.astype(np.float16)))
    safe.write_json(folder / "learned_ids.json", ids)


def build():
    sess = _session()
    files = sorted((DATA / "img").glob("*.jpg"))
    ids, vecs, batch, bids = [], [], [], []
    t = time.time()
    for i, f in enumerate(files, 1):
        img = imread(f)
        if img is None:
            continue
        batch.append(img); bids.append(f.stem.replace("_", ":", 1))
        if len(batch) == 64 or i == len(files):
            vecs.append(embed(sess, batch).astype(np.float16)); ids += bids; batch, bids = [], []
        if i % 2000 == 0:
            print(i, "/", len(files), f"{time.time() - t:.0f}s", flush=True)
    np.save(DATA / "index.npy", np.concatenate(vecs))
    (DATA / "index_ids.json").write_text(json.dumps(ids))
    print("Index:", len(ids), "Karten", f"{time.time() - t:.0f}s")


def _locked(f):
    """DirectML verträgt keine gleichzeitigen Aufrufe derselben Sitzung (falsche Werte oder Absturz) -> immer nur einer."""
    @functools.wraps(f)
    def g(self, *a, **k):
        with self._lock:
            return f(self, *a, **k)
    return g


class Recognizer:
    def __init__(self):
        from rapidocr_onnxruntime import RapidOCR
        self._lock = threading.RLock()
        self.sess = _session()
        self.ocr = RapidOCR()
        self.vecs = np.load(DATA / "index.npy").astype(np.float32)
        self.ids = json.loads((DATA / "index_ids.json").read_text())
        n = min(len(self.vecs), len(self.ids))  # nach abgebrochenem Kartendaten-Update kann eine der Dateien länger sein
        self.vecs, self.ids = self.vecs[:n], self.ids[:n]
        data = json.loads((DATA / "cards.json").read_text(encoding="utf-8"))
        self.cards = {c["id"]: c for c in data["mtg"]}
        self.de = data["de_names"]
        # Namensliste für OCR-Fallback, falls das Artwork nicht unter den Top-Treffern ist
        # Schlüssel schon normiert: die Suche über alle Namen dauert so ~3 ms statt ~85 ms
        self.mtg_names = {}
        for c in data["mtg"]:
            self.mtg_names.setdefault(norm(c["name"]), (c["name"], "EN"))
            if c["oracle_id"] in self.de:
                self.mtg_names.setdefault(norm(self.de[c["oracle_id"]]), (c["name"], "DE"))
        self.dcg_by_num, self.dcg_by_name = {}, {}
        self.mtg_id = {}
        for c in data["mtg"]:
            self.mtg_id.setdefault(c["name"], c["id"])
        # Gelernte Vorbilder (eigene Fotos) werden einfach an den Index gehängt
        self.learned, self.learned_ids = read_learned(DATA)
        self.vecs = np.concatenate([self.vecs, self.learned])
        self.ids = self.ids + self.learned_ids
        self.games = {"mtg"}
        self.set_games(self.games)

    @_locked
    def set_dcg(self, cards):
        """Digimon-Liste nachreichen (wird erst bei Bedarf geladen). Ohne sie bleiben die Digimon-Zeilen im Index stumm."""
        for c in cards:
            self.cards[c["id"]] = c
        self.dcg_by_num = {c["number"]: c for c in cards}
        self.dcg_by_name = {}  # Name -> Zeilen im Index (alle Drucke), für die Namenssuche ohne lesbare Nummer
        for i, cid in enumerate(self.ids):
            c = self.cards.get(cid)
            if c and c["game"] == "dcg":
                self.dcg_by_name.setdefault(c["name"], []).append(i)
        self.set_games(self.games)

    @_locked
    def set_games(self, games):
        """Nur diese Spiele erkennen (Einstellung): andere Karten fallen aus dem Bildvergleich und den Text-Rückfällen."""
        self.games = set(games)
        if "dcg" in self.games and not self.dcg_by_num:
            self.games.discard("dcg")  # Liste noch nicht da: so lange nur Magic
        if not self.games:
            self.games = {"mtg"}
        self.allow = np.array([i in self.cards and self.cards[i]["game"] in self.games for i in self.ids])

    @_locked
    def embed(self, cards_bgr):
        return embed(self.sess, cards_bgr)

    @_locked
    def learn(self, card_bgr, game, key, max_per_card=5):
        """Eigenes Foto als zusätzliches Vorbild für eine Karte speichern – hilft bei Hüllen, Licht und Sonderdrucken."""
        cid = f"dcg:{key}" if game == "dcg" else self.mtg_id.get(key)
        if not cid or cid not in self.cards or self.learned_ids.count(cid) >= max_per_card:
            return False
        v = embed(self.sess, [cv2.resize(card_bgr, (CARD_W, CARD_H))]).astype(np.float32)
        self.vecs, self.learned = np.concatenate([self.vecs, v]), np.concatenate([self.learned, v])
        self.ids.append(cid); self.learned_ids.append(cid)
        self.allow = np.append(self.allow, True)
        write_learned(DATA, self.learned, self.learned_ids)
        return True

    def _text(self, img):
        res, _ = self.ocr(img)
        return [r[1] for r in res or []]

    text = _locked(_text)  # für edition.py, von außerhalb der Erkennung

    def _lines(self, imgs):
        """Nur Texterkennung ohne Textsuche – ~40 ms statt ~0,8 s für eine bekannte Zeile."""
        res, _ = self.ocr.text_recognizer(imgs)
        return [r[0] for r in res or []]

    def _line(self, img):
        return next(iter(self._lines([img])), "")

    prep_embed = True  # Kontrastausgleich auch vor dem Bildvergleich – Prüfstand: Stress 137 -> 156 von 205, echte Karten 41/41
    prep_ocr = True    # Kontrastausgleich vor der Texterkennung – Prüfstand: dunkel 34 -> 41, Spiegelung 32 -> 40 von 41

    @staticmethod
    def equalize(card):
        """Weißabgleich (Grauwelt) + lokaler Kontrastausgleich auf der Helligkeit – gegen Dämmerlicht, Farbstich und Schatten."""
        f = card.astype(np.float32)
        f *= f.reshape(-1, 3).mean(0).mean() / np.maximum(f.reshape(-1, 3).mean(0), 1)
        lab = cv2.cvtColor(np.clip(f, 0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB)
        lab[..., 0] = _CLAHE.apply(lab[..., 0])
        return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)

    @staticmethod
    def sharpness(card):
        """Schärfe unabhängig von der Helligkeit: Laplace-Varianz nach Kontrastausgleich (echte Scans ≥ 79, unscharfe ≤ 64)."""
        return float(cv2.Laplacian(_CLAHE.apply(cv2.cvtColor(card, cv2.COLOR_BGR2GRAY)), cv2.CV_64F).var())

    @_locked
    def recognize(self, card_bgr, k=8):
        t = time.time()
        card = cv2.resize(card_bgr, (CARD_W, CARD_H))
        sharp = self.sharpness(card)
        eq = self.equalize(card) if (self.prep_embed or self.prep_ocr) else card
        sims = np.where(self.allow, self.vecs @ embed(self.sess, [eq if self.prep_embed else card])[0], -1.0)
        if self.prep_ocr:
            card = eq
        top = np.argsort(-sims)[:k]
        cands = [(self.cards[self.ids[i]], float(sims[i])) for i in top]
        best, score = cands[0]
        if best["game"] == "dcg":
            result = self._digimon(card, cands, sims)
            # Keine Digimon-Nummer gefunden: vielleicht ist es doch Magic (Bildvergleich lag knapp daneben) – Titel lesen
            if result["source"] == "bild" and "mtg" in self.games:
                m = self._mtg(card, cands)
                if m["source"] in ("ocr", "bild+ocr"):
                    result = m
        else:
            result = self._mtg(card, cands)
            # Oben auf Digimon-Karten steht ihr Typ (DIGIMON, OPTION, TAMER, DIGI-EGG) – wird der gelesen, ist es sicher Digimon
            dcg_word = any(w in norm(result["ocr"]) for w in ("digimon", "option", "tamer", "digiegg"))
            if (result["source"] == "bild" or dcg_word) and "dcg" in self.games:
                d = self._digimon(card, cands, sims)
                if d["source"] == "ocr-nummer" or dcg_word:
                    result = d
        if result["source"] == "bild":
            result = self._verify(card, cands, result)
        result["alternatives"] = list(dict.fromkeys(c["name"] for c, _ in cands if c["name"] != result.get("name")))[:3]
        mine = result.get("number") if result["game"] == "dcg" else result.get("name")
        keys = [(c["game"], c["number"] if c["game"] == "dcg" else c["name"]) for c, _ in cands]
        result["alt_keys"] = [list(k) for k in dict.fromkeys(keys) if k != (result["game"], mine)][:4]
        result["art_score"] = round(score, 3)
        result["sharp"] = round(sharp)
        result["ms"] = int((time.time() - t) * 1000)
        return result

    def _mtg(self, card, cands):
        row = lambda a, b: card[int(CARD_H * a):int(CARD_H * b), int(CARD_W * .04):int(CARD_W * .82)]
        title = self._line(row(.025, .105))
        texts = [title]
        options = {}
        for c, s in cands:
            if c["game"] != "mtg":
                continue
            options.setdefault(c["name"], (c["name"], "EN", c))
            if c["oracle_id"] in self.de:
                options.setdefault(self.de[c["oracle_id"]], (c["name"], "DE", c))
        match = lambda t: process.extractOne(t, options.keys(), scorer=fuzz.ratio, processor=norm) if t else None
        hit = match(title)
        if not hit or hit[1] < 70:
            # Ausschnitt verrutscht/unscharf: Titelzeile an mehreren Höhen lesen (~0,3 s) …
            texts += self._lines([row(a, b) for a, b in TITLE_ROWS])
            title, hit = max(((t, match(t)) for t in texts), key=lambda x: x[1][1] if x[1] else 0)
            if (not hit or hit[1] < 70) and max(len(norm(t)) for t in texts) >= 4:
                # … und nur wenn da Schrift ist, die Zeile richtig suchen (~0,5 s). Auf ein Quadrat gelegt, weil RapidOCR
                # den flachen Streifen sonst auf 3800 Pixel Breite aufbläst.
                top = np.zeros((CARD_W, CARD_W, 3), np.uint8)
                top[:int(CARD_H * .14)] = card[:int(CARD_H * .14)]
                boxes = sorted((r for r in self.ocr(top)[0] or [] if r[0][0][1] < CARD_H * .11), key=lambda r: r[0][0][0])
                texts.append(" ".join(r[1] for r in boxes))
                h = match(texts[-1])
                if h and (not hit or h[1] > hit[1]):
                    title, hit = texts[-1], h
        if hit and hit[1] >= 70:
            name, lang, c = options[hit[0]]
            source = "bild+ocr"
        else:
            hits = [(g, t) for t in texts if len(norm(t)) >= 6
                    and (g := process.extractOne(norm(t), self.mtg_names.keys(), scorer=fuzz.ratio, score_cutoff=80))]
            if hits:  # Artwork unbekannt/abweichend, aber Titel klar lesbar
                g, title = max(hits, key=lambda x: x[0][1])
                (name, lang), source = self.mtg_names[g[0]], "ocr"
            else:
                title = " ".join(texts)  # alles Gelesene behalten: daran erkennt recognize() eine Digimon-Karte
                c = cands[0][0]
                name, lang, source = c["name"], "?", "bild"
        if lang != "?" and self.de.get(next((c["oracle_id"] for c, _ in cands if c["name"] == name), ""), None) == name:
            # deutscher und englischer Name gleich (z. B. Eigennamen) -> Typzeile entscheidet
            typeline = norm(self._line(card[int(CARD_H * .55):int(CARD_H * .62), int(CARD_W * .04):int(CARD_W * .85)]))
            lang = "DE" if any(w in typeline for w in DE_TYPE_WORDS) else "EN"
        return {"game": "mtg", "name": name, "lang": lang, "ocr": title, "source": source}

    def _verify(self, card, cands, result):
        """Zweite Prüfstufe: markante Bildpunkte des Artworks gegen die Top-Kandidaten abgleichen (ORB + RANSAC).
        Gewinnt ein Kandidat deutlich (≥ 20 passende Punkte und 1,5× der Zweite), gilt er als bestätigt."""
        q = _features(card)
        scored, seen = [], set()
        for c, _ in cands:
            k = (c["game"], c.get("number") or c["name"])
            if k in seen:
                continue
            seen.add(k)
            img = imread(DATA / "img" / (c["id"].replace(":", "_") + ".jpg"))
            if img is not None:
                scored.append((_inliers(q, _features(cv2.resize(img, (CARD_W, CARD_H)))), c))
            if len(scored) == 5:
                break
        scored.sort(key=lambda x: -x[0])
        result["matches"] = scored[0][0] if scored else 0
        if scored and scored[0][0] >= 20 and (len(scored) == 1 or scored[0][0] >= 1.5 * max(scored[1][0], 1)):
            c = scored[0][1]
            result.update({"game": c["game"], "name": c["name"], "number": c.get("number"), "source": "bild+merkmal",
                           "lang": "EN" if c["game"] == "dcg" else (result.get("lang") if result.get("name") == c["name"] else "?")})
        return result

    def _numbers(self, texts):
        """Kartennummern im erkannten Text, die es im Katalog gibt (Schreibweise mit und ohne führende Null)."""
        found = []
        for a, b in DCG_NUM.findall(" ".join(texts).upper()):
            n = next((x for x in (f"{a}-{b}", f"{a}-{b[:3]}", f"{a}-{b[:2]}", f"{a}-{b.zfill(3)}") if x in self.dcg_by_num), None)
            if n:
                found.append(n)
        return found

    def _dcg_name(self, texts, sims):
        """Nummer unlesbar (Glanzkarte, rot auf dunkel), Name aber groß gedruckt: Namen suchen, unter seinen Drucken
        entscheidet der Bildvergleich. Nur sehr sichere Treffer, sonst bleibt es beim Bildvergleich."""
        best = None
        for t in texts:
            if len(norm(t)) < 5:
                continue
            hit = process.extractOne(t, self.dcg_by_name.keys(), scorer=fuzz.ratio, processor=norm)
            if hit and hit[1] >= 88 and (best is None or hit[1] > best[1]):
                best = hit
        if not best:
            return None
        rows = self.dcg_by_name[best[0]]
        return self.cards[self.ids[max(rows, key=lambda i: sims[i])]]

    def _digimon(self, card, cands, sims):
        # Nummer steht unten rechts; nicht gefunden (Foil, Spiegelung, schräger Ausschnitt) -> ganze Karte absuchen
        nums, full = self._numbers(self._text(card[int(CARD_H * .72):int(CARD_H * .95), int(CARD_W * .68):])), None
        if not nums:
            full = self._text(card)
            nums = self._numbers(full)
        num = nums[0] if nums else None
        named = None if num or not full else self._dcg_name(full, sims)
        if num:
            c, source = self.dcg_by_num[num], "ocr-nummer"
        elif named:
            c, source = named, "ocr-name"
        else:
            c, source = next((c for c, _ in cands if c["game"] == "dcg"), cands[0][0]), "bild"
        return {"game": "dcg", "name": c["name"], "number": c.get("number"), "lang": "EN", "ocr": " ".join(nums), "source": source}


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build()
    else:
        r = full_recognizer()
        print(json.dumps(r.recognize(cv2.imread(sys.argv[2])), ensure_ascii=False, indent=1))


SHARP_MIN = 70  # darunter ist das Bild unscharf: nicht raten, sondern neu auslösen


def is_card(r):
    if r.get("sharp", 999) < SHARP_MIN and r["source"] == "bild":
        return False
    # shortcut: feste Schwelle – nur Bildvergleich ohne OCR-Bestätigung erst ab 0.62 (echte Fehltreffer lagen bei ~0.55); mit dem Prüfstand nachjustieren
    return r["source"] != "bild" or r["art_score"] >= 0.62


def order_quad(p):
    """Vier Punkte -> oben links, oben rechts, unten rechts, unten links (wie sie im Bild liegen)."""
    p = np.float32(p).reshape(4, 2)
    s, d = p.sum(1), np.diff(p, axis=1).ravel()
    return np.float32([p[s.argmin()], p[d.argmin()], p[s.argmax()], p[d.argmax()]])


def find_card(img, min_area=.04, max_area=.9, ratio=(.62, .80)):
    """Kartenumriss (63:88, hoch oder quer) im Bild finden; None, wenn keiner da ist.
    Erst Helligkeitskanten (schwarzer Kartenrand gegen helles Fach), nur zur Not die Farbsättigung – die findet eher das ganze Fach.
    Gemessen wird am umschließenden Rechteck, weil die Kantenlinie oft nicht ganz geschlossen ist."""
    h, w = img.shape[:2]
    area = h * w
    ratio_lo, ratio_hi = ratio
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    for chan in (cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), hsv[..., 2], hsv[..., 1]):
        edges = cv2.dilate(cv2.Canny(cv2.GaussianBlur(chan, (5, 5), 0), 30, 90), None, iterations=2)
        cnts, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        cands = []
        for c in cnts:
            rect = cv2.minAreaRect(c)
            (rw, rh) = rect[1]
            if rw < 2 or rh < 2:
                continue
            ratio, ra = min(rw, rh) / max(rw, rh), rw * rh
            if ratio_lo < ratio < ratio_hi and min_area * area < ra < max_area * area and cv2.contourArea(c) > .55 * ra:
                cands.append((ra, rect))
        if cands:
            return order_quad(cv2.boxPoints(max(cands, key=lambda x: x[0])[1]))
    return None


def warp(img, quad, size):
    dst = np.float32([[0, 0], [size[0], 0], [size[0], size[1]], [0, size[1]]])
    return cv2.warpPerspective(img, cv2.getPerspectiveTransform(np.float32(quad).reshape(4, 2), dst), size)


def extract_card(img, quad=None, search=False):
    """Kartenbild aus dem Handy-Ausschnitt (mit den Ecken vom Handy entzerrt).
    search=True: darin zusätzlich die echte Karte suchen – für zu weit gesetzte Ecken. Nicht immer, weil ein großes
    Artwork mit Rahmen ebenfalls kartenförmig ist und sonst statt der Karte ausgeschnitten würde."""
    big = (CARD_W * 2, CARD_H * 2)
    if quad is not None and len(quad) == 8:
        img = warp(img, quad, big)
    q = find_card(img, min_area=.25, max_area=.9) if search else None
    return warp(img, q, (CARD_W, CARD_H)) if q is not None else cv2.resize(img, (CARD_W, CARD_H))


def recognize_scan(rec, img, quad=None):
    """Erkennung eines Handy-Scans: normaler Ausschnitt; nur wenn das unsicher ist, mit Kartensuche nachfassen
    und das bessere Ergebnis nehmen (Texterkennung bestätigt > höherer Bildvergleich). -> (Ergebnis, Kartenbild)"""
    # Im Schacht liegt jede Karte etwas anders: Rahmen um 10 % vergrößern und die Karte darin suchen.
    # 10 %, weil so das Fach selbst (Karte +24 % Fläche) nicht ganz hineinpasst und nicht als Karte gefunden wird;
    # min_area .45 schließt das Artwork aus (~25 % des Ausschnitts).
    card = None
    if quad is not None:
        q = np.float32(quad).reshape(4, 2)
        qe = np.clip(q.mean(0) + (q - q.mean(0)) * 1.10, 0, [img.shape[1] - 1, img.shape[0] - 1])
        big = warp(img, qe, (CARD_W * 2, CARD_H * 2))
        # enges Seitenverhältnis (Karte .716, Hülle .725): der innere Rahmen ohne Namenszeile (~.79) zählt nicht
        found = find_card(big, min_area=.45, max_area=.92, ratio=(.68, .76))
        # Umriss nicht gefunden (Karte ragt über den Bildrand): lieber mit Rand als mit abgeschnittener Namenszeile
        card = warp(big, found, (CARD_W, CARD_H)) if found is not None else cv2.resize(big, (CARD_W, CARD_H))
    searched = card is not None
    if card is None:
        card = extract_card(img, quad)
    r = rec.recognize(card)
    r["turn"] = 0
    if r["source"] == "bild":
        card2 = extract_card(img, quad, search=not searched)
        r2 = rec.recognize(card2)
        if (r2["source"] != "bild", r2["art_score"]) > (False, r["art_score"] + .02):
            r2["turn"] = 0
            return r2, card2
        if quad is not None:
            # Rahmen evtl. mit falscher Drehung eingerichtet: andere Ecke als „oben links“ probieren.
            # Nur ein vom Text bestätigtes Ergebnis zählt – der Bildvergleich allein findet gedreht gern Querformat-Karten.
            q = np.float32(quad).reshape(4, 2)
            for turn in (1, 3, 2):
                c3 = extract_card(img, np.roll(q, -turn, axis=0).flatten().tolist())
                r3 = rec.recognize(c3)
                if r3["source"] != "bild":
                    r3["turn"] = turn
                    return r3, c3
    return r, card


def full_recognizer():
    """Für Prüfstand und Werkzeuge: beide Spiele, Digimon-Liste aus data/digimon.json (falls vorhanden)."""
    import digimon
    r = Recognizer()
    d = digimon.load()
    if d:
        r.set_dcg(d["cards"])
    r.set_games(("mtg", "dcg"))
    return r


_ORB = cv2.ORB_create(nfeatures=1200)
_BF = cv2.BFMatcher(cv2.NORM_HAMMING)


def _features(card):
    g = _CLAHE.apply(cv2.cvtColor(art_region(card), cv2.COLOR_BGR2GRAY))
    return _ORB.detectAndCompute(g, None)


def _inliers(a, b):
    """Anzahl geometrisch passender Bildpunkte zwischen zwei Artworks (Verhältnistest + Homographie mit RANSAC)."""
    (ka, da), (kb, db) = a, b
    if da is None or db is None or len(ka) < 8 or len(kb) < 8:
        return 0
    good = [m for m, n in (p for p in _BF.knnMatch(da, db, k=2) if len(p) == 2) if m.distance < .75 * n.distance]
    if len(good) < 8:
        return 0
    src = np.float32([ka[m.queryIdx].pt for m in good]); dst = np.float32([kb[m.trainIdx].pt for m in good])
    _, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
    return int(mask.sum()) if mask is not None else 0
