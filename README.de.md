<p align="center">
  <img src="docs/logo.svg" width="112" alt="Kartenscanner-Logo">
</p>

<h1 align="center">Kartenscanner</h1>

<p align="center">
  <b>Karte unters Handy legen, fertig.</b><br>
  Scannt Magic- und Digimon-Karten und verwaltet deine Sammlung und Decks am PC.<br>
  Kostenlos für Windows, auf Deutsch und Englisch. Ohne Konto, ohne Cloud.
</p>

<p align="center">
  <a href="README.md">English</a> · <b>Deutsch</b>
</p>

<p align="center">
  <a href="../../releases/latest"><b>Herunterladen</b></a> ·
  <a href="docs/kartenscanner.mp4">Video mit Ton (20 s)</a> ·
  <a href="LIESMICH.txt">Anleitung</a> ·
  <a href="LIZENZEN.md">Lizenzen</a>
</p>

![Karten werden unters Handy gelegt und erscheinen am PC, danach Sammlung und Deck mit Kaufliste](docs/demo.gif)

## So funktioniert's

1. Handy in eine Halterung über die Karte legen und den QR-Code am PC scannen. Auf dem Handy musst du nichts installieren, die Scanseite läuft im Browser.
2. Karten nacheinander hinlegen. Das Handy merkt selbst, wann eine neue Karte liegt, und schickt sie an den PC.
3. Der PC vergleicht das Bild mit fast 50.000 Magic-Drucken und liest den Namen mit, auf Deutsch und Englisch. Ist er unsicher, markiert er die Karte zum Nachsehen.

Ein Deck mit 100 Karten ist so in ein paar Minuten drin.

![Scan-Ansicht am PC mit fünf erkannten Karten](docs/scannen.png)

## Was du damit machen kannst

### Sammlung mit Preisen

Zu jeder Karte steht der Cardmarket-Preis, einmal am Tag aktualisiert (30-Tage-Schnitt). Du kannst suchen, nach Typ, Kosten, Preis und Lagerort filtern und Karten auch von Hand eintragen. Die App merkt sich jeden Tag den Wert und zeigt, was gestiegen oder gefallen ist.

Dazu gibt es eine Wunschliste mit Wunschpreis, eine Liste übriger Karten und einen Abgleich mit Freunden: Jeder speichert seine Tauschdatei, die App zeigt, wer was für den anderen hat. Die Sammlung lässt sich als CSV speichern und einlesen.

![Sammlung mit Cardmarket-Preisen](docs/sammlung.png)

### Edition und Foil

Bei Magic-Karten liest die App auch Set-Kürzel und Sammlernummer unten auf der Karte und nimmt dann den Preis genau dieses Drucks. In meinem Test mit 124 Scans klappte das bei 94 %. Kann sie die Zeile nicht lesen, bleibt die Edition offen und es zählt der günstigste Druck. Foils erkennt sie am Stern neben dem Set-Kürzel, übersieht ihn aber manchmal. Foil lässt sich am Handy und am PC umschalten, die Edition in der Kartenansicht von Hand wählen.

### Decks und was noch fehlt

Decklisten aus Moxfield, Archidekt oder digimoncard.io fügst du einfach als Text ein, bei Archidekt reicht auch der Link. Du siehst, was du schon hast, was fehlt und was es kostet. Die fehlenden Karten kopierst du mit einem Klick als Liste für Cardmarket. Ein Deck, das schon auf dem Tisch liegt, kannst du auch direkt scannen.

Decks kannst du ändern, auf Formatregeln prüfen, auswerten, mit einer Testhand ausprobieren, mit dem Scanner nachzählen und als Bild speichern.

![Deck mit fehlenden Karten](docs/deck.png)

<table>
  <tr>
    <td><img src="docs/decks.png" alt="Deckübersicht"></td>
    <td><img src="docs/vergleich.png" alt="Vergleich zweier Decks"></td>
  </tr>
  <tr>
    <td>Alle Decks auf einen Blick: Jedes Kästchen ist eine Karte, gedimmt heißt fehlt.</td>
    <td>Precon umbauen: welche Karten rein müssen und welche zurück in die Sammlung gehen.</td>
  </tr>
</table>

### Am Handy

Beim Scannen siehst du Preis und Anzahl, die du schon hast. Teure Karten leuchten und klingen anders. Auf Wunsch zeigt das Handy groß an, auf welchen Stapel eine Karte gehört: nach Farbe, Preis, fehlt in einem Deck oder doppelt. Die letzte Karte nimmst du mit einem Tipp zurück. Sammlung und Decks kannst du am Handy auch ansehen, solange die App am PC läuft und beide im selben WLAN sind.

### Digimon

Am Anfang ist nur Magic eingeschaltet. Über den Regler oben rechts stellst du auf nur Digimon oder beides um. Die App lädt dann einmal die Kartenliste von DigimonCard.io.

### Sprache

Auf einem deutschen Windows startet die App auf Deutsch, sonst auf Englisch. Umstellen kannst du das in denselben Einstellungen, die Handyseite zieht mit. Deutsche und englische Karten erkennt sie in beiden Sprachen.

## Installieren

1. Unter [Releases](../../releases/latest) die Datei `Kartenscanner-x.y.z-windows.zip` laden und komplett entpacken.
2. `Kartenscanner.exe` starten. Meldet sich SmartScreen, auf "Weitere Informationen" und "Trotzdem ausführen" klicken. Fragt die Firewall, "Zulassen" wählen, sonst findet das Handy den PC nicht.
3. In der App auf "Scannen" gehen und den QR-Code mit dem Handy öffnen.

Alles Weitere, auch die Zertifikatswarnung am Handy und Updates, steht in der [LIESMICH.txt](LIESMICH.txt).

| | |
|---|---|
| PC | Windows 10 oder 11 (64 Bit), rund 1 GB Platz. Eine Grafikkarte (AMD, NVIDIA, Intel) macht die Erkennung schneller, ist aber keine Pflicht. |
| Handy | Mit Kamera, im selben WLAN wie der PC. Getestet ist das iPhone. Android mit Chrome sollte genauso gehen, ist aber noch nicht ausprobiert. |
| Internet | Für Kartenbilder und Preise. Fotos, Sammlung und Decks bleiben auf deinem PC. |

## Datenschutz und Sicherheit

Es gibt kein Konto, kein Tracking und keinen Server von mir. Fotos, Sammlung und Decks bleiben auf deinem PC. Die App lädt nur herunter:

| Von | Was | Wann |
|---|---|---|
| Cardmarket | komplette Preisliste | einmal am Tag beim Start, abschaltbar; beim allerersten Start erst nach der Einrichtungshilfe |
| GitHub | Nummer der neuesten Version | beim Start, gleicher Schalter |
| Scryfall, DigimonCard.io | Kartenbilder | wenn eine Karte zum ersten Mal angezeigt wird |
| Scryfall, DigimonCard.io | Kartenlisten | wenn du neue Karten lädst oder Digimon einschaltest |
| Archidekt | ein Deck | wenn du seinen Link einfügst |

Wie bei jedem Download sehen diese Dienste deine IP-Adresse und den Namen samt Version der App, bei Bildern auch, um welche Karte es geht.

Das Handy braucht den Schlüssel aus dem QR-Code, ohne ihn beantwortet der PC keine Anfrage. Mit ihm kann es scannen und die Sammlung ansehen, sie aber nicht ändern. Alles andere geht nur am PC selbst. Die Verbindung ist verschlüsselt. Scan-Fotos werden nach 60 Tagen gelöscht.

## Hilfe und Updates

Das hier ist ein Hobbyprojekt, Antworten und Updates können also dauern. Fehler gefunden oder eine Idee? Schreib ein [Issue](../../issues), auf Deutsch oder Englisch. Karten aus neuen Sets lädst du in den Einstellungen mit "Neue Karten laden" nach.

## Halterung

Das Handy muss waagerecht mit der Kamera nach unten etwa 15 bis 20 cm über der Karte liegen. Dafür taugt jede stabile Halterung.

Wer einen 3D-Drucker hat: In [`hardware/v2`](hardware/v2) liegt eine eigene Halterung für das iPhone 17 Pro. Sie braucht keine Stützen, hat einen Schacht für Karten mit und ohne Hülle, und die Säulen lassen sich im Sockel verstauen. Für andere Handys misst du in den Einstellungen unter "Halterung für dein Handy" nach und speicherst eine passende Platte. Ausprobiert ist bisher nur das iPhone 17 Pro. Druckhinweise stehen in [DRUCKEN.md](hardware/v2/DRUCKEN.md).

![3D-Halterung von vorne und hinten](docs/halterung.png)

## Selbst bauen

Du brauchst Python 3.14, Node.js 26 und Windows.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
cd app\web; npm install; npm run build; cd ..\..
```

Kartendaten laden und den Bildindex bauen. Die Bilder sind mehrere GB groß, das dauert eine Weile:

```powershell
.venv\Scripts\python app\fetch_data.py meta
.venv\Scripts\python app\fetch_data.py details
.venv\Scripts\python app\fetch_data.py images all
.venv\Scripts\python app\recognize.py build
```

`meta` schreibt die Magic-Daten nach `data/cards.json` und die Digimon-Liste nach `data/digimon.json`. Die Digimon-Liste kommt nicht ins Release-ZIP, die App lädt sie bei Bedarf selbst (siehe unten).

Das Bildmodell `data/models/dinov2_small.onnx` ist ein ONNX-Export von [DINOv2 ViT-S/14](https://github.com/facebookresearch/dinov2) (Apache 2.0).

| Befehl | Wofür |
|---|---|
| `Kartenscanner starten.cmd` | App aus dem Quellcode starten |
| `.venv\Scripts\python build_exe.py` | EXE bauen (`dist/`) |
| `.venv\Scripts\python build_release.py` | ZIP für andere PCs bauen (`release/`) |
| `.venv\Scripts\python app\bench.py` | Prüfstand für die Erkennung, braucht eigene Scans in `data/scans` |

| Datei | Aufgabe |
|---|---|
| `app/main.py` | Start und App-Fenster (WebView2) |
| `app/server.py` | FastAPI: PC-Oberfläche auf 127.0.0.1:8765, Handyseite per HTTPS auf Port 8443 |
| `app/recognize.py` | Erkennung: DINOv2-Bildvergleich, RapidOCR, Kartensuche im Bild |
| `app/digimon.py` | Digimon-Kartenliste von DigimonCard.io laden und speichern |
| `app/catalog.py`, `app/prices.py`, `app/db.py` | Katalog und Decklisten, Cardmarket-Preise, SQLite |
| `app/edition.py`, `app/decktools.py` | Set-Kürzel, Nummer und Foil; Formatregeln, Auswertung und Testhand |
| `app/transfer.py`, `app/update.py` | CSV- und Tauschdateien; neue Karten laden und Hinweis auf neue Versionen |
| `app/safe.py` | Grenzen für Downloads sowie Schlüssel und Zertifikate |
| `app/lang.py`, `app/web/src/i18n.ts` | Sprache: jeder Text steht auf Deutsch und Englisch direkt nebeneinander |
| `app/static/scan.html` | Handyseite mit Kamera, Rahmen und Auto-Scan |
| `app/static/view.html` | Sammlung und Decks am Handy ansehen |
| `app/web/` | PC-Oberfläche (React und Vite) |

## Lizenz und Rechte

Copyright (c) 2026 Finraen. Der Code steht unter der [MIT-Lizenz](LICENSE).

Idee, Tests und Entscheidungen von Finraen, programmiert zusammen mit Claude (KI von Anthropic).

Karten, Kartenbilder und Spielnamen gehören nicht zu diesem Projekt: Magic: The Gathering gehört Wizards of the Coast, das Digimon Card Game gehört Bandai. Kartendaten und Bilder kommen von [Scryfall](https://scryfall.com) und [DigimonCard.io](https://digimoncard.io) ([API-Dokumentation](https://digimoncard.io/api-documentation)), die Preise von [Cardmarket](https://www.cardmarket.com). Danke an alle drei.

Das Release-ZIP enthält keine Kartenbilder und keine Digimon-Kartenliste. Die App lädt beides bei Bedarf direkt von der Quelle und hält die Anfragegrenze von DigimonCard.io ein.

Alle verwendeten Programme, Modelle und Schriften mit ihren Lizenzen stehen in [LIZENZEN.md](LIZENZEN.md).

> Kartenscanner is unofficial Fan Content permitted under the Fan Content Policy. Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC.
