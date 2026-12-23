"""Baut dist/Kartenscanner/Kartenscanner.exe. Aufruf: .venv\\Scripts\\python build_exe.py

Die Kartendaten (data/, mehrere GB) kommen nicht in die EXE: dist/Kartenscanner/data wird als
Verknüpfung (Junction) auf den Projektordner data/ angelegt.
"""
import os, subprocess
from pathlib import Path
import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "dist" / "Kartenscanner"

# Datenverknüpfung VOR dem Aufräumen lösen: rmdir entfernt nur die Junction, nie die Kartendaten dahinter
link = OUT / "data"
if link.is_junction():
    os.rmdir(link)

# React-Oberfläche frisch bauen (Typprüfung inklusive), landet in app/static/dist
subprocess.run("npm run build", cwd=ROOT / "app" / "web", shell=True, check=True)

PyInstaller.__main__.run([
    str(ROOT / "app" / "main.py"),
    "--name", "Kartenscanner",
    "--onedir", "--noconsole", "--noconfirm", "--clean",
    "--icon", str(ROOT / "app" / "icon.ico"),
    "--paths", str(ROOT / "app"),
    "--paths", str(ROOT / "hardware"),
    "--hidden-import", "scanner_v2",  # Halterung für andere Handys, wird erst bei Bedarf geladen
    "--collect-submodules", "trimesh",
    "--collect-data", "trimesh",
    "--hidden-import", "manifold3d",
    "--exclude-module", "matplotlib",  # nur für die Vorschaubilder beim Entwickeln
    "--add-data", f"{ROOT / 'app' / 'static'};static",
    "--collect-all", "rapidocr_onnxruntime",
    "--collect-all", "onnxruntime",
    "--collect-submodules", "uvicorn",
    "--collect-all", "webview",
    "--hidden-import", "clr",
    "--distpath", str(ROOT / "dist"),
    "--workpath", str(ROOT / "build"),
    "--specpath", str(ROOT / "build"),
])

if not link.exists():
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(ROOT / "data")], check=True)
print("Fertig:", OUT / "Kartenscanner.exe")
