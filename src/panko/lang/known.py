"""Languages Panko can set up from their name alone: the script each is written in (Unicode script names, as
`lang.script_of` gives them) and, where it differs, its name on Wiktionary. Setup asks only "what are you learning?"
and fills in the rest from here; a language that isn't here starts with any script accepted.

A language with a preset (`templates/languages/`) is set up from that instead. Kinds (Arabic: which Arabic?) live
with the language's own rules, `lang/arabic.py`.
"""
from __future__ import annotations

KNOWN: dict[str, str | list[str]] = {
    # Latin script
    "Afrikaans": "Latin", "Albanian": "Latin", "Basque": "Latin", "Catalan": "Latin", "Croatian": "Latin",
    "Czech": "Latin", "Danish": "Latin", "Dutch": "Latin", "English": "Latin", "Esperanto": "Latin",
    "Estonian": "Latin", "Filipino": "Latin", "Finnish": "Latin", "French": "Latin", "Galician": "Latin",
    "German": "Latin", "Hausa": "Latin", "Hungarian": "Latin", "Icelandic": "Latin", "Indonesian": "Latin",
    "Irish": "Latin", "Italian": "Latin", "Latin": "Latin", "Latvian": "Latin", "Lithuanian": "Latin",
    "Malay": "Latin", "Maltese": "Latin", "Maori": "Latin", "Norwegian": "Latin", "Polish": "Latin",
    "Portuguese": "Latin", "Romanian": "Latin", "Scottish Gaelic": "Latin", "Slovak": "Latin", "Slovene": "Latin",
    "Somali": "Latin", "Spanish": "Latin", "Swahili": "Latin", "Swedish": "Latin", "Tagalog": "Latin",
    "Turkish": "Latin", "Uzbek": "Latin", "Vietnamese": "Latin", "Welsh": "Latin", "Wolof": "Latin",
    "Yoruba": "Latin", "Zulu": "Latin",
    # Arabic script
    "Arabic": "Arabic", "Persian": "Arabic", "Urdu": "Arabic", "Pashto": "Arabic", "Uyghur": "Arabic",
    # others
    "Amharic": "Ethiopic", "Tigrinya": "Ethiopic", "Armenian": "Armenian", "Bengali": "Bengali",
    "Bulgarian": "Cyrillic", "Kazakh": "Cyrillic", "Macedonian": "Cyrillic", "Mongolian": "Cyrillic",
    "Russian": "Cyrillic", "Serbian": "Cyrillic", "Ukrainian": "Cyrillic", "Belarusian": "Cyrillic",
    "Georgian": "Georgian", "Greek": "Greek", "Gujarati": "Gujarati", "Punjabi": "Gurmukhi",
    "Hebrew": "Hebrew", "Yiddish": "Hebrew", "Hindi": "Devanagari", "Marathi": "Devanagari", "Nepali": "Devanagari",
    "Sanskrit": "Devanagari", "Kannada": "Kannada", "Khmer": "Khmer", "Korean": "Hangul", "Lao": "Lao",
    "Malayalam": "Malayalam", "Burmese": "Myanmar", "Sinhala": "Sinhala", "Tamil": "Tamil", "Telugu": "Telugu",
    "Thai": "Thai", "Tibetan": "Tibetan",
    "Chinese": "Han", "Cantonese": "Han", "Japanese": ["Han", "Hiragana", "Katakana"],
}
ALIASES = {"farsi": "Persian", "mandarin": "Chinese", "mandarin chinese": "Chinese", "castilian": "Spanish",
           "brazilian portuguese": "Portuguese", "slovenian": "Slovene", "myanmar": "Burmese", "gaelic": "Scottish Gaelic",
           "panjabi": "Punjabi", "kiswahili": "Swahili", "modern greek": "Greek", "standard arabic": "Arabic"}
WIKTIONARY = {"Filipino": "Tagalog", "Norwegian": "Norwegian Bokmål", "Slovene": "Slovene"}


def find(name: str) -> tuple[str, str | list[str]] | None:
    """(the language's usual name, its script or scripts), or None when Panko doesn't know it."""
    key = " ".join((name or "").split()).lower()
    key = ALIASES.get(key, key).lower()
    hit = next(((k, s) for k, s in KNOWN.items() if k.lower() == key), None)
    if not hit and key.endswith(" arabic") and len(key) > 7:      # a dialect: "Egyptian Arabic", "Sudanese Arabic"
        hit = (" ".join(w.capitalize() for w in key.split()), "Arabic")
    return hit


def wiktionary(name: str) -> str:
    return WIKTIONARY.get(name, name)


def names() -> list[str]:
    return sorted(KNOWN)
