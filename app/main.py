"""Kartenscanner starten: Server im Hintergrund, eigenes App-Fenster (WebView2) davor."""
import sys, traceback
from pathlib import Path
from lang import t

DATA = Path(__file__).resolve().parent.parent / "data"  # EXE: <Programmordner>/data, Entwicklung: Projekt/data

if getattr(sys, "frozen", False):
    # Ohne Konsole gehen Ausgaben sonst verloren -> in eine Logdatei
    DATA.mkdir(exist_ok=True)
    sys.stdout = sys.stderr = open(DATA / "app.log", "a", encoding="utf-8", buffering=1)


def fail(msg):
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, msg, "Kartenscanner", 0x10)
    sys.exit(1)


def already_running():
    import os, urllib.request
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{os.environ.get('KS_DESK_PORT', 8765)}/api/status", timeout=1)
        return True
    except OSError:
        return False


if __name__ == "__main__":
    need = ["cards.json", "index.npy", "index_ids.json", "models/dinov2_small.onnx"]
    missing = [n for n in need if not (DATA / n).exists()]
    if missing:
        files = ", ".join(missing)
        fail(t(f"Die Kartendaten fehlen: {files}\n\nErwartet im Ordner:\n{DATA}\n\n"
               "Bitte das ZIP komplett entpacken (nicht aus dem ZIP heraus starten) und Kartenscanner.exe im entpackten Ordner öffnen.",
               f"The card data is missing: {files}\n\nExpected in this folder:\n{DATA}\n\n"
               "Please extract the whole ZIP (do not start from inside the ZIP) and open Kartenscanner.exe in the extracted folder."))
    if already_running():
        fail(t("Der Kartenscanner läuft schon.\n\nSchau in der Taskleiste nach dem offenen Fenster.",
               "Kartenscanner is already running.\n\nLook for its window in the taskbar."))
    try:
        import webview, server
        url = server.run_servers()
    except Exception as e:
        traceback.print_exc()
        fail(t(f"Der Kartenscanner konnte nicht starten.\n\n{e}\n\nWenn ein anderes Programm die Ports 8765 oder 8443 benutzt, "
               "beende es und versuch es noch einmal. Details stehen in data\\app.log.",
               f"Kartenscanner could not start.\n\n{e}\n\nIf another program uses port 8765 or 8443, "
               "close it and try again. Details are in data\\app.log."))
    if "--no-window" in sys.argv:  # nur Server, z. B. zum Testen im Browser
        print(url, flush=True)
        import threading; threading.Event().wait()
    webview.settings["ALLOW_DOWNLOADS"] = True  # Export, Deckbild und Halterung: WebView2 fragt nach dem Speicherort
    window = webview.create_window("Kartenscanner", url, width=1440, height=900, min_size=(1024, 680), background_color="#161A35")
    server.pick_folder = lambda: (window.create_file_dialog(webview.FileDialog.FOLDER) or [None])[0]
    # Eigenes Profil statt privatem Modus: Filter, Sortierung und ein angefangenes Nachzählen überleben sonst den Neustart nicht
    webview.start(private_mode=False, storage_path=str(DATA / "webview"))
