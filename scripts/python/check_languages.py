#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: scripts/python/check_languages.py
"""Compare a paper with its other languages, paragraph by paragraph.

The original stays where it is. Another language is a mirror that holds only the texts that differ::

    01_manuscript/contents/introduction.tex
    languages/ja/01_manuscript/contents/introduction.tex

``config.yaml`` names them: ``languages: {original: en, others: [ja]}``.

Two paragraphs are partners by their order between two headings. For each pair the check reports commands
(values, citations, references, labels, floats) that only one side has (error), typed numbers that the
translation lacks (warning), and whether somebody has confirmed that both sides say the same (warning if not).
Confirmations are kept as checksums in ``languages/<lang>/.pairs.json``, with who gave them. The check finds
missing and changed text; it cannot tell whether a translation is right.

    check_languages.py PROJECT                                  report; exit 1 on an error
    check_languages.py PROJECT --confirm FILE --by NAME --kind person|agent   (FILE relative to PROJECT, or "all")
"""

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import yaml

PAIRS = ".pairs.json"
HEADING = re.compile(r"\\(?:sub)*(?:section|paragraph)\*?\s*(?=\{)")
COMMAND = re.compile(
    r"\\(vclaim|clewval|clewmark|clewfig|sclaim|(?!scitex)[A-Za-z]*[cC]ite[a-z]*"
    r"|(?!hyperref)[A-Za-z]*ref(?:range)?|label|scitexfig|scitextab"
    r"|url|includegraphics|input)"
    r"\*?(?:\[[^\]]*\])*\{([^{}]*)\}"
)
FILE_ARGUMENT = re.compile(r"\{\.{1,2}/[^{}\s]*\}")
# ja, pt-BR, zh-Hans, es-419: it becomes a folder name, so nothing else is taken.
CODE = re.compile(r"[a-z]{2,3}(-[A-Z][a-z]{3})?(-([A-Z]{2}|[0-9]{3}))?(-x-author)?")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def clean(text):
    """The text without whole-line comments; a % at a line end only joins two lines."""
    text = re.sub(r"(?m)^[ \t]*%.*\n?", "", text)
    return re.sub(r"(?<!\\)%[^\n]*\n[ \t]*", "", text)


def sections(text):
    """[[paragraph, ...], ...]: one list per heading; a heading starts its own paragraph."""
    out = [[]]
    for block in re.split(r"\n[ \t]*\n", clean(text)):
        start = 0
        for m in HEADING.finditer(block):
            if block[start : m.start()].strip():
                out[-1].append(block[start : m.start()])
            out.append([])
            start = m.start()
        if block[start:].strip():
            out[-1].append(block[start:])
    return [[re.sub(r"\s+", " ", p).strip() for p in s] for s in out]


def language_code(name):
    """The name if it is a language code; ends the check with a message if not."""
    if isinstance(name, str) and CODE.fullmatch(name):
        return name
    hint = ' (YAML reads no as false: write "no")' if name is False else ""
    raise SystemExit(
        f"a language is named by its code (ja, pt-BR, zh-Hans), not {name!r}{hint}"
    )


def checksum(paragraph):
    return hashlib.sha256(paragraph.encode("utf-8")).hexdigest()[:16]


def commands(paragraph):
    found = COMMAND.findall(paragraph)
    return Counter("\\" + k + "{" + "".join(v.split()) + "}" for k, v in found)


def numbers(paragraph):
    return Counter(NUMBER.findall(FILE_ARGUMENT.sub(" ", COMMAND.sub(" ", paragraph))))


def differences(a, b):
    """(commands only in a, only in b, numbers that b lacks) as sorted lists."""
    ca, cb = commands(a), commands(b)
    return (
        sorted((ca - cb).elements()),
        sorted((cb - ca).elements()),
        sorted((numbers(a) - numbers(b)).elements()),
    )


def state(a, b, confirmed):
    """'same', 'translation behind', 'original behind' or 'not confirmed'."""
    x, y = checksum(a), checksum(b)
    if a == b or any(c["original"] == x and c["translation"] == y for c in confirmed):
        return "same"
    if any(c["translation"] == y for c in confirmed):
        return "translation behind"
    if any(c["original"] == x for c in confirmed):
        return "original behind"
    return "not confirmed"


def read_config(project):
    path = project / "config.yaml"
    config = (
        yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None
    ) or {}
    languages = config.get("languages") or {}
    return languages.get("original", "en"), list(languages.get("others") or [])


def read_pairs(mirror):
    path = mirror / PAIRS
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def texts(mirror):
    return sorted(p.relative_to(mirror) for p in mirror.rglob("*.tex"))


def missing_texts(project, mirror):
    """Section files of a document that has a translation, without a partner."""
    out = []
    for contents in sorted(project.glob("0[0-9]_*/contents")):
        if (mirror / contents.relative_to(project)).is_dir():
            for f in sorted(contents.glob("*.tex")):
                if not (mirror / f.relative_to(project)).exists():
                    out.append(f.relative_to(project))
    return out


def compare(project, language):
    """[(level, place, message)] with level 'error', 'warning' or 'pass'."""
    mirror = project / "languages" / language
    if not mirror.is_dir():
        return [
            (
                "error",
                f"languages/{language}",
                "named in config.yaml, but there is no such folder",
            )
        ]
    pairs, found = read_pairs(mirror), []
    for f in missing_texts(project, mirror):
        found.append(
            ("warning", str(f), f"no text in {language}: the original is used")
        )
    for f in texts(mirror):
        if not (project / f).exists():
            found.append(
                ("error", str(f), f"only in {language}: the original has no such file")
            )
            continue
        a, b = (
            sections((root / f).read_text(encoding="utf-8"))
            for root in (project, mirror)
        )
        if len(a) != len(b):
            found.append(
                (
                    "error",
                    str(f),
                    f"{len(a) - 1} headings in the original, {len(b) - 1} in {language}: not compared",
                )
            )
            continue
        for i, (s, t) in enumerate(zip(a, b)):
            if len(s) != len(t):
                name = s[0][:60] if i and s else "before the first heading"
                found.append(
                    (
                        "error",
                        str(f),
                        f"{len(s)} paragraphs in the original, {len(t)} in {language}: {name}",
                    )
                )
                continue
            for j, (p, q) in enumerate(zip(s, t), 1):
                place = f"{f} heading {i} paragraph {j}"
                lost, added, digits = differences(p, q)
                if lost or added:
                    found.append(
                        (
                            "error",
                            place,
                            f"only in the original: {lost}; only in {language}: {added}",
                        )
                    )
                if digits:
                    found.append(
                        ("warning", place, f"numbers not in {language}: {digits}")
                    )
                what = state(p, q, pairs.get(str(f), []))
                found.append(("pass" if what == "same" else "warning", place, what))
    return found


def confirm(project, language, target, by, kind):
    """Record that both sides of every pair of a file say the same; refuses a file whose structure or commands differ."""
    mirror = project / "languages" / language
    files = texts(mirror) if target == "all" else [Path(target)]
    for f in files:
        bad = [
            m
            for m in compare(project, language)
            if m[0] == "error" and m[1].split(" heading ")[0] == str(f)
        ]
        if bad or not (mirror / f).exists():
            raise SystemExit(
                f"not confirmed, {f}: {bad or f'no such text in {language}'}"
            )
    pairs, now, n = (
        read_pairs(mirror),
        datetime.now(timezone.utc).isoformat(timespec="seconds"),
        0,
    )
    for f in files:
        a, b = (
            sum(sections((root / f).read_text(encoding="utf-8")), [])
            for root in (project, mirror)
        )
        old = {(c["original"], c["translation"]): c for c in pairs.get(str(f), [])}
        new = []
        for p, q in zip(a, b):
            key = (checksum(p), checksum(q))
            known = old.get(key)
            # A person's confirmation is never replaced by an agent's.
            if known is None or (known["kind"] == "agent" and kind == "person"):
                known, n = (
                    {
                        "original": key[0],
                        "translation": key[1],
                        "by": by,
                        "kind": kind,
                        "at": now,
                    },
                    n + 1,
                )
            new.append(known)
        pairs[str(f)] = new
    (mirror / PAIRS).write_text(
        json.dumps(pairs, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("project", type=Path)
    ap.add_argument("--language", help="only this one")
    ap.add_argument("--confirm", metavar="FILE")
    ap.add_argument("--by")
    ap.add_argument("--kind", choices=("person", "agent"))
    args = ap.parse_args(argv)
    original, others = read_config(args.project)
    if args.language is not None:
        others = [args.language]
    others = [language_code(name) for name in others]
    if not others:
        print("  [PASS] one language only (config.yaml names no others)")
        return 0
    if args.confirm:
        if not (args.by and args.kind) or len(others) != 1:
            ap.error("--confirm needs --by, --kind and one language")
        n = confirm(args.project, others[0], args.confirm, args.by, args.kind)
        print(f"  [PASS] {n} pairs newly confirmed by {args.by} ({args.kind})")
        return 0
    total = Counter()
    for language in others:
        found = compare(args.project, language)
        count = Counter(level for level, _, _ in found)
        for level, place, message in found:
            if level != "pass":
                print(
                    f"  [{'FAIL' if level == 'error' else 'WARN'}] {place}: {message}"
                )
        print(f"  {original}/{language}: {sum(count.values())} findings")
        total += count
    print(
        f"Summary: {total['pass']} passed, {total['warning']} warnings, "
        f"{total['error']} errors"
    )
    return 1 if total["error"] else 0


if __name__ == "__main__":
    sys.exit(main())

# EOF
