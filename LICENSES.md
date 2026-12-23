# Licenses and rights

[Deutsch](LIZENZEN.md)

## Kartenscanner

Copyright (c) 2026 Finraen, [MIT License](LICENSE).

This covers everything made for this project: source code, interface, logo, texts and the 3D holder in `hardware/`. It does **not** cover cards, card images, card texts, game names and prices. Those belong to others:

| Content | Belongs to | Basis |
|---|---|---|
| Magic: The Gathering (cards, images, texts, names) | Wizards of the Coast LLC, some illustrations to their artists | [Fan Content Policy](https://company.wizards.com/en/legal/fancontentpolicy) |
| Digimon Card Game (cards, images, texts, names) | Bandai and the respective rights holders | No general permission found. The download contains none of it as images or lists, see below. |
| Magic card data and image requests | [Scryfall](https://scryfall.com) | [API terms](https://scryfall.com/docs/api) |
| Digimon card data and image requests | [DigimonCard.io](https://digimoncard.io) | [API documentation](https://digimoncard.io/api-documentation) |
| Deck lists by link | [Archidekt](https://archidekt.com) | single request on click |
| Prices | [Cardmarket](https://www.cardmarket.com) | public price guide |

> Kartenscanner is unofficial Fan Content permitted under the Fan Content Policy. Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC.

Kartenscanner is not connected to Bandai, Scryfall, DigimonCard.io or Cardmarket, and none of them supports or reviews it. The app is free and has to stay free because of the Fan Content Policy.

Digimon is switched off after installation. Only when you switch it on does your installation load the card list and the images from DigimonCard.io itself.

## Bundled software

The full license texts are in `LICENSES-THIRD-PARTY.txt` in the release ZIP. `build_release.py` generates that file with every build.

| Component | Purpose | License |
|---|---|---|
| Python | Runtime | PSF-2.0 |
| FastAPI, Uvicorn, Starlette, Pydantic | Server | MIT, BSD-3-Clause |
| ONNX Runtime (DirectML) | Computing on the graphics card | MIT |
| DINOv2 ViT-S/14 | Image model for comparing cards | Apache-2.0 |
| RapidOCR with PP-OCR models from PaddleOCR | Text recognition | Apache-2.0 |
| OpenCV | Finding the card in the photo | Apache-2.0, contains FFmpeg (LGPL-2.1) |
| NumPy, SciPy | Math | BSD-3-Clause |
| Shapely | Helper package for text recognition and the holder | BSD-3-Clause, contains GEOS (LGPL-2.1) |
| trimesh, manifold3d | Calculating the holder for other phones | MIT, Apache-2.0 |
| Pillow | Images | MIT-CMU |
| RapidFuzz | Comparing names | MIT |
| cryptography | Certificate for the phone connection | Apache-2.0 or BSD-3-Clause |
| Requests, certifi | Downloads | Apache-2.0, MPL-2.0 |
| qrcode | QR code for pairing | BSD |
| pywebview, Python.NET | App window | BSD-3-Clause, MIT |
| Microsoft WebView2 SDK | App window | BSD-3-Clause |
| React, Motion | PC interface | MIT |
| PyInstaller | Building the EXE | GPL-2.0 with an exception for the programs it builds |

FFmpeg and GEOS are separate DLL files in `_internal` and can be replaced there.

## Fonts

| Font | By | License |
|---|---|---|
| Righteous | Brian J. Bonislawsky (Astigmatic) | [OFL-1.1](lizenzen/OFL-righteous.txt) |
| Nunito | The Nunito Project Authors | [OFL-1.1](lizenzen/OFL-nunito.txt) |
| VT323 | The VT323 Project Authors | [OFL-1.1](lizenzen/OFL-vt323.txt) |
