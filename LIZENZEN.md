# Lizenzen und Rechte

[English](LICENSES.md)

## Kartenscanner

Copyright (c) 2026 Finraen, [MIT-Lizenz](LICENSE).

Das gilt für alles, was für dieses Projekt entstanden ist: Quellcode, Oberfläche, Logo, Texte und die 3D-Halterung in `hardware/`. Es gilt **nicht** für Karten, Kartenbilder, Kartentexte, Spielnamen und Preise. Die gehören anderen:

| Inhalt | Gehört | Grundlage |
|---|---|---|
| Magic: The Gathering (Karten, Bilder, Texte, Namen) | Wizards of the Coast LLC, Illustrationen teils den Künstlern | [Fan Content Policy](https://company.wizards.com/en/legal/fancontentpolicy) |
| Digimon Card Game (Karten, Bilder, Texte, Namen) | Bandai und die jeweiligen Rechteinhaber | Keine allgemeine Freigabe gefunden. Es liegt nichts davon als Bild oder Liste im Download, siehe unten. |
| Magic-Kartendaten und Bildabruf | [Scryfall](https://scryfall.com) | [API-Bedingungen](https://scryfall.com/docs/api) |
| Digimon-Kartendaten und Bildabruf | [DigimonCard.io](https://digimoncard.io) | [API-Dokumentation](https://digimoncard.io/api-documentation) |
| Decklisten per Link | [Archidekt](https://archidekt.com) | einzelner Abruf auf Klick |
| Preise | [Cardmarket](https://www.cardmarket.com) | öffentlicher Preis-Guide |

> Kartenscanner is unofficial Fan Content permitted under the Fan Content Policy. Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC.

Kartenscanner steht in keiner Verbindung zu Bandai, Scryfall, DigimonCard.io oder Cardmarket und wird von ihnen weder unterstützt noch geprüft. Die App ist kostenlos und muss es wegen der Fan Content Policy auch bleiben.

Digimon ist nach der Installation ausgeschaltet. Erst wenn du es einschaltest, lädt deine Installation die Kartenliste und die Bilder selbst von DigimonCard.io.

## Mitgelieferte Software

Die vollständigen Lizenztexte liegen als `LICENSES-THIRD-PARTY.txt` im Release-ZIP. `build_release.py` erzeugt die Datei bei jedem Bau neu.

| Baustein | Aufgabe | Lizenz |
|---|---|---|
| Python | Laufzeit | PSF-2.0 |
| FastAPI, Uvicorn, Starlette, Pydantic | Server | MIT, BSD-3-Clause |
| ONNX Runtime (DirectML) | Rechnen auf der Grafikkarte | MIT |
| DINOv2 ViT-S/14 | Bildmodell für den Kartenvergleich | Apache-2.0 |
| RapidOCR mit PP-OCR-Modellen von PaddleOCR | Texterkennung | Apache-2.0 |
| OpenCV | Karte im Foto finden | Apache-2.0, enthält FFmpeg (LGPL-2.1) |
| NumPy, SciPy | Rechnen | BSD-3-Clause |
| Shapely | Hilfspaket für Texterkennung und Halterung | BSD-3-Clause, enthält GEOS (LGPL-2.1) |
| trimesh, manifold3d | Halterung für andere Handys berechnen | MIT, Apache-2.0 |
| Pillow | Bilder | MIT-CMU |
| RapidFuzz | Namen vergleichen | MIT |
| cryptography | Zertifikat für die Handyverbindung | Apache-2.0 oder BSD-3-Clause |
| Requests, certifi | Downloads | Apache-2.0, MPL-2.0 |
| qrcode | QR-Code zum Koppeln | BSD |
| pywebview, Python.NET | App-Fenster | BSD-3-Clause, MIT |
| Microsoft WebView2 SDK | App-Fenster | BSD-3-Clause |
| React, Motion | PC-Oberfläche | MIT |
| PyInstaller | EXE bauen | GPL-2.0 mit Ausnahme für die gebauten Programme |

FFmpeg und GEOS liegen als eigene DLL-Dateien unter `_internal` und lassen sich dort austauschen.

## Schriften

| Schrift | Von | Lizenz |
|---|---|---|
| Righteous | Brian J. Bonislawsky (Astigmatic) | [OFL-1.1](lizenzen/OFL-righteous.txt) |
| Nunito | The Nunito Project Authors | [OFL-1.1](lizenzen/OFL-nunito.txt) |
| VT323 | The VT323 Project Authors | [OFL-1.1](lizenzen/OFL-vt323.txt) |
