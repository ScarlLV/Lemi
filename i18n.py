"""Язык интерфейса. Исходные строки в коде русские, по умолчанию показывается английский."""
import json

from . import db
from .translations import TABLE

LANGUAGES = {"en": "English", "ru": "Русский", "uk": "Українська"}


def language():
    try:
        saved = json.loads((db.DATA_DIR / "settings.json").read_text(encoding="utf-8"))["lang"]
    except (OSError, ValueError, KeyError, TypeError):
        return "en"
    return saved if saved in LANGUAGES else "en"


LANG = language()  # меняется после перезапуска


def tr(text):
    if LANG == "ru" or text not in TABLE:
        return text
    return TABLE[text][0 if LANG == "en" else 1]
