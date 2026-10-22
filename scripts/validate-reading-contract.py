#!/usr/bin/env python3
"""Validate the human-readable source and reading-card contract of an llm-wiki vault."""

from __future__ import annotations

import sys
import re
import json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from wiki_store import inside, digest
from note_properties import canonical_key, NAMES


RULE_FILE = ".wiki-rules.md"
LEGACY_RULE_FILE = "wiki/.wiki-rules.md"
LAYER_READMES = {
    "raw/README.md": "完整输入文本层",
    "sources/README.md": "历史兼容区",
    "wiki/sources/README.md": "阅读卡层",
}
SOURCE_CARD_FIELDS = (
    "source_type",
    "source_path",
    "original_ref",
    "source_format",
    "extraction_method",
    "locator_scheme",
    "source_hash",
)
SOURCE_CARD_SECTIONS = ("原文定位", "我的批注与学习反馈")


def metadata(text: str) -> dict:
    if not text.startswith("---\n"):
        return {}
    values = {}
    for line in text.split("\n---", 1)[0].splitlines()[1:]:
        match = re.match(r"^([^\s:#]+):[ \t]*(.*)$", line)
        if match:
            value = match[2].strip()
            try:
                value = json.loads(value)
            except (ValueError, TypeError):
                value = value.strip("\"'")
            key = canonical_key(match[1])
            if key in values:
                raise ValueError("Conflicting bilingual note property: " + key)
            values[key] = value
    return values


def validate_cards(root: Path) -> list[str]:
    errors = []
    for card in sorted((root / "wiki" / "sources").rglob("*.md")):
        if card.name == "README.md":
            continue
        label = card.relative_to(root).as_posix()
        text = card.read_text(encoding="utf-8")
        fields = metadata(text)
        for field in SOURCE_CARD_FIELDS:
            value = fields.get(field)
            if not isinstance(value, str) or not value.strip() or "{{" in value:
                errors.append(f"{label}: missing/invalid {field}")
        if not any(f"## {heading}" in text for heading in ("原文定位", "Original location")):
            errors.append(f"{label}: missing original location section")
        if not any(heading in text for heading in ("## 我的批注与学习反馈", "## My annotations and learning feedback", "## My notes and learning feedback")):
            errors.append(f"{label}: missing personal feedback section")
        try:
            raw = inside(root / "raw", root / fields.get("source_path", ""))
            if not raw.is_file():
                raise ValueError("missing raw text")
            raw_text = raw.read_text(encoding="utf-8")
            raw_fields = metadata(raw_text)
            if raw_fields.get("source_hash") and fields.get("source_hash") != raw_fields["source_hash"]:
                errors.append(f"{label}: source hash differs from imported raw metadata")
            if raw_fields.get("derived_text_hash"):
                body = raw_text.split("\n---\n\n", 1)[1]
                if digest(body.encode()) != raw_fields["derived_text_hash"]:
                    errors.append(f"{label}: derived text hash mismatch")
        except (OSError, ValueError, TypeError, IndexError):
            errors.append(f"{label}: invalid/missing source_path or derived text")
        source_hash = fields.get("source_hash", "")
        if source_hash != "legacy-untracked" and not re.fullmatch(r"sha256:[0-9a-f]{64}", str(source_hash)):
            errors.append(f"{label}: invalid source_hash")
        original = fields.get("original_ref", "")
        if isinstance(original, str) and original and not re.match(r"https?://|未记录|pasted|manual", original):
            original_path = Path(original)
            if not original_path.is_absolute():
                original_path = root / original_path
            if not original_path.is_file():
                errors.append(f"{label}: original is currently unavailable")
    return errors


def validate_contract(root: Path) -> list[str]:
    """Return all contract violations without modifying the vault."""
    errors: list[str] = []
    root = root.resolve()

    if not (root / RULE_FILE).is_file():
        errors.append("缺少根目录权威规则：.wiki-rules.md")
    if (root / LEGACY_RULE_FILE).is_file():
        errors.append("不允许保留第二份规则文件：wiki/.wiki-rules.md")

    for relative_path, expected_text in LAYER_READMES.items():
        file_path = root / relative_path
        if not file_path.is_file():
            errors.append(f"缺少层级说明：{relative_path}")
        elif expected_text not in file_path.read_text(encoding="utf-8"):
            errors.append(f"层级说明缺少约定文字：{relative_path} -> {expected_text}")

    template_path = root / "templates/source-card.md"
    if not template_path.is_file():
        errors.append("缺少阅读卡模板：templates/source-card.md")
        return errors

    template = template_path.read_text(encoding="utf-8")
    for field in SOURCE_CARD_FIELDS:
        if f"{field}:" not in template and f"{NAMES.get(field, field)}:" not in template:
            errors.append(f"阅读卡模板缺少字段：{field}")
    for section, english in (("原文定位", "Original location"), ("我的批注与学习反馈", "My annotations and learning feedback")):
        if f"## {section}" not in template and f"## {english}" not in template:
            errors.append(f"阅读卡模板缺少章节：{section}")
    return errors + validate_cards(root)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Usage: validate-reading-contract.py <wiki_root>", file=sys.stderr)
        return 2

    errors = validate_contract(Path(argv[1]))
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print("OK: reading-card contract validated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
