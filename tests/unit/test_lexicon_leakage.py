"""Anti-leakage tests ensuring rule configs and code never copy holdout phrases."""

from __future__ import annotations

import ast
import json
import re
import unicodedata
from pathlib import Path

from src.datagen.phrases import PHRASE_BANK
from src.rules.translator import _OFFLINE_GLOSSARY

ROOT = Path(__file__).resolve().parents[2]
RULESET_PATH = ROOT / "src" / "rules" / "ruleset_v1.json"
RULES_DIR = ROOT / "src" / "rules"

_PLACEHOLDER_RE = re.compile(r"\{[a-z0-9_]+\}")


def _normalize_words(text: str) -> list[str]:
    without_placeholders = _PLACEHOLDER_RE.sub(" ", unicodedata.normalize("NFKC", text).lower())
    # Strip punctuation/symbols while preserving Indic combining marks (Mn/Mc)
    # so Devanagari and Tamil words are not split into syllables.
    cleaned = "".join(
        " " if unicodedata.category(ch).startswith(("P", "S")) else ch
        for ch in without_placeholders
    )
    return cleaned.split()


def _holdout_templates_and_trigrams() -> tuple[set[str], set[tuple[str, str, str]]]:
    full_templates: set[str] = set()
    trigrams: set[tuple[str, str, str]] = set()
    for by_lang in PHRASE_BANK["holdout"].values():
        for templates in by_lang.values():
            for raw in templates:
                for segment_text in raw.split("|"):
                    words = _normalize_words(segment_text)
                    if words:
                        full_templates.add(" ".join(words))
                    for i in range(len(words) - 2):
                        trigrams.add((words[i], words[i + 1], words[i + 2]))
    return full_templates, trigrams


def test_no_holdout_template_or_3word_sequence_leaks_into_lexicon_or_glossary() -> None:
    holdout_templates, holdout_trigrams = _holdout_templates_and_trigrams()
    raw_ruleset = json.loads(RULESET_PATH.read_text(encoding="utf-8"))

    all_cues: list[tuple[str, str]] = []
    for concept, by_lang in raw_ruleset.get("concepts", {}).items():
        for lang, cues in by_lang.items():
            for cue in cues:
                all_cues.append((f"ruleset:{concept}/{lang}", cue))

    for key, value in _OFFLINE_GLOSSARY.items():
        all_cues.append(("glossary:key", key))
        all_cues.append(("glossary:val", value))

    leaks: list[str] = []
    for origin, cue in all_cues:
        words = _normalize_words(cue)
        joined = " ".join(words)
        if joined in holdout_templates:
            leaks.append(f"{origin} exact template match: {cue!r}")
        for i in range(len(words) - 2):
            tri = (words[i], words[i + 1], words[i + 2])
            if tri in holdout_trigrams:
                leaks.append(f"{origin} 3-word match {' '.join(tri)!r} in {cue!r}")

    assert not leaks, "Holdout leakage detected:\n" + "\n".join(leaks)


def test_rules_package_never_imports_datagen() -> None:
    for py_file in RULES_DIR.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("src.datagen"), (
                        f"{py_file.name} imports {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("src.datagen"), (
                    f"{py_file.name} imports from {node.module}"
                )
