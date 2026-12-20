"""Local, recoverable reading-card writes and rebuildable cache state."""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from note_properties import localize_document, wiki_language, unknown_english_properties

CONTRACT_VERSION = "human-first-3.7.1"


def digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def file_digest(path: Path) -> str:
    state = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            state.update(block)
    return "sha256:" + state.hexdigest()


def inside(root: Path, path: Path) -> Path:
    path = path.resolve()
    path.relative_to(root.resolve())
    return path


def find_root(path: Path) -> Path:
    for root in (path.resolve().parent, *path.resolve().parents):
        if (root / ".wiki-schema.md").is_file():
            return root
    raise ValueError("No .wiki-schema.md above the raw file")


def atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="." + path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def read_cache(root: Path) -> dict:
    path = root / ".wiki-cache.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"version": 2, "entries": {}}
    if not isinstance(data, dict) or not isinstance(data.get("entries"), dict):
        raise ValueError("Invalid cache; retain it for inspection before rebuilding")
    return data


def context_hash(root: Path) -> str:
    data = CONTRACT_VERSION.encode()
    for name in ("purpose.md", ".wiki-schema.md", ".wiki-rules.md", "templates/source-card.md"):
        path = root / name
        data += b"\0" + name.encode() + b"\0" + (path.read_bytes() if path.exists() else b"")
    return digest(data)


def raw_key(root: Path, raw: Path) -> str:
    raw = inside(root / "raw", raw)
    if not raw.is_file():
        raise ValueError("Raw text is missing")
    return raw.relative_to(root).as_posix()


def update_cache(root: Path, raw: Path, output: Path) -> None:
    data = read_cache(root)
    data["version"] = 2
    data["entries"][raw_key(root, raw)] = {
        "hash": file_digest(raw),
        "context_hash": context_hash(root),
        "source_page": output.relative_to(root).as_posix(),
        "ingested_at": datetime.now(timezone.utc).isoformat(),
    }
    atomic_write(root / ".wiki-cache.json", (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode())


def cache_check(raw: Path) -> str:
    root = find_root(raw)
    entry = read_cache(root)["entries"].get(raw_key(root, raw))
    if not entry:
        return "MISS:no_entry"
    if entry.get("hash") != file_digest(raw):
        return "MISS:hash_changed"
    if entry.get("context_hash") != context_hash(root):
        return "MISS:context_changed"
    try:
        output = inside(root / "wiki" / "sources", root / entry.get("source_page", ""))
    except ValueError:
        return "MISS:invalid_source"
    return "HIT" if output.is_file() else "MISS:no_source"


@contextlib.contextmanager
def write_lock(root: Path):
    staging = root / ".wiki-tmp"
    inside(root, staging)
    staging.mkdir(exist_ok=True)
    lock = staging / "write.lock"
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        fd = None
        yield
    finally:
        if fd is not None:
            os.close(fd)
        lock.unlink()


FEEDBACK_HEADERS = ("## 我的批注与学习反馈", "## My annotations and learning feedback", "## My notes and learning feedback")


def feedback_block(text: str):
    for heading in FEEDBACK_HEADERS:
        match = re.search(r"^" + re.escape(heading) + r"[ \t]*$", text, re.M)
        if match:
            following = re.search(r"^## ", text[match.end():], re.M)
            end = match.end() + following.start() if following else len(text)
            return match.start(), end, text[match.start():end]
    return None


def preserve_feedback(old: str, new: str) -> str:
    original = feedback_block(old)
    if not original:
        return new
    replacement = feedback_block(new)
    if replacement:
        return new[:replacement[0]] + original[2].rstrip() + "\n\n" + new[replacement[1]:]
    source = re.search(r"^## (来源|Sources)[ \t]*$", new, re.M)
    pos = source.start() if source else len(new)
    return new[:pos].rstrip() + "\n\n" + original[2].rstrip() + "\n\n" + new[pos:]


def write_card(raw: Path, output: str, content: Path, *, feedback_only=False) -> Path:
    root = find_root(raw)
    raw_key(root, raw)
    if (root / ".wiki-rules.md").exists() and (root / "wiki" / ".wiki-rules.md").exists():
        raise ValueError("Conflicting rule files; resolve before writing")
    if not ((root / ".wiki-rules.md").is_file() or (root / "wiki" / ".wiki-rules.md").is_file()):
        raise ValueError("Missing wiki rules")
    target = inside(root / "wiki" / "sources", root / output)
    if target.suffix.lower() != ".md":
        raise ValueError("Reading cards must be Markdown")
    proposed = localize_document(content.read_text(encoding="utf-8"), wiki_language(root))
    if wiki_language(root) == "zh" and unknown_english_properties(proposed):
        raise ValueError("Custom note property needs a Chinese name: " + ", ".join(unknown_english_properties(proposed)))
    with write_lock(root):
        old = target.read_bytes() if target.exists() else None
        if feedback_only:
            if old is None:
                raise ValueError("Feedback update requires an existing reading card")
            old_text = localize_document(old.decode("utf-8").replace("\r\n", "\n"), wiki_language(root))
            before, after = feedback_block(old_text), feedback_block(proposed)
            if not before or not after:
                raise ValueError("Feedback section missing")
            # The explicit mode can edit the user's section, never silently edit source facts.
            if old_text[:before[0]] != proposed[:after[0]] or old_text[before[1]:] != proposed[after[1]:]:
                raise ValueError("Feedback-only update changed another section")
        elif old is not None:
            proposed = preserve_feedback(old.decode("utf-8").replace("\r\n", "\n"), proposed)
        history = root / ".wiki-history" / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex)
        inside(root, history)
        history.mkdir(parents=True)
        if old is not None:
            atomic_write(history / "previous.md", old)
        new_bytes = proposed.encode("utf-8")
        journal = {"target": target.relative_to(root).as_posix(), "previous_exists": old is not None,
                   "previous_hash": digest(old) if old is not None else None,
                   "proposed_hash": digest(new_bytes), "state": "prepared"}
        atomic_write(history / "operation.json", json.dumps(journal).encode())
        atomic_write(target, new_bytes)
        try:
            update_cache(root, raw, target)
        except Exception:
            if old is not None:
                atomic_write(target, old)
            else:
                target.unlink()
            journal["state"] = "rolled_back"
            atomic_write(history / "operation.json", json.dumps(journal).encode())
            raise
        journal["state"] = "complete"
        atomic_write(history / "operation.json", json.dumps(journal).encode())
    return target


def recover(root: Path, operation: Path) -> None:
    root = root.resolve()
    operation = inside(root / ".wiki-history", operation)
    journal = json.loads(operation.read_text(encoding="utf-8"))
    if journal["state"] != "prepared":
        raise ValueError("Only an interrupted prepared operation can be restored")
    target = inside(root / "wiki" / "sources", root / journal["target"])
    current = digest(target.read_bytes()) if target.exists() else None
    if current not in (journal["previous_hash"], journal["proposed_hash"], None):
        raise ValueError("External edit detected; preserve both versions and review manually")
    with write_lock(root):
        if journal["previous_exists"]:
            previous = operation.parent / "previous.md"
            data = previous.read_bytes()
            if digest(data) != journal["previous_hash"]:
                raise ValueError("Recovery copy hash mismatch")
            atomic_write(target, data)
        elif target.exists():
            target.unlink()
        data = read_cache(root)
        data["entries"] = {key: value for key, value in data["entries"].items()
                           if value.get("source_page") != journal["target"]}
        atomic_write(root / ".wiki-cache.json", json.dumps(data, ensure_ascii=False).encode())
        journal["state"] = "restored"
        atomic_write(operation, json.dumps(journal).encode())


def archive_file(root: Path, relative: str, apply: bool) -> dict:
    root = root.resolve()
    source = inside(root, root / relative)
    rel = source.relative_to(root)
    if not rel.parts or rel.parts[0] not in ("raw", "wiki") or source.suffix != ".md" or not source.is_file():
        raise ValueError("Only a specified raw/wiki Markdown file can be archived")
    result = {"source": rel.as_posix(), "sha256": digest(source.read_bytes()), "applied": apply}
    if apply:
        with write_lock(root):
            destination = root / ".wiki-trash" / uuid.uuid4().hex / rel
            inside(root, destination)
            atomic_write(destination, source.read_bytes())
            if digest(destination.read_bytes()) != result["sha256"]:
                raise ValueError("Archive hash mismatch")
            result["archive"] = destination.relative_to(root).as_posix()
            atomic_write(destination.parent / (destination.name + ".receipt.json"), json.dumps(result).encode())
            source.unlink()
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "update", "invalidate"):
        item = sub.add_parser(name)
        item.add_argument("raw", type=Path)
        if name == "update":
            item.add_argument("output")
    item = sub.add_parser("write")
    item.add_argument("raw", type=Path)
    item.add_argument("output")
    item.add_argument("content", type=Path)
    item.add_argument("--feedback-only", action="store_true")
    item = sub.add_parser("recover")
    item.add_argument("root", type=Path)
    item.add_argument("operation", type=Path)
    item = sub.add_parser("archive")
    item.add_argument("root", type=Path)
    item.add_argument("relative")
    item.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "check":
            print(cache_check(args.raw))
        elif args.command == "write":
            write_card(args.raw, args.output, args.content, feedback_only=args.feedback_only)
            print("SUCCESS")
        elif args.command == "recover":
            recover(args.root, args.operation)
            print("RESTORED")
        elif args.command == "archive":
            print(json.dumps(archive_file(args.root, args.relative, args.apply), ensure_ascii=False))
        else:
            root = find_root(args.raw)
            with write_lock(root):
                if args.command == "update":
                    update_cache(root, args.raw, inside(root / "wiki" / "sources", root / args.output))
                    print("UPDATED")
                else:
                    data = read_cache(root)
                    key = inside(root, args.raw).relative_to(root).as_posix()
                    data["entries"].pop(key, None)
                    atomic_write(root / ".wiki-cache.json", json.dumps(data, ensure_ascii=False).encode())
                    print("INVALIDATED")
        return 0
    except (OSError, ValueError, KeyError) as error:
        print("ERROR: " + str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
