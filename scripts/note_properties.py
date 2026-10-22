"""Localized note properties; English identifiers remain an internal API."""
from __future__ import annotations
import json
from pathlib import Path
import re

NAMES = json.loads((Path(__file__).with_name("property-names.json")).read_text(encoding="utf-8"))
INVERSE = {value: key for key, value in NAMES.items()}
RESERVED = {"tags", "aliases", "cssclasses"}
KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*|[\u4e00-\u9fff]+):", re.M)
DOCUMENT = re.compile(r"\A(\ufeff?---\r?\n)(.*?)(\r?\n---(?:\r?\n|$))(.*)\Z", re.S)


def wiki_language(root: Path) -> str:
    schema = root / ".wiki-schema.md"
    if schema.is_file() and re.search(r"语言[：:]\s*English", schema.read_text(encoding="utf-8"), re.I):
        return "en"
    return "zh"


def convert_header(frontmatter: str, language="zh") -> str:
    seen = set()
    def replace(match):
        key = match[1]
        canonical = INVERSE.get(key, key)
        if canonical in seen:
            raise ValueError("Conflicting bilingual note property: " + canonical)
        seen.add(canonical)
        return (NAMES.get(canonical, canonical) if language == "zh" else canonical) + ":"
    return KEY.sub(replace, frontmatter)


def localize_document(text: str, language="zh") -> str:
    match = DOCUMENT.match(text)
    if not match:
        return text
    return match[1] + convert_header(match[2], language) + match[3] + match[4]


def normalize_frontmatter(frontmatter: str) -> str:
    return convert_header(frontmatter, "en")


def canonical_key(key: str) -> str:
    return INVERSE.get(key, key)


def unknown_english_properties(text: str) -> list[str]:
    match = DOCUMENT.match(text)
    if not match:
        return []
    return [key for key in KEY.findall(match[2]) if re.match(r"^[A-Za-z_]", key) and key not in RESERVED]
