"""Translation interface and offline stand-in implementation."""

from __future__ import annotations

import unicodedata
from abc import ABC, abstractmethod


class Translator(ABC):
    """Interface for normalizing and translating multilingual utterances."""

    @abstractmethod
    def normalize_text(self, text: str) -> str:
        """Normalize Unicode script and casing without network calls."""

    @abstractmethod
    def translate_to_english(self, text: str, lang: str) -> str:
        """Return normalized text enriched with offline English concept glosses."""


# General domain bilingual glosses (NOT an exhaustive MT model; explicit
# offline stand-in for neural machine translation).
_OFFLINE_GLOSSARY: dict[str, str] = {
    # Hindi (Devanagari)
    "रिकॉर्ड": "recorded",
    "किस्त": "installment",
    "ईएमआई": "emi",
    "बकाया": "overdue",
    "भुगतान": "payment",
    "यूपीआई": "upi",
    "मूलधन": "principal",
    "खाता": "account",
    "खाते": "account",
    "पुलिस": "police",
    "डिफॉल्टर": "defaulter",
    "माफ": "waive",
    "माफ़": "waive",
    "छूट": "discount",
    "बंद": "stop",
    "समाप्त": "closing",
    # Tamil script
    "பதிவு": "recorded",
    "ரெக்கார்ட்": "recorded",
    "தவணை": "installment",
    "நிலுவை": "overdue",
    "இஎம்ஐ": "emi",
    "யுபிஐ": "upi",
    "அசல்": "principal",
    "பாக்கி": "balance",
    "கணக்கு": "account",
    "போலீஸ்": "police",
    "அசிங்க": "humiliate",
    "தள்ளுபடி": "waive",
    "நிறுத்து": "stop",
    "நிறைவு": "closing",
    # Romanized Hinglish / Tanglish tokens
    "maaf": "waive",
    "bharo": "payment",
    "asinga": "humiliate",
    "pannadheenga": "stop calling",
}


class OfflineKeywordTranslator(Translator):
    """Deterministic offline stand-in for machine translation.

    Preserves the original normalized text and appends English domain glosses
    when known stems appear so rules work uniformly across scripts and
    code-switched turns without making any external API call.
    """

    def normalize_text(self, text: str) -> str:
        normalized = unicodedata.normalize("NFKC", text).lower().strip()
        return " ".join(normalized.split())

    def translate_to_english(self, text: str, lang: str) -> str:  # noqa: ARG002
        normalized = self.normalize_text(text)
        if not normalized:
            return ""
        glosses = [
            english
            for stem, english in _OFFLINE_GLOSSARY.items()
            if stem in normalized
        ]
        if not glosses:
            return normalized
        return f"{normalized} {' '.join(glosses)}"
