"""Sprache der App: Deutsch oder Englisch. Ohne eigene Wahl in den Einstellungen gilt die Windows-Sprache."""
import ctypes, json
from pathlib import Path

SETTINGS = Path(__file__).resolve().parent.parent / "data" / "settings.json"
LANGS = ("de", "en")


def saved():
    """Inhalt der settings.json; fehlt sie oder ist sie kaputt, ein leeres Dict."""
    try:
        s = json.loads(SETTINGS.read_text(encoding="utf-8"))
        return s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        return {}


def current():
    lang = saved().get("lang")
    if lang in LANGS:
        return lang
    return "de" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x07 else "en"  # 0x07 = Deutsch, auch AT und CH


def t(de, en):
    return en if current() == "en" else de
