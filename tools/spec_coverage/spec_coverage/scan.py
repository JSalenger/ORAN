"""Core scan: enumerate spec items and classify them against a source tree."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from . import cpp
from .model import (IMPLEMENTED, MISSING, OUT_OF_SCOPE, PACKED_UNUSED, TEST_ONLY, Item)
from .protocols import PDU_DIRECTIONS, PROTOCOLS
from .source_index import SourceIndex, Usage

CATALOG_DIR = Path(__file__).parent / "catalog"
STRUCT_SUFFIX = re.compile(r"_[sceo]$")


def classify(u: Usage, defined: bool) -> str:
    if u.src:
        return IMPLEMENTED
    if u.tests:
        return TEST_ONLY
    return PACKED_UNUSED if defined else MISSING


def _fill(item: Item, u: Usage) -> Item:
    item.src_files = len(u.src)
    item.test_files = len(u.tests)
    item.examples = sorted(u.src)[:3]
    return item


class Asn1Dir:
    """Comment-stripped generated headers of one protocol."""

    def __init__(self, root: Path, rel_dir: str):
        self.texts: dict[str, str] = {}
        self.types: dict[str, str] = {}  # top-level struct name -> body
        self.aliases: dict[str, str] = {}  # `using X = rhs;` -> rhs
        d = root / rel_dir
        if d.is_dir():
            for p in sorted(d.glob("*.h")):
                t = cpp.strip_comments(p.read_text(errors="replace"))
                self.texts[p.name] = t
                for m in re.finditer(r"^using\s+(\w+)\s*=\s*([^;]+);", t, re.M):
                    self.aliases.setdefault(m.group(1), " ".join(m.group(2).split()))
                for name, body in cpp.top_level_structs(t):
                    self.types.setdefault(name, body)

    def container(self, header: str, struct: str, parent: str | None):
        text = self.texts.get(header)
        if text is None:
            return None
        body = cpp.find_struct_body(text, struct, within=parent)
        return None if body is None else cpp.choice_members(body)


def message_usage(index: SourceIndex, ns: str, member: str, typ: str) -> tuple[Usage, str]:
    """Usage of a CHOICE alternative.

    Evidence is the struct type, or `set_<member>` / `types::<member>`, which is how
    code builds or switches on the alternative without naming its struct.
    """
    base = typ.split("::")[-1]
    has_struct = bool(STRUCT_SUFFIX.search(base)) and not base.startswith(("uint", "int", "bool", "asn1"))
    cands = ([base] if has_struct else []) + ["set_" + member, "types::" + member]
    u = Usage()
    for c in cands:
        v = index.usage_in_protocol(c, ns)
        u.src |= v.src
        u.tests |= v.tests
    return u, "|".join(cands)


def scan_asn1_protocol(key: str, cfg: dict, root: Path, index: SourceIndex) -> tuple[list[Item], Asn1Dir]:
    asn1 = Asn1Dir(root, cfg["asn1_dir"])
    items: list[Item] = []
    ns, spec = cfg["ns"], cfg["spec"]

    def emit(group: str, kind: str, members, id_prefix: str):
        for member, typ in members:
            u, sym = message_usage(index, ns, member, typ)
            it = Item(id=f"{id_prefix}.{member}", protocol=key, spec=spec, name=member, kind=kind,
                      status=classify(u, True), group=group, symbol=sym)
            items.append(_fill(it, u))

    if "groups" in cfg:
        for group, header, struct, parent in cfg["groups"]:
            members = asn1.container(header, struct, parent) or []
            emit(group, "message", [m for m in members if m[0] != "msg_class_ext"], f"{key}.{group.lower().replace('-', '_')}")
        group, header, struct, parent = cfg["sib_group"]
        emit("SIB", "sib", asn1.container(header, struct, parent) or [], f"{key}.sib")
    else:
        header, parent = cfg["pdu_header"]
        for gid, struct, label in PDU_DIRECTIONS:
            members = asn1.container(header, struct, parent) or []
            emit(label, "message", members, f"{key}.{gid}")
    return items, asn1


# ---------------------------------------------------------------- IE-level

def _resolve_struct(asn1: Asn1Dir, typ: str, parent_body: str, hops: int = 3) -> str | None:
    t = re.sub(r"\b(?:dyn_array|copy_ptr|bounded_array|std::array|ext_array|dyn_seq_of)\b|<|>|,|\d+", " ", typ).split()
    for tok in t:
        if re.fullmatch(r"\w+_s_?", tok):
            body = asn1.types.get(tok)
            if body is None and tok.endswith("_"):
                body = cpp.find_struct_body(parent_body, tok)
            if body is not None:
                return body
        if hops > 0 and tok in asn1.aliases:  # list typedefs such as `foo_list_l = dyn_array<foo_item_s>`
            body = _resolve_struct(asn1, asn1.aliases[tok], parent_body, hops - 1)
            if body is not None:
                return body
    return None


def scan_fields(key: str, cfg: dict, asn1: Asn1Dir, index: SourceIndex, max_depth: int) -> list[Item]:
    items: list[Item] = []
    ns, spec = cfg["ns"], cfg["spec"]

    def walk(path: str, root_name: str, body: str, depth: int, seen: tuple[str, ...]):
        fields = cpp.struct_fields(body)
        names = {n for n, _ in fields}
        for name, typ in fields:
            if name.endswith("_present") and name[: -len("_present")] in names:
                continue
            optional = (name + "_present") in names
            u = index.usage_in_protocol(name, ns)
            u2 = index.usage_in_protocol(name + "_present", ns)
            u = Usage(u.src | u2.src, u.tests | u2.tests)
            it = Item(id=f"{key}.ie.{path}.{name}", protocol=key, spec=spec, name=f"{path}.{name}", kind="ie",
                      status=classify(u, True), group=root_name, symbol=name,
                      note="optional" if optional else "")
            items.append(_fill(it, u))
            if depth < max_depth:
                sub = _resolve_struct(asn1, typ, body)
                tkey = re.sub(r"\W", "", typ)
                if sub is not None and tkey not in seen:
                    walk(f"{path}.{name}", root_name, sub, depth + 1, seen + (tkey,))

    for root_name in cfg.get("field_roots", []):
        body = asn1.types.get(root_name)
        if body is None:
            continue
        walk(root_name[:-2] if root_name.endswith("_s") else root_name, root_name, body, 1, (root_name,))
    return items


IE_SKIP = {"ie_exts", "ext", "ext_present"}
CONTAINER_SUFFIX = "_ies_container"


def scan_pdu_ies(key: str, cfg: dict, asn1: Asn1Dir, index: SourceIndex, max_depth: int) -> list[Item]:
    """IE-level walk of NGAP/F1AP/E1AP/XnAP/NRPPa procedure containers.

    Every `<proc>_ies_container` struct lists the protocol IEs of one message (or of one
    `*_transfer` blob). An IE counts as *implemented* when its name appears in a production file that
    also names the message (or its container), the strong evidence. If it only appears in some other file
    that includes the same ASN.1 namespace, it is still `implemented` but flagged `weak` in the note, because
    short IE names such as `ran_ue_ngap_id` are shared by many structs.
    """
    items: list[Item] = []
    ns, spec = cfg["ns"], cfg["spec"]
    anchors: dict[str, list[str]] = {}
    for alias, rhs in asn1.aliases.items():
        m = re.fullmatch(r"elementary_procedure_option<(\w+)>", rhs)
        if m:
            anchors.setdefault(m.group(1), []).append(alias)

    def anchor_files(container: str) -> set[str]:
        files: set[str] = set()
        for sym in anchors.get(container, []) + [container]:
            u = index.usage_in_protocol(sym, ns)
            files |= u.src | u.tests
        return files

    def walk(path: str, root_name: str, body: str, depth: int, seen: tuple[str, ...], strong: set[str]):
        fields = cpp.struct_fields(body)
        names = {n for n, _ in fields}
        for name, typ in fields:
            if name in IE_SKIP or (name.endswith("_present") and name[: -len("_present")] in names):
                continue
            optional = (name + "_present") in names
            u = index.usage_in_protocol(name, ns)
            u2 = index.usage_in_protocol(name + "_present", ns)
            u = Usage(u.src | u2.src, u.tests | u2.tests)
            hit = (u.src | u.tests) & strong
            s = Usage(u.src & strong, u.tests & strong) if hit else u
            note = ["optional"] if optional else []
            if not hit and (u.src or u.tests):
                note.append("weak: name only found outside files that use this message")
            it = Item(id=f"{key}.ie.{path}.{name}", protocol=key, spec=spec, name=f"{path}.{name}",
                      kind="ie", status=classify(s, True), group=root_name, symbol=name, note=", ".join(note))
            items.append(_fill(it, s))
            if depth < max_depth:
                sub = _resolve_struct(asn1, typ, body)
                tkey = re.sub(r"\W", "", typ)
                if sub is not None and tkey not in seen:
                    walk(f"{path}.{name}", root_name, sub, depth + 1, seen + (tkey,), strong)

    for cname, body in asn1.types.items():
        if not cname.endswith(CONTAINER_SUFFIX):
            continue
        root = (anchors.get(cname) or [cname[: -len(CONTAINER_SUFFIX)]])[0]
        root = re.sub(r"_s$", "", root)
        walk(root, root, body, 1, (cname,), anchor_files(cname))
    return items


# ---------------------------------------------------------------- catalogs

def _match_patterns(index: SourceIndex, patterns: list[str], skip: set[str], scope: tuple[str, ...],
                    nas_marker: bool = False) -> Usage:
    out = Usage()
    for pat in patterns:
        rx = re.compile(pat, re.I)
        for ident, u in index.idents.items():
            if "::" in ident or not rx.search(ident):
                continue
            # NAS message names are too generic on their own ("notification", "service request"):
            # only count identifiers that carry an explicit NAS marker.
            if nas_marker and not re.match(r"(nas|5g[ms]m|nr_nas)_|_nas(_|$)", ident, re.I):
                continue
            out.src |= {f for f in u.src - skip if f.startswith(scope)}
            out.tests |= {f for f in u.tests - skip if f.startswith(scope) or f.startswith("tests/")}
    return out


def scan_catalog(path: Path, key: str, kind: str, index: SourceIndex, absent_status: str) -> list[Item]:
    cat = json.loads(path.read_text())
    scope = tuple(cat.get("scope_prefixes", ("",)))
    nas_marker = bool(cat.get("require_nas_marker"))
    items: list[Item] = []
    for e in cat["items"]:
        skip = set(e.get("defs_files", []))
        src: set[str] = set()
        tests: set[str] = set()
        defined = False
        for sym in e.get("symbols", []):
            u = index.usage(sym)
            plain = index.usage(sym.split("::")[-1])
            defined = defined or bool(plain.src & skip)  # enumerator appears in the defining header
            src |= {f for f in u.src - skip if f.startswith(scope)}
            tests |= u.tests - skip
        if e.get("patterns"):
            u = _match_patterns(index, e["patterns"], skip, scope, nas_marker)
            src |= u.src
            tests |= u.tests
        u = Usage(src, tests)
        status = classify(u, defined)
        if status == MISSING:
            status = absent_status
        extra = f" LCID {e['lcid']}." if "lcid" in e else (f" Type {e['message_type']}." if "message_type" in e else "")
        it = Item(id=e["id"], protocol=key, spec=cat["spec"], name=e["name"], kind=kind, status=status,
                  group=e["group"], symbol=",".join(e.get("symbols", []) or e.get("patterns", [])),
                  note=(e.get("note", "") + extra).strip())
        if status == PACKED_UNUSED and key == "mac":
            it.note = ("symbol defined in the LCID enum but never used. " + it.note).strip()
        items.append(_fill(it, u))
    return items


def git_describe(root: Path) -> dict:
    def run(*a):
        try:
            return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True, timeout=20).stdout.strip()
        except Exception:
            return ""
    return {"commit": run("rev-parse", "HEAD"), "branch": run("rev-parse", "--abbrev-ref", "HEAD"),
            "subject": run("log", "-1", "--format=%s"), "date": run("log", "-1", "--format=%cI")}


def run_scan(root: Path, protocols: list[str] | None = None, field_depth: int = 3) -> dict:
    root = Path(root).resolve()
    index = SourceIndex(root).build()
    items: list[Item] = []
    for key, cfg in PROTOCOLS.items():
        if protocols and key not in protocols:
            continue
        msgs, asn1 = scan_asn1_protocol(key, cfg, root, index)
        items += msgs
        if cfg.get("field_roots"):
            items += scan_fields(key, cfg, asn1, index, field_depth)
        elif field_depth > 0 and "pdu_header" in cfg:
            items += scan_pdu_ies(key, cfg, asn1, index, min(field_depth, 3))
    if not protocols or "mac" in protocols:
        items += scan_catalog(CATALOG_DIR / "mac.json", "mac", "mac_ce", index, MISSING)
    if not protocols or "nas" in protocols:
        items += scan_catalog(CATALOG_DIR / "nas.json", "nas", "nas_message", index, OUT_OF_SCOPE)
    return {"source": git_describe(root), "files_scanned": {"src": index.n_src, "tests": index.n_tests},
            "items": [i.to_dict() for i in items]}
