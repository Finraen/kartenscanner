<p align="center">
  <img src="docs/logo.svg" width="112" alt="Kartenscanner logo">
</p>

<h1 align="center">Kartenscanner</h1>

<p align="center">
  <b>Put a card under your phone, done.</b><br>
  Scans Magic and Digimon cards and manages your collection and decks on your PC.<br>
  Free for Windows, in English and German. No account, no cloud.
</p>

<p align="center">
  <b>English</b> · <a href="README.de.md">Deutsch</a>
</p>

<p align="center">
  <a href="../../releases/latest"><b>Download</b></a> ·
  <a href="docs/en/kartenscanner.mp4">Video with sound (20 s)</a> ·
  <a href="MANUAL.txt">Manual</a> ·
  <a href="LICENSES.md">Licenses</a>
</p>

![Cards are placed under the phone and appear on the PC, followed by the collection and a deck with its shopping list](docs/en/demo.gif)

## How it works

1. Put your phone in a holder above the card and scan the QR code on your PC. There is nothing to install on the phone, the scan page runs in the browser.
2. Lay down one card after another. The phone notices when a new card is in place and sends it to the PC.
3. The PC compares the picture with almost 50,000 Magic printings and also reads the name, in English and German. If it is not sure, it marks the card for you to check.

A deck of 100 cards is in within a few minutes.

![Scan view on the PC with five recognized cards](docs/en/scannen.png)

## What you can do with it

### Collection with prices

Every card shows its Cardmarket price in euros, updated once a day (30-day average). You can search, filter by type, cost, price and storage place, and also add cards by hand. The app records the value every day and shows what went up or down.

There is also a wish list with target prices, a list of spare cards and a way to match with friends: everyone saves a trade file and the app shows who has what for whom. The collection can be saved and loaded as CSV.

![Collection with Cardmarket prices](docs/en/sammlung.png)

### Edition and foil

For Magic cards the app also reads the set code and collector number at the bottom of the card and then uses the price of exactly that printing. In my own test of 124 scans that worked for 94 %. If it cannot read the line, the edition stays open and the cheapest printing counts. It notices foils by the star next to the set code, but sometimes misses it. You can switch foil on the phone and on the PC, and choose the edition by hand in the card view.

### Decks and what is missing

Paste deck lists from Moxfield, Archidekt or digimoncard.io as text. For Archidekt the link is enough. You see what you own, what is missing and what it costs. One click copies the missing cards as a list for Cardmarket. If the deck is already on your table, you can scan it instead.

You can edit decks, check them against format rules, look at statistics, draw a test hand, recount them with the scanner and save them as an image.

![Deck with missing cards](docs/en/deck.png)

<table>
  <tr>
    <td><img src="docs/en/decks.png" alt="Deck overview"></td>
    <td><img src="docs/en/vergleich.png" alt="Comparison of two decks"></td>
  </tr>
  <tr>
    <td>All decks at a glance: every square is a card, a dim one is missing.</td>
    <td>Upgrading a precon: which cards go in and which go back to your collection.</td>
  </tr>
</table>

### On the phone

While scanning you see the price and how many you already own. Expensive cards light up and sound different. If you like, the phone shows in large letters which pile a card belongs to: by color, by price, missing in a deck or duplicate. One tap takes back the last card. You can also look at your collection and decks on the phone while the app runs on the PC and both are on the same Wi-Fi.

### Digimon

Only Magic is switched on at first. Use the sliders at the top right to switch to Digimon only or both. The app then loads the card list from DigimonCard.io once.

### Language

The app starts in German on a German Windows and in English everywhere else. You can change it in the same settings, and the phone page follows. It recognizes German and English cards in either language.

## Install

1. Download `Kartenscanner-x.y.z-windows.zip` from [Releases](../../releases/latest) and extract all of it.
2. Start `Kartenscanner.exe`. If SmartScreen appears, click "More info" and "Run anyway". If the firewall asks, choose "Allow", otherwise the phone cannot find the PC.
3. Open "Scan" in the app and scan the QR code with your phone.

Everything else, including the certificate warning on the phone and updates, is in [MANUAL.txt](MANUAL.txt).

| | |
|---|---|
| PC | Windows 10 or 11 (64-bit), about 1 GB of space. A graphics card (AMD, NVIDIA, Intel) speeds up recognition but is not required. |
| Phone | With a camera, on the same Wi-Fi as the PC. Tested with an iPhone. Android with Chrome should work the same way but has not been tried yet. |
| Internet | For card images and prices. Photos, collection and decks stay on your PC. |

## Privacy and security

There is no account, no tracking and no server of mine. Photos, collection and decks stay on your PC. The app only downloads:

| From | What | When |
|---|---|---|
| Cardmarket | complete price list | once a day at startup, can be switched off; on the very first start only after the setup help |
| GitHub | number of the latest version | at startup, same switch |
| Scryfall, DigimonCard.io | card images | when a card is shown for the first time |
| Scryfall, DigimonCard.io | card lists | when you load new cards or switch on Digimon |
| Archidekt | one deck | when you paste its link |

As with any download, these services see your IP address and the name and version of the app. For images they also see which card it is.

The phone needs the key from the QR code, without it the PC answers no request. With it, the phone can scan and look at the collection but not change it. Everything else only works on the PC itself. The connection is encrypted. Scan photos are deleted after 60 days.

## Support

This is a hobby project, so replies and updates can take a while. Found a bug or have an idea? Open an [issue](../../issues), in English or German. Load cards from new sets with "Load new cards" in the settings.

## Holder

The phone has to lie level, camera down, about 15 to 20 cm above the card. Any stable holder will do.

If you have a 3D printer: [`hardware/v2`](hardware/v2) contains a holder made for the iPhone 17 Pro. It needs no supports, has a slot for cards with and without sleeves, and the pillars can be stored in the base. For other phones, measure yours under "Holder for your phone" in the settings and save a matching plate. Only the iPhone 17 Pro has been tried so far. See [PRINTING.md](hardware/v2/PRINTING.md) for printing notes.

![3D holder from the front and the back](docs/halterung.png)

## Build it yourself

You need Python 3.14, Node.js 26 and Windows.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
cd app\web; npm install; npm run build; cd ..\..
```

Load the card data and build the image index. The images are several GB, so this takes a while:

```powershell
.venv\Scripts\python app\fetch_data.py meta
.venv\Scripts\python app\fetch_data.py details
.venv\Scripts\python app\fetch_data.py images all
.venv\Scripts\python app\recognize.py build
```

`meta` writes the Magic data to `data/cards.json` and the Digimon list to `data/digimon.json`. The Digimon list is not part of the release ZIP, the app loads it itself when needed (see below).

The image model `data/models/dinov2_small.onnx` is an ONNX export of [DINOv2 ViT-S/14](https://github.com/facebookresearch/dinov2) (Apache 2.0).

| Command | Purpose |
|---|---|
| `Kartenscanner starten.cmd` | Start the app from source |
| `.venv\Scripts\python build_exe.py` | Build the EXE (`dist/`) |
| `.venv\Scripts\python build_release.py` | Build the ZIP for other PCs (`release/`) |
| `.venv\Scripts\python app\bench.py` | Recognition benchmark, needs your own scans in `data/scans` |

| File | Purpose |
|---|---|
| `app/main.py` | Startup and app window (WebView2) |
| `app/server.py` | FastAPI: PC interface on 127.0.0.1:8765, phone page over HTTPS on port 8443 |
| `app/recognize.py` | Recognition: DINOv2 image comparison, RapidOCR, finding the card in the picture |
| `app/digimon.py` | Loads and stores the Digimon card list from DigimonCard.io |
| `app/catalog.py`, `app/prices.py`, `app/db.py` | Catalog and deck lists, Cardmarket prices, SQLite |
| `app/edition.py`, `app/decktools.py` | Set code, number and foil; format rules, statistics and test hand |
| `app/transfer.py`, `app/update.py` | CSV and trade files; loading new cards and the version notice |
| `app/safe.py` | Limits for downloads and for keys and certificates |
| `app/lang.py`, `app/web/src/i18n.ts` | Language: each text has its German and English version side by side |
| `app/static/scan.html` | Phone page with camera, frame and auto scan |
| `app/static/view.html` | Collection and decks on the phone |
| `app/web/` | PC interface (React and Vite) |

The comments in the code are in German.

## License and rights

Copyright (c) 2026 Finraen. The code is under the [MIT License](LICENSE).

Idea, testing and decisions by Finraen, coded together with Claude (AI by Anthropic).

Cards, card images and game names are not part of this project: Magic: The Gathering belongs to Wizards of the Coast, the Digimon Card Game belongs to Bandai. Card data and images come from [Scryfall](https://scryfall.com) and [DigimonCard.io](https://digimoncard.io) ([API documentation](https://digimoncard.io/api-documentation)), prices from [Cardmarket](https://www.cardmarket.com). Thanks to all three.

The release ZIP contains no card images and no Digimon card list. The app loads both from the source when needed and respects the request limit of DigimonCard.io.

All software, models and fonts used are listed with their licenses in [LICENSES.md](LICENSES.md).

> Kartenscanner is unofficial Fan Content permitted under the Fan Content Policy. Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC.
