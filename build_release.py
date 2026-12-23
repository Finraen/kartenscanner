"""Baut das fertige Paket für andere PCs: release/Kartenscanner-<Version>-windows.zip

Aufruf: .venv\Scripts\python build_release.py
Enthält die EXE und nur die Kartendaten, die zum Erkennen nötig sind (~170 MB). Nicht enthalten:
Kartenbilder (lädt die App beim ersten Anzeigen), Preise (lädt sie beim Start), eigene Sammlung,
Scans, Zertifikate und der Handy-Schlüssel – das entsteht beim Empfänger neu.
"""
import json, shutil, subprocess, sys
from importlib.metadata import distributions
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "app"))
from version import VERSION

DATA_FILES = ["cards.json", "details.json", "index.npy", "index_ids.json", "prints.json", "models/dinov2_small.onnx"]
NAME = f"Kartenscanner-{VERSION}"
OUT = ROOT / "release" / NAME



def third_party():
    """Alle Lizenztexte der mitgelieferten Bausteine in einem Text. Nimmt die ganze Python-Umgebung: lieber ein Paket zu viel als eins vergessen."""
    parts = []
    add = lambda name, lic, texts: parts.append("\n".join(["=" * 78, f"{name}  [{lic}]", "=" * 78, *texts, ""]))
    read = lambda p: Path(p).read_text(encoding="utf-8", errors="replace").strip()
    add(f"Python {sys.version.split()[0]} (with OpenSSL, SQLite, libffi and others)", "PSF-2.0", [read(Path(sys.base_prefix) / "LICENSE.txt")])
    for d in sorted(distributions(), key=lambda d: d.metadata["Name"].lower()):
        m = d.metadata
        lic = (m.get("License-Expression") or (m.get("License") or "").strip().split("\n")[0][:60]
               or ", ".join(c.split("::")[-1].strip() for c in m.get_all("Classifier") or [] if c.startswith("License")) or "see text")
        texts = [read(d.locate_file(f)) for f in d.files or []
                 if any(k in f.name.upper() for k in ("LICEN", "NOTICE", "COPYING")) and f.suffix not in (".py", ".pyc") and d.locate_file(f).is_file()]
        add(f"{m['Name']} {d.version}", lic, texts or [f"No license text in the package. Project: {m.get('Home-page') or ''}"])
    mods = ROOT / "app" / "web" / "node_modules"
    lock = json.loads((ROOT / "app" / "web" / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    for path, p in sorted(lock.items()):
        if path and not p.get("dev") and not p.get("optional"):
            texts = [read(f) for f in sorted((mods.parent / path).glob("LICENSE*"))]
            add(f"{path.split('node_modules/')[-1]} {p['version']}", p.get("license", "?"), texts or ["No license text in the package."])
    for font in ("Righteous", "Nunito", "VT323"):
        add(f"Font {font}", "OFL-1.1", [read(ROOT / "lizenzen" / f"OFL-{font.lower()}.txt")])
    add("Microsoft WebView2 SDK", "BSD-3-Clause", [read(ROOT / "lizenzen" / "WebView2.txt")])
    apache = next(d.locate_file(f) for d in distributions(name="cryptography") for f in d.files if f.name == "LICENSE.APACHE")
    add("DINOv2 ViT-S/14 (Meta), PaddleOCR models PP-OCR (PaddlePaddle), RapidOCR, FlatBuffers", "Apache-2.0", [read(apache)])
    return "\n".join(parts)


notices = third_party()
subprocess.run([sys.executable, str(ROOT / "build_exe.py")], check=True)
if OUT.exists():
    shutil.rmtree(OUT)
# dist/Kartenscanner/data ist nur eine Verknüpfung auf die eigenen Daten: nicht mitkopieren
shutil.copytree(ROOT / "dist" / "Kartenscanner", OUT, ignore=lambda d, names: ["data"] if Path(d) == ROOT / "dist" / "Kartenscanner" else [])
for f in DATA_FILES:
    (OUT / "data" / f).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "data" / f, OUT / "data" / f)
for f in ("MANUAL.txt", "LIESMICH.txt", "LICENSE"):
    shutil.copy2(ROOT / f, OUT / (f if f.endswith(".txt") else "LICENSE.txt"))
(OUT / "LICENSES-THIRD-PARTY.txt").write_text(notices, encoding="utf-8")
zip_path = shutil.make_archive(str(ROOT / "release" / f"{NAME}-windows"), "zip", OUT.parent, NAME)
print("Fertig:", zip_path, f"{Path(zip_path).stat().st_size / 1e6:.0f} MB")
