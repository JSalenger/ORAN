"""Identifier index over a C++ source tree.

For every identifier we remember which non-generated source files mention it,
split into production code and tests, plus which generated ASN.1 protocol
namespaces each file touches. "Used" in the coverage report means "mentioned
by hand-written code", which is a heuristic: it cannot prove the code path is
reachable at runtime.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

CPP_EXT = {".h", ".hpp", ".hh", ".cpp", ".cc", ".c", ".cu"}
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
QUALIFIED_TYPES = re.compile(r"types(?:_opts)?::(\w+)")
QUALIFIED_ENUM = re.compile(r"\b(\w+)::([A-Z][A-Z0-9_]+)\b")
ASN1_NS = re.compile(r"asn1[/:]+(\w+)")
SRC_ROOTS = ("lib", "apps", "include", "utils")
TEST_ROOTS = ("tests",)
# Generated ASN.1 code is the thing being measured, not evidence of use.
GENERATED_PARTS = ("asn1",)


@dataclass
class Usage:
    src: set[str] = field(default_factory=set)
    tests: set[str] = field(default_factory=set)


class SourceIndex:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.idents: dict[str, Usage] = {}
        self.file_protocols: dict[str, set[str]] = {}
        self.file_text: dict[str, str] = {}
        self.n_src = 0
        self.n_tests = 0

    @staticmethod
    def _is_generated(rel: str) -> bool:
        parts = rel.split("/")
        return any(p in GENERATED_PARTS for p in parts[:-1])

    def build(self, keep_text_under: tuple[str, ...] = ()) -> "SourceIndex":
        for top, is_test in [(r, False) for r in SRC_ROOTS] + [(r, True) for r in TEST_ROOTS]:
            base = self.root / top
            if not base.is_dir():
                continue
            for dirpath, _dirs, files in os.walk(base):
                for fn in files:
                    if os.path.splitext(fn)[1] not in CPP_EXT:
                        continue
                    path = Path(dirpath) / fn
                    rel = path.relative_to(self.root).as_posix()
                    if self._is_generated(rel):
                        continue
                    self._add(rel, path, is_test, keep_text_under)
        return self

    def _add(self, rel: str, path: Path, is_test: bool, keep: tuple[str, ...]) -> None:
        try:
            text = path.read_text(errors="replace")
        except OSError:
            return
        if is_test:
            self.n_tests += 1
        else:
            self.n_src += 1
        if keep and rel.startswith(keep):
            self.file_text[rel] = text
        self.file_protocols[rel] = set(ASN1_NS.findall(text))
        names = set(IDENT.findall(text))
        names.update("types::" + m for m in QUALIFIED_TYPES.findall(text))
        names.update(f"{c}::{e}" for c, e in QUALIFIED_ENUM.findall(text))
        for n in names:
            u = self.idents.get(n)
            if u is None:
                u = self.idents[n] = Usage()
            (u.tests if is_test else u.src).add(rel)

    def usage(self, ident: str) -> Usage:
        return self.idents.get(ident, Usage())

    def usage_in_protocol(self, ident: str, protocol_ns: str) -> Usage:
        """Usage restricted to files that include the given ASN.1 namespace."""
        u = self.usage(ident)
        keep = lambda files: {f for f in files if protocol_ns in self.file_protocols.get(f, ())}
        return Usage(keep(u.src), keep(u.tests))
