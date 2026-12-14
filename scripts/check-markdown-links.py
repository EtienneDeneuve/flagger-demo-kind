#!/usr/bin/env python3
"""Check local Markdown links and headings; never fetch URLs or mutate files."""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urlsplit

MARKDOWN_LINK = re.compile(r"!?\[[^\]\n]*\]\(([^)\n]+)\)")
HTML_LINK = re.compile(r"\b(?:href|src)\s*=\s*['\"]([^'\"]+)['\"]", re.I)
HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
FENCE = re.compile(r"^\s{0,3}(\x60{3,}|~{3,})")
HTML_ID = re.compile(r"\bid\s*=\s*['\"]([^'\"]+)['\"]", re.I)
EXCLUDE_DIRS = {".git", ".tools", ".venv", "node_modules"}


def readable_lines(contents: str) -> list[str]:
    """Strip code fences but preserve line numbers for useful diagnostics."""
    result = []
    active = None
    for line in contents.splitlines():
        match = FENCE.match(line)
        if match and active is None:
            active = match.group(1)[0]
            result.append("")
            continue
        if match and active is not None and match.group(1)[0] == active:
            active = None
            result.append("")
            continue
        result.append(line if active is None else "")
    return result


def github_slug(text: str) -> str:
    text = re.sub(r"<[^>]*>", "", text)
    text = re.sub(r"!?\[([^]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[\x60*_~]", "", text).strip().lower()
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"[^\w\- ]", "", text, flags=re.UNICODE)
    return text.replace(" ", "-")


def anchors(lines: list[str]) -> set[str]:
    seen: Counter[str] = Counter()
    result = set()
    for line in lines:
        m = HEADING.match(line)
        if m:
            slug = github_slug(m.group(1))
            if slug:
                count = seen[slug]
                result.add(slug if count == 0 else f"{slug}-{count}")
                seen[slug] += 1
        for explicit in HTML_ID.findall(line):
            result.add(explicit)
    return result


def link_target(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("<") and ">" in raw:
        return raw[1: raw.index(">")]
    return raw.split(maxsplit=1)[0] if raw else ""


def relative_target(source: Path, root: Path, href: str):
    if href.startswith("//"):
        return None
    parsed = urlsplit(href)
    if parsed.scheme:
        if parsed.scheme.lower() == "javascript":
            return "unsafe javascript URL"
        return None  # External link: never fetch it.
    raw_path = unquote(parsed.path)
    # Reject only paths escaping the repository. Root-relative paths mean repo root.
    candidate = source if not raw_path else ((root / raw_path.lstrip("/")) if raw_path.startswith("/") else (source.parent / raw_path))
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root):
        return "target outside repository"
    if not resolved.exists():
        return f"missing target: {raw_path or '.'}"
    fragment = unquote(parsed.fragment)
    if fragment and resolved.is_file() and resolved.suffix.lower() == ".md":
        try:
            body = resolved.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return "cannot read destination for anchor validation"
        if fragment not in anchors(readable_lines(body)):
            return f"unknown anchor: #{fragment}"
    return None


def check(root: Path) -> list[str]:
    root = root.resolve()
    errors = []
    files = sorted(p for p in root.rglob("*.md") if not any(d in EXCLUDE_DIRS for d in p.relative_to(root).parts))
    for file in files:
        lines = readable_lines(file.read_text(encoding="utf-8"))
        for lineno, line in enumerate(lines, start=1):
            candidates = [m.group(1) for m in MARKDOWN_LINK.finditer(line)]
            candidates += [m.group(1) for m in HTML_LINK.finditer(line)]
            for raw in candidates:
                href = link_target(raw)
                if not href:
                    continue
                problem = relative_target(file, root, href)
                if problem:
                    errors.append(f"{file.relative_to(root)}:{lineno}: {problem}: {href}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    errors = check(args.root)
    for error in errors:
        print(error, file=sys.stderr)
    if errors:
        print(f"FAIL: {len(errors)} broken/unsafe local links", file=sys.stderr)
        return 1
    print("PASS: local Markdown links validated (no network access)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
