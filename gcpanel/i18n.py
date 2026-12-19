"""The language in GoblinAddon: the texts in the code are in English, the translations are in lang/<language>.json
(English text → translation). QML uses ordinary qsTr("…").arg(…) via Translator below; Python
uses t("… {name} …", name=…). A text missing from the dictionary is shown in English.

The language is saved in state/settings.json ("language"). Without a choice: Swedish if the computer is in Swedish, otherwise
English. A switch applies at once (engine.retranslate()); plans and texts from Python the next time they are computed.
"""
import json
import locale
import os

from PySide6.QtCore import QTranslator

from . import setup

HERE = os.path.dirname(os.path.abspath(__file__))
LANG_DIR = os.path.join(HERE, "lang")
SETTINGS = os.path.join(setup.STATE_DIR, "settings.json")
LANGUAGES = [{"id": "en", "name": "English"}, {"id": "sv", "name": "Svenska"}]

_lang = None
_words = {}


def _system():
    for v in (os.environ.get("LC_ALL"), os.environ.get("LC_MESSAGES"), os.environ.get("LANG")):
        if v:
            return "sv" if v.lower().startswith("sv") else "en"
    try:
        loc = locale.getlocale()[0] or ""
    except ValueError:
        loc = ""
    return "sv" if loc.lower().startswith(("sv", "swedish")) else "en"


def _settings():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def language():
    global _lang
    if _lang is None:
        _set(_settings().get("language") or _system())
    return _lang


def _set(lang):
    global _lang, _words
    _lang = lang if any(x["id"] == lang for x in LANGUAGES) else "en"
    _words = {}
    if _lang != "en":
        try:
            with open(os.path.join(LANG_DIR, f"{_lang}.json"), encoding="utf-8") as f:
                _words = {k: v for k, v in json.load(f).items() if not k.startswith("_")}
        except (OSError, ValueError):
            _words = {}


def set_language(lang):
    """Switches and saves the language (in state/settings.json, where the accent is too)."""
    _set(lang)
    s = _settings()
    s["language"] = _lang
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    with open(SETTINGS, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1, ensure_ascii=False)


def word(text):
    language()
    return _words.get(text) or text


def t(text, **kw):
    """Translated text; {name} is filled in from kw."""
    s = word(text)
    return s.format(**kw) if kw else s


class Translator(QTranslator):
    """qsTr() in QML looks up in the same dictionary."""

    def translate(self, context, source, disambiguation=None, n=-1):  # noqa: ARG002
        language()
        return _words.get(source)

    def isEmpty(self):
        return False
