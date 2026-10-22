"""Create a Human First vault without overwriting existing files."""
from __future__ import annotations
import argparse
from datetime import date
from pathlib import Path
import json
import sys


def initialize(root: Path, topic: str, language="中文"):
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        raise ValueError("Initialization requires an empty directory; existing vaults are never overwritten")
    skill = Path(__file__).resolve().parent.parent
    values = {"TOPIC": topic, "DATE": date.today().isoformat(), "LANGUAGE": language, "WIKI_ROOT": str(root)}
    def template(name):
        text = (skill / "templates" / name).read_text(encoding="utf-8")
        for key, value in values.items():
            text = text.replace("{{" + key + "}}", value)
        return text
    english = language == "English"
    def localized(name):
        return template(name + ("-en-template.md" if english else "-template.md"))
    card_template = template("source-template.md")
    if english:
        for chinese, english_heading in {"基本信息":"Basic information", "原文定位":"Original location", "核心观点":"Key claims", "关键概念":"Key concepts", "重要摘录":"Quotations", "相关页面":"Related pages", "我的批注与学习反馈":"My annotations and learning feedback", "我的理解":"My understanding", "反驳与保留":"Objections and reservations", "实践与问题":"Practice and questions", "反馈记录":"Feedback history", "来源":"Sources"}.items():
            card_template = card_template.replace(" " + chinese + "\n", " " + english_heading + "\n")
    rules = "# Wiki rules\n\nUse title, date, tags (type/domain/status), aliases and confidence frontmatter.\nUse the vault language for headings. New pages are drafts. Use explicit paths for ambiguous wikilinks.\nKeep raw text immutable, originals external, and personal feedback on reading cards.\nRecord source_path, original_ref, source_format, extraction_method, locator_scheme, source_hash and sources.\nFacts, personal feedback and inferences must remain distinct. Never invent precise locators.\n"
    files = {".wiki-schema.md":template("schema-template.md"), ".wiki-rules.md":rules,
             "index.md":localized("index"), "log.md":localized("log"), "purpose.md":localized("purpose"),
             "wiki/overview.md":localized("overview"), "templates/source-card.md":card_template,
             "raw/README.md":"# 完整输入文本层 / Complete input text\n\nImmutable derived text; originals remain outside the vault.\n",
             "sources/README.md":"# 历史兼容区 / Legacy area\n\nNew reading cards belong in wiki/sources/.\n",
             "wiki/sources/README.md":"# 阅读卡层 / Reading cards\n\nKeep user understanding, objections and practice feedback here.\n"}
    # Ten seed files, no global pointer or user-directory write.
    for relative, content in files.items():
        destination = root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
    (root / ".gitignore").write_text(".wiki-tmp/\n.wiki-history/\n.wiki-trash/\n.wiki-cache.json\n", encoding="utf-8")
    for relative in ("raw/documents","raw/pdfs","raw/notes","raw/articles","wiki/entities","wiki/topics","wiki/synthesis/sessions","wiki/queries","wiki/comparisons"):
        (root / relative).mkdir(parents=True, exist_ok=True)
    return root


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("topic")
    parser.add_argument("language",choices=("中文","English"),nargs="?",default="中文")
    args=parser.parse_args()
    try:
        print(initialize(args.root,args.topic,args.language))
    except (OSError,ValueError) as error:
        print("ERROR: "+str(error),file=sys.stderr)
        sys.exit(1)
