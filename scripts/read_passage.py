"""Read one bounded passage from an explicitly selected local source. No vault writes."""
import argparse
import json
from pathlib import Path
import posixpath
import sys
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET
from zipfile import ZipFile, BadZipFile

from import_document import TextHTML
from wiki_store import file_digest


def member(book, name):
    info = book.getinfo(name)
    if info.file_size > 8 * 1024 * 1024:
        raise ValueError("EPUB member exceeds 8 MiB")
    return book.read(info)


def epub_section(path, number):
    with ZipFile(path) as book:
        container = ET.fromstring(member(book, "META-INF/container.xml"))
        package = container.find(".//{*}rootfile")
        if package is None:
            raise ValueError("Missing EPUB rootfile")
        opf = package.attrib["full-path"]
        doc = ET.fromstring(member(book, opf))
        spine = doc.findall("./{*}spine/{*}itemref")
        if number > len(spine):
            raise ValueError("Outside EPUB spine")
        ident = spine[number - 1].attrib["idref"]
        items = {e.attrib["id"]: e for e in doc.findall("./{*}manifest/{*}item")}
        item = items[ident]
        ref = urlsplit(item.attrib["href"])
        if ref.scheme or ref.netloc or item.get("media-type") not in ("application/xhtml+xml", "text/html"):
            raise ValueError("Select a local XHTML/HTML spine item")
        name = posixpath.normpath(posixpath.join(posixpath.dirname(opf), unquote(ref.path)))
        if name.startswith(("/", "../")):
            raise ValueError("Invalid EPUB path")
        parser = TextHTML()
        parser.feed(member(book, name).decode("utf-8-sig"))
        parser.close()
        return "".join(parser.parts), {"spine": number, "member": name, "units": len(spine)}


def passage(path, unit=1, start=0, limit=1600, fingerprint=False):
    if not (1 <= limit <= 6000 and unit >= 1 and start >= 0):
        raise ValueError("Require positive unit, nonnegative start and limit 1..6000")
    path = path.resolve(strict=True)
    if not path.is_file():
        raise ValueError("Choose one regular file")
    before = path.stat()
    kind = path.suffix.lower()
    if kind in (".md", ".txt"):
        if unit != 1:
            raise ValueError("Text has one unit")
        with path.open(encoding="utf-8-sig", newline="") as stream:
            remaining = start
            while remaining:
                part = stream.read(min(remaining, 65536))
                if not part:
                    raise ValueError("Outside text")
                remaining -= len(part)
            sample = stream.read(limit + 1)
        locator = {"unit": "text"}
    else:
        if kind == ".epub":
            text, locator = epub_section(path, unit)
        elif kind == ".pdf":
            from pypdf import PdfReader
            with path.open("rb") as stream:
                pdf = PdfReader(stream)
                if pdf.is_encrypted or unit > len(pdf.pages):
                    raise ValueError("Encrypted PDF or invalid page")
                text = pdf.pages[unit - 1].extract_text() or ""
                locator = {"pdf_page": unit, "units": len(pdf.pages)}
        else:
            raise ValueError("Unsupported format; select PDF, EPUB, Markdown or UTF-8 text")
        sample = text[start:start + limit + 1]
    if not sample[:limit].strip():
        raise ValueError("No usable text in window; check offset, layout or OCR")
    result = {"locator": locator, "start": start, "end": start + min(limit, len(sample)),
              "more_in_unit": len(sample) > limit, "excerpt": sample[:limit],
              "bytes": before.st_size, "mtime_ns": before.st_mtime_ns}
    if fingerprint:
        result["source_hash"] = file_digest(path)
    after = path.stat()
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
        raise ValueError("File changed; discard passage")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", type=Path)
    cli.add_argument("--unit", type=int, default=1)
    cli.add_argument("--start", type=int, default=0)
    cli.add_argument("--limit", type=int, default=1600)
    cli.add_argument("--hash", action="store_true")
    args = cli.parse_args()
    try:
        print(json.dumps(passage(args.file, args.unit, args.start, args.limit, args.hash),
                         ensure_ascii=False))
    except (OSError, ImportError, ValueError, KeyError, BadZipFile, ET.ParseError, RuntimeError) as exc:
        sys.exit("Cannot read passage: " + str(exc))
