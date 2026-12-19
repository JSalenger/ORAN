"""Tiny C++ header helpers for the ASN.1 headers that OCUDU/srsRAN generate.

This is deliberately not a C++ parser. The generated headers are very regular,
so brace matching plus a few regexes are enough to list the members of choice
and sequence structs.
"""

from __future__ import annotations

import re
from typing import Iterator

_LINE_COMMENT = re.compile(r"//[^\n]*")
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)


def strip_comments(text: str) -> str:
    """Remove comments, keeping newlines so line structure survives."""
    text = _BLOCK_COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    return _LINE_COMMENT.sub("", text)


def match_brace(text: str, open_idx: int) -> int:
    """Index of the '}' matching the '{' at open_idx, or -1."""
    depth = 0
    for i in range(open_idx, len(text)):
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
    return -1


def find_struct_body(text: str, name: str, within: str | None = None) -> str | None:
    """Body (without the outer braces) of the first `struct name {`.

    If `within` is given, the search is limited to the body of `struct within`.
    `text` must already be comment-stripped.
    """
    if within is not None:
        text = find_struct_body(text, within) or ""
    m = re.search(r"\bstruct\s+" + re.escape(name) + r"\s*(?:final\s*)?\{", text)
    if not m:
        return None
    start = m.end() - 1
    end = match_brace(text, start)
    return None if end < 0 else text[start + 1 : end]


def top_level_structs(text: str) -> Iterator[tuple[str, str]]:
    """Yield (name, body) for every `struct X {` that starts at column 0."""
    for m in re.finditer(r"^struct\s+(\w+)\s*(?:final\s*)?\{", text, re.M):
        end = match_brace(text, m.end() - 1)
        if end > 0:
            yield m.group(1), text[m.end() : end]


def collapse_nested(body: str) -> str:
    """Replace every nested {...} by {} so only depth-1 statements remain."""
    out: list[str] = []
    depth = 0
    for c in body:
        if c == "{":
            if depth == 0:
                out.append("{")
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                out.append("}")
        elif depth == 0:
            out.append(c)
    return "".join(out)


_STATEMENT = re.compile(r"[^;{}]*(?:\{\}|;)")
_SKIP_PREFIX = ("struct", "enum", "union", "using", "friend", "typedef", "static", "template", "public", "private", "protected", "void", "explicit", "bool is_", "const ")
_ACCESSOR = re.compile(r"^([\w:]+(?:<[^<>]*>)?)\s*&\s*(\w+)\s*\(\s*\)\s*(?:\{\})?;?$")
_FIELD = re.compile(r"^(.+?)[\s&*]+(\w+)\s*(?:=\s*[^;]+)?;$")


def statements(body: str) -> list[str]:
    stmts = []
    for m in _STATEMENT.finditer(collapse_nested(body)):
        s = " ".join(m.group(0).split())
        if s and s not in (";", "{}"):
            stmts.append(s)
    return stmts


def choice_members(body: str) -> list[tuple[str, str]]:
    """(member, type) for the non-const accessors `T& name()` of a choice struct."""
    seen: dict[str, str] = {}
    for s in statements(body):
        m = _ACCESSOR.match(s)
        if m and not s.startswith("const ") and not m.group(2).startswith(("set_", "get_")):
            seen.setdefault(m.group(2), m.group(1))
    return list(seen.items())


def struct_fields(body: str) -> list[tuple[str, str]]:
    """(name, type) for the data members of a sequence struct."""
    fields = []
    for s in statements(body):
        if s.startswith(_SKIP_PREFIX) or "(" in s or not s.endswith(";"):
            continue
        m = _FIELD.match(s)
        if m:
            fields.append((m.group(2), m.group(1).strip()))
    return fields
