"""Extract external documents to immutable, located Markdown without copying originals."""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import posixpath
import re
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile
from html.parser import HTMLParser

from wiki_store import inside, digest, atomic_write, write_lock
from note_properties import NAMES, wiki_language

VERSION = "3.7.1"
NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
      "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


def xml(archive: ZipFile, name: str):
    return ET.fromstring(archive.read(name))


def checked_archive(source: Path):
    archive = ZipFile(source)
    if sum(item.file_size for item in archive.infolist()) > 256 * 1024 * 1024:
        archive.close()
        raise ValueError("Expanded Office document exceeds 256 MiB; use a bounded native workflow")
    return archive


def relationships(archive: ZipFile, name: str, base: str):
    result = {}
    for node in xml(archive, name):
        if node.get("TargetMode") == "External":
            continue
        target = node.get("Target", "")
        result[node.get("Id")] = posixpath.normpath(target.lstrip("/") if target.startswith("/") else posixpath.join(base, target))
    return result


def text_nodes(node, prefix):
    return "".join(item.text or "" for item in node.iter("{" + NS[prefix] + "}t"))


def extract_docx(source: Path):
    chunks, warnings = [], ["Word paragraph/table locators are not rendered page numbers; images, drawings, revisions and layout need native review."]
    with checked_archive(source) as archive:
        body = xml(archive, "word/document.xml").find("w:body", NS)
        for index, node in enumerate(body, 1):
            text = text_nodes(node, "w")
            if node.tag.endswith("}tbl"):
                rows = [" | ".join(text_nodes(cell, "w") for cell in row.findall("w:tc", NS))
                        for row in node.findall("w:tr", NS)]
                text = "\n".join(rows)
            if text.strip():
                chunks.append(("Word body block " + str(index), text))
    return chunks, "heading_or_quote", warnings, "stdlib-ooxml"


def extract_pptx(source: Path):
    chunks = []
    with checked_archive(source) as archive:
        rels = relationships(archive, "ppt/_rels/presentation.xml.rels", "ppt")
        slides = xml(archive, "ppt/presentation.xml").findall("p:sldIdLst/p:sldId", NS)
        for index, slide in enumerate(slides, 1):
            name = rels[slide.get("{" + NS["r"] + "}id")]
            paragraphs = [text_nodes(node, "a") for node in xml(archive, name).iter("{" + NS["a"] + "}p")]
            chunks.append(("Slide " + str(index), "\n".join(paragraphs)))
    return chunks, "slide", ["Slide text only: images, charts, speaker notes and visual reading order require native review."], "stdlib-ooxml"


def extract_xlsx(source: Path):
    chunks = []
    with checked_archive(source) as archive:
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            strings = [text_nodes(node, "s") for node in xml(archive, "xl/sharedStrings.xml")]
        rels = relationships(archive, "xl/_rels/workbook.xml.rels", "xl")
        for sheet in xml(archive, "xl/workbook.xml").findall("s:sheets/s:sheet", NS):
            target = rels[sheet.get("{" + NS["r"] + "}id")]
            entries = []
            for cell in xml(archive, target).findall(".//s:sheetData/s:row/s:c", NS):
                value = cell.findtext("s:v", default="", namespaces=NS)
                if cell.get("t") == "s":
                    value = strings[int(value)] if value else ""
                elif cell.get("t") == "inlineStr":
                    value = text_nodes(cell, "s")
                formula = cell.findtext("s:f", namespaces=NS)
                if formula is not None:
                    value = "formula=" + formula + "; cached=" + (value or "[not present]")
                if value:
                    entries.append(sheet.get("name", "") + "!" + cell.get("r", "[unknown cell]") + ": " + value)
            chunks.append(("Worksheet " + sheet.get("name", ""), "\n".join(entries)))
    return chunks, "sheet_range", ["Stored cell values/formulas only; no recalculation. Dates may remain Excel serials. Charts, formatting and merged-cell semantics require native review."], "stdlib-ooxml"


class TextHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1
        if not self.hidden and tag in ("p", "div", "br", "li", "h1", "h2", "h3", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def extract(source: Path, engine="native"):
    suffix = source.suffix.lower()
    if engine == "markitdown":
        from markitdown import MarkItDown
        text = MarkItDown(enable_plugins=False).convert(str(source)).text_content
        return [("Converted text", text)], "none", ["MarkItDown does not establish verified page/slide/cell locators; verify against the original before citing."], "markitdown:" + importlib.metadata.version("markitdown")
    if suffix in (".docx", ".pptx", ".xlsx"):
        return {".docx": extract_docx, ".pptx": extract_pptx, ".xlsx": extract_xlsx}[suffix](source)
    if suffix == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(source)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDF requires an explicitly approved native workflow")
        chunks, warnings, has_text = [], ["PDF extraction does not verify layout or table order; inspect original pages for critical claims."], False
        for index, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ""
            has_text = has_text or bool(text.strip())
            if not text.strip():
                warnings.append("Page " + str(index) + " has no extracted text; OCR/native visual review required")
            chunks.append(("Page " + str(index), text or "[No extracted text; OCR required]"))
        if not has_text:
            raise ValueError("empty_result: PDF has no extracted text; OCR required")
        return chunks, "page", warnings, "pypdf:" + importlib.metadata.version("pypdf")
    if suffix in (".md", ".txt", ".html", ".htm"):
        text = source.read_text(encoding="utf-8-sig")
        if suffix in (".html", ".htm"):
            parser = TextHTML()
            parser.feed(text)
            text = "".join(parser.parts)
        return [("Input text", text)], "heading_or_quote", [], "stdlib-text"
    raise ValueError("unsupported: use native/OCR tools, or explicitly select a verified optional converter")


def import_document(source: Path, root: Path, output: str, engine="native") -> dict:
    root, source = root.resolve(), source.resolve(strict=True)
    if not (root / ".wiki-schema.md").is_file():
        raise ValueError("Initialize the destination knowledge base first")
    try:
        source.relative_to(root)
    except ValueError:
        pass
    else:
        raise ValueError("Original must remain outside the vault; use existing raw text directly")
    target = inside(root / "raw", root / output)
    if target.suffix.lower() != ".md":
        raise ValueError("Derived output must be Markdown inside raw/")
    before = digest(source.read_bytes())
    chunks, locator, warnings, converter = extract(source, engine)
    if not chunks or not any(text.strip() for _, text in chunks):
        raise ValueError("empty_result: no usable extracted text")
    language = wiki_language(root)
    def localized_label(label):
        if language != "zh":
            return label
        return (label.replace("Word body block ", "正文块 ").replace("Slide ", "幻灯片 ")
                .replace("Worksheet ", "工作表 ").replace("Page ", "页码 ")
                .replace("Input text", "输入正文").replace("Converted text", "转换正文"))
    text = "\n\n".join("## " + localized_label(label) + "\n\n" + (value or "[No extracted text/value; inspect original]") for label, value in chunks) + "\n"
    if digest(source.read_bytes()) != before:
        raise ValueError("Original changed during extraction; retry from a stable input")
    metadata = {"source_path": target.relative_to(root).as_posix(), "original_ref": str(source),
                "source_format": {"md": "markdown", "txt": "text", "htm": "html"}.get(source.suffix[1:].lower(), source.suffix[1:].lower()),
                "extraction_method": "markitdown" if engine == "markitdown" else "native",
                "locator_scheme": locator, "source_hash": before, "derived_text_hash": digest(text.encode()),
                "converter_version": converter, "import_contract": VERSION, "warnings": warnings}
    payload = ("---\n" + "\n".join((NAMES.get(key, key) if language == "zh" else key) + ": " + json.dumps(value, ensure_ascii=False)
               for key, value in metadata.items()) + "\n---\n\n" + text).encode()
    with write_lock(root):
        if target.exists():
            if target.read_bytes() == payload:
                return {"state": "unchanged", **metadata}
            raise ValueError("Output conflict: raw/ is immutable; choose a new version filename")
        atomic_write(target, payload)
    return {"state": "imported", **metadata}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--wiki-root", required=True, type=Path)
    parser.add_argument("--output", required=True, help="raw/.../name.md, relative to the vault")
    parser.add_argument("--engine", choices=("native", "markitdown"), default="native")
    args = parser.parse_args()
    try:
        print(json.dumps(import_document(args.source, args.wiki_root, args.output, args.engine), ensure_ascii=False, indent=2))
        return 0
    except ImportError:
        print("ERROR: not_installed: selected converter is absent in this Python; see docs/DOCUMENT_IMPORT.md", file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, ET.ParseError) as error:
        print("ERROR: " + str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
