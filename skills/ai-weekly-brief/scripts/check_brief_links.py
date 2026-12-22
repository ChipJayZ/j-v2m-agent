#!/usr/bin/env python3
"""Read-only checks for local Markdown/HTML brief references; no network requests."""

import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit


class HTMLLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for key in ("href", "src", "poster"):
            if attrs.get(key):
                self.links.append(attrs[key])


def markdown_without_code(text):
    lines, marker = [], None
    for line in text.splitlines():
        fence = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence:
            current = fence.group(1)
            if marker is None:
                marker = current
            elif current[0] == marker[0] and len(current) >= len(marker):
                marker = None
            continue
        if marker is None:
            lines.append(line)
    return re.sub(r"`[^`\n]*`", "", "\n".join(lines))


def check(document, vault_root=None):
    document = Path(document).expanduser().resolve()
    if not document.is_file():
        raise ValueError("Brief file does not exist")
    if document.suffix.lower() not in (".md", ".html", ".htm"):
        raise ValueError("Expected a Markdown or HTML brief")
    root = Path(vault_root).expanduser().resolve() if vault_root else None
    if root is not None and not root.is_dir():
        raise ValueError("Vault root is not a directory")
    text = document.read_text(encoding="utf-8")
    wiki = []
    if document.suffix.lower() == ".md":
        text = markdown_without_code(text)
        links = re.findall(r"!?\[[^\]]*\]\(\s*(<[^>]+>|[^\s)]+)(?:\s+[^)]*)?\)", text)
        wiki = re.findall(r"!?\[\[([^\]]+)\]\]", text)
    else:
        parser = HTMLLinks()
        parser.feed(text)
        links = parser.links
    checks, warnings, external = [], [], 0

    def record(link, target):
        target = target.resolve()
        reason = None
        if root is not None and not target.is_relative_to(root):
            reason = "outside_vault"
        elif not target.exists():
            reason = "missing"
        checks.append({"link": link, "target": str(target), "ok": reason is None, "reason": reason})

    for link in links:
        link = link.strip("<>")
        parts = urlsplit(link)
        if parts.scheme or parts.netloc:
            external += 1
            continue
        path = unquote(parts.path)
        if not path:
            continue
        record(link, document.parent / path)
    for link in wiki:
        path = link.split("|", 1)[0].split("#", 1)[0]
        if not path:
            continue
        if root is None:
            warnings.append("Wiki link needs --vault-root: " + link)
            continue
        target = root / path
        if not target.suffix:
            target = target.with_suffix(".md")
        record(link, target)
    return {"document": str(document), "checked": len(checks), "external_not_checked": external,
            "issues": [item for item in checks if not item["ok"]], "warnings": warnings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brief")
    parser.add_argument("--vault-root")
    args = parser.parse_args()
    try:
        result = check(args.brief, args.vault_root)
    except (ValueError, OSError, UnicodeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["issues"] or result["warnings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
