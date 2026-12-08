"""Language detection helpers for Bangla, English, and common Banglish."""

import re
from typing import Literal

LanguageCode = Literal["en", "bn", "banglish"]

_BENGALI_CHAR_RE = re.compile(r"[\u0980-\u09FF]")
_WORD_RE = re.compile(r"[a-zA-Z']+")

# Common Romanized Bengali (Banglish) words unlikely to collide with standard English words.
_BANGLISH_KEYWORDS = frozenset(
    {
        "ami",
        "amake",
        "amar",
        "amader",
        "apni",
        "apnake",
        "apnar",
        "tumi",
        "tomake",
        "tomar",
        "tui",
        "tor",
        "vaiya",
        "bhaiya",
        "bhai",
        "vai",
        "apu",
        "kemon",
        "achen",
        "acho",
        "asis",
        "ache",
        "ase",
        "nai",
        "valo",
        "bhalo",
        "kharap",
        "korbo",
        "korben",
        "korchi",
        "korte",
        "kori",
        "kore",
        "korechen",
        "lagbe",
        "lagche",
        "chai",
        "chay",
        "parbo",
        "parben",
        "paro",
        "pari",
        "kothay",
        "kobe",
        "kivabe",
        "kibhabe",
        "keno",
        "kon",
        "koto",
        "ki",
        "porashona",
        "porai",
        "poran",
        "porate",
        "porbo",
        "pore",
        "hobe",
        "hoy",
        "hoise",
        "hoyeche",
        "bolen",
        "bolo",
        "bolchi",
        "bujhi",
        "bujhlam",
        "bujhte",
        "janan",
        "jani",
        "janen",
        "ekhon",
        "ajke",
        "aj",
        "kal",
        "kalke",
        "shokal",
        "bikal",
        "shondha",
        "rat",
        "mash",
        "taka",
        "jonno",
        "sathe",
        "niye",
        "ekta",
        "ektu",
        "onek",
        "khub",
        "sundor",
        "thakbe",
        "thaki",
        "thaken",
        "dhonnobad",
        "shukriya",
        "thik",
        "accha",
        "acha",
        "ashbo",
        "jabo",
        "dibo",
        "diben",
        "nibo",
        "niben",
        "tuition",
        "poraben",
        "sir",
    }
)

# Words that strongly indicate Banglish even as a single token (excludes words like "tuition" or "sir"
# that also appear in normal English sentences).
_STRONG_BANGLISH_KEYWORDS = _BANGLISH_KEYWORDS - {"tuition", "sir"}


def detect_language(text: str) -> LanguageCode:
    """Detect whether a message is written in Bangla script, Banglish, or English."""
    if not text or not text.strip():
        return "en"

    if _BENGALI_CHAR_RE.search(text):
        return "bn"

    words = {token.lower() for token in _WORD_RE.findall(text)}
    if words & _STRONG_BANGLISH_KEYWORDS:
        return "banglish"

    return "en"


def normalize_language_hint(language: str | None) -> LanguageCode | None:
    """Normalize optional caller-supplied language code to en, bn, or banglish."""
    if not language or not language.strip():
        return None
    cleaned = language.strip().lower()
    if cleaned in {"bn", "bangla", "bengali"}:
        return "bn"
    if cleaned in {"banglish", "bn-en", "roman-bn"}:
        return "banglish"
    if cleaned in {"en", "english"}:
        return "en"
    return None
