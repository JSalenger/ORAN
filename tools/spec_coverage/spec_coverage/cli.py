"""Command line: python -m spec_coverage scan <ocudu-checkout> [options]"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import SCHEMA_VERSION, __version__
from .diff import diff_scans, load, render_diff
from .report import render, summary
from .scan import CATALOG_DIR, run_scan
from .seed import cross_check

DEFAULT_SEED = CATALOG_DIR / "seed_ocudu_phone_attach.json"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="spec_coverage", description="Scan a 5G RAN source tree against 3GPP message lists.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sc = sub.add_parser("scan", help="scan a checkout and write JSON + Markdown")
    sc.add_argument("root", type=Path, help="path to an OCUDU/srsRAN-style checkout")
    sc.add_argument("--json", type=Path, help="write machine-readable JSON here")
    sc.add_argument("--report", type=Path, help="write the Markdown report here")
    sc.add_argument("--only", action="append", choices=["rrc", "ngap", "f1ap", "e1ap", "xnap", "nrppa", "mac", "nas"],
                    help="restrict to these protocols (repeatable)")
    sc.add_argument("--field-depth", type=int, default=3, help="how deep to walk RRC struct fields (default 3)")
    sc.add_argument("--seed", type=Path, default=DEFAULT_SEED, help="seed findings to cross-check ('' disables)")
    sc.add_argument("--no-ie", action="store_true", help="skip IE-level (field) coverage; smaller JSON")
    sc.add_argument("--fail-under", type=float, metavar="PCT",
                    help="exit 1 if RRC+NGAP+F1AP message implemented%% is below PCT (CI gate)")
    df = sub.add_parser("diff", help="compare two scan JSON files")
    df.add_argument("old", type=Path)
    df.add_argument("new", type=Path)
    df.add_argument("--report", type=Path, help="write the Markdown diff here (default: stdout)")
    df.add_argument("--json", type=Path, help="write the machine-readable diff here")
    df.add_argument("--max-list", type=int, default=60, help="rows per section in the Markdown (default 60)")
    df.add_argument("--fail-on-regression", action="store_true", help="exit 1 if any item got worse")
    args = ap.parse_args(argv)

    if args.cmd == "diff":
        for p in (args.old, args.new):
            if not p.is_file():
                print(f"error: {p} is not a file", file=sys.stderr)
                return 2
        d = {"kind": "spec_coverage_diff", "schema_version": SCHEMA_VERSION, **diff_scans(load(args.old), load(args.new))}
        md = render_diff(d, args.max_list)
        if args.json:
            args.json.parent.mkdir(parents=True, exist_ok=True)
            args.json.write_text(json.dumps(d, indent=1) + "\n")
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(md)
        else:
            sys.stdout.write(md)
        return 1 if args.fail_on_regression and d["regressed"] else 0

    if not (args.root / "include").is_dir():
        print(f"error: {args.root} does not look like a RAN checkout (no include/)", file=sys.stderr)
        return 2
    scan = run_scan(args.root, args.only, 0 if args.no_ie else args.field_depth)
    if args.no_ie:
        scan["items"] = [i for i in scan["items"] if i["kind"] != "ie"]
    cross = None
    if args.seed and Path(args.seed).is_file():
        cross = cross_check(args.seed, scan["items"])
    scan = {"kind": "spec_coverage", "schema_version": SCHEMA_VERSION,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **scan}
    scan["summary"] = summary(scan["items"])
    scan["tool"] = {"name": "oran-spec-coverage", "version": __version__}
    if cross is not None:
        scan["seed_cross_check"] = cross
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(scan, indent=1, sort_keys=False) + "\n")
    md = render(scan, cross)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(md)
    if not args.json and not args.report:
        sys.stdout.write(md)
    if args.fail_under is not None:
        rows = [v for k, v in scan["summary"].items() if k.split("/")[0] in ("rrc", "ngap", "f1ap") and k.endswith("/message")]
        tot = sum(r["total"] for r in rows)
        impl = sum(r["implemented"] for r in rows)
        pct = 100 * impl / tot if tot else 0.0
        print(f"core message coverage: {pct:.1f}% (gate {args.fail_under}%)", file=sys.stderr)
        return 0 if pct >= args.fail_under else 1
    return 0
