"""Import libFuzzer/ASan/UBSan crash logs into the failure register (kind = fuzz_crash).

    python -m oran_soak.fuzz logs/*.log --into register.json
Each log is named after its fuzz target (`<target>*.log`). Crashes with the same sanitizer summary collapse into one entry.
"""

import argparse
import json
import os
import re
import sys

from .meta import stamp

SUMMARY = re.compile(r"SUMMARY: (\w+Sanitizer): (.+)")
ARTIFACT = re.compile(r"(?:Test unit written to|artifact_prefix='[^']*'; Test unit written to) (\S+)")
RUNTIME = re.compile(r"(\S+\.(?:cpp|h|c)):(\d+):\d+: runtime error: (.+)")
TIMEOUT = re.compile(r"ALARM: working on the last Unit for (\d+) seconds|libFuzzer: timeout")
OOM = re.compile(r"libFuzzer: out-of-memory")


def parse_log(path: str) -> list[dict]:
    target = re.sub(r"[-_.]?\d*\.log$", "", os.path.basename(path))
    text = open(path, errors="replace").read()
    art = ARTIFACT.search(text)
    out = []
    if m := SUMMARY.search(text):
        san, what = m.groups()
        out.append({"kind": "fuzz_crash", "component": target, "detail": f"{san}: {what}"[:300], "artifact": art.group(1) if art else None})
    elif m := RUNTIME.search(text):
        out.append({"kind": "fuzz_crash", "component": target, "detail": f"UBSan: {m.group(3)} at {m.group(1)}:{m.group(2)}"[:300],
                    "artifact": art.group(1) if art else None})
    elif TIMEOUT.search(text):
        out.append({"kind": "fuzz_timeout", "component": target, "detail": "input exceeded the fuzzer timeout (possible hang)", "artifact": art.group(1) if art else None})
    elif OOM.search(text):
        out.append({"kind": "fuzz_oom", "component": target, "detail": "out-of-memory on fuzz input", "artifact": art.group(1) if art else None})
    return out


def merge(register: dict, found: list[dict]) -> dict:
    fails = register.setdefault("failures", [])
    for f in found:
        for e in fails:
            if (e["kind"], e["component"], e["detail"]) == (f["kind"], f["component"], f["detail"]):
                e["count"] = e.get("count", 1) + 1
                break
        else:
            fails.append({**f, "t_s": 0, "ue": None, "count": 1})
    return register


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("logs", nargs="+")
    p.add_argument("--into", help="existing register JSON to extend (created if missing)")
    a = p.parse_args(argv)
    found = [f for l in a.logs for f in parse_log(l)]
    reg = json.load(open(a.into)) if a.into and os.path.exists(a.into) else {"failures": []}
    merge(reg, found)
    stamp(reg, "fuzz")
    out = json.dumps(reg, indent=2)
    if a.into:
        open(a.into, "w").write(out)
    for f in found:
        print(f"{f['kind']:<12} {f['component']:<28} {f['detail']}")
    print(f"{len(found)} finding(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
