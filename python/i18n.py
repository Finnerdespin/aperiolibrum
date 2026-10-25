import json
import os
from flask import session, request

TRANSLATIONS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "translations")
SUPPORTED = {"nl", "en"}
DEFAULT = "nl"

_cache = {}

def _load(lang):
    if lang in _cache:
        return _cache[lang]
    path = os.path.join(TRANSLATIONS_DIR, f"{lang}.json")
    if not os.path.exists(path):
        lang = DEFAULT
        path = os.path.join(TRANSLATIONS_DIR, f"{lang}.json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        _cache[lang] = data
        return data
    except Exception:
        _cache[lang] = {"lang": lang, "strings": {}}
        return _cache[lang]

def get_lang():
    lang = session.get("lang")
    if lang in SUPPORTED:
        return lang
    accept = request.accept_languages.best_match(list(SUPPORTED))
    if accept in SUPPORTED:
        return accept
    return DEFAULT

def get_translations():
    data = _load(get_lang())
    return data.get("strings", {})

def t(key, default=None):
    strings = get_translations()
    if key in strings:
        return strings[key]
    return default if default is not None else key

def available_languages():
    langs = []
    for fn in os.listdir(TRANSLATIONS_DIR):
        if fn.endswith(".json"):
            try:
                with open(os.path.join(TRANSLATIONS_DIR, fn), encoding="utf-8") as f:
                    data = json.load(f)
                langs.append({"code": data.get("lang"), "name": data.get("name"), "strings": len(data.get("strings", {}))})
            except Exception:
                pass
    return sorted(langs, key=lambda x: x.get("code") or "")
