"""Run OCUDU's libFuzzer harnesses for a fixed time each and write a fuzz result the dashboard accepts.

    python -m oran_soak.fuzz_run --build-dir build/tests/fuzz --corpus-dir build/tests/fuzz/corpus \
        --seconds 300 --out runs/fuzz-1.json --crash-dir crashes
Every `*_fuzzer` binary in the build directory is run (`--targets` restricts). Each target's corpus is the
sub-directory named in FUZZ_CORPUS below. Crash reproducers libFuzzer writes are copied into --crash-dir.
The result is the same document `oran_soak.fuzz` writes, plus a `fuzz` block with one row per target (runs, executions, coverage).
Exit status is 0 when no target crashed, 1 otherwise.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

from .fuzz import merge, parse_log
from .meta import stamp

# Binary name to the corpus sub-directory run_fuzzers.sh and gen_corpus.py use.
FUZZ_CORPUS = {
    "mac_ul_processor_fuzzer": "mac_ul", "ofh_receiver_fuzzer": "ofh_rx", "ngap_pdu_decoder_fuzzer": "ngap",
    "rrc_ue_fuzzer": "rrc_ue", "cu_cp_fuzzer": "cu_cp", "gtpu_pdu_fuzzer": "gtpu",
    "e1ap_pdu_decoder_fuzzer": "e1ap", "f1ap_pdu_decoder_fuzzer": "f1ap",
}
STATS = re.compile(r"^stat::(\w+):\s+(\d+)", re.M)
DONE = re.compile(r"Done (\d+) runs in (\d+) second")
COV = re.compile(r"#\d+\s+\w+\s+cov: (\d+) ft: (\d+)")


def find_binaries(build_dir: str, only: list[str] | None) -> dict[str, str]:
    found = {}
    for root, _, files in os.walk(build_dir):
        for f in files:
            p = os.path.join(root, f)
            if f in FUZZ_CORPUS and os.access(p, os.X_OK) and (not only or f in only):
                found[f] = p
    return dict(sorted(found.items()))


def run_target(name: str, binary: str, corpus: str | None, seconds: int, work: str, log_dir: str, crash_dir: str) -> dict:
    # libFuzzer mutates into the first corpus directory, so give it a scratch copy and keep the seeds untouched.
    live = os.path.join(work, name)
    os.makedirs(live, exist_ok=True)
    if corpus and os.path.isdir(corpus):
        shutil.copytree(corpus, live, dirs_exist_ok=True)
    art = os.path.join(work, name + "-art") + os.sep
    os.makedirs(art, exist_ok=True)
    log = os.path.join(log_dir, f"{name}.log")
    cmd = [binary, live, f"-max_total_time={seconds}", f"-artifact_prefix={art}", "-timeout=25", "-rss_limit_mb=4096", "-print_final_stats=1"]
    env = {**os.environ, "ASAN_OPTIONS": "detect_leaks=0:abort_on_error=0:symbolize=1", "UBSAN_OPTIONS": "print_stacktrace=1"}
    t0 = time.time()
    with open(log, "w") as fh:
        try:
            rc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env, timeout=seconds + 120).returncode
        except subprocess.TimeoutExpired:
            rc = -1
            fh.write("\nlibFuzzer: timeout\n")
    text = open(log, errors="replace").read()
    stats = {k: int(v) for k, v in STATS.findall(text)}
    cov = COV.findall(text)
    repro = sorted(os.listdir(art))
    saved = []
    for r in repro:
        os.makedirs(crash_dir, exist_ok=True)
        dst = os.path.join(crash_dir, f"{name}-{r}")
        shutil.copy(os.path.join(art, r), dst)
        saved.append(dst)
    return {"target": name, "exit_code": rc, "seconds": round(time.time() - t0), "execs": stats.get("number_of_executed_units", 0),
            "coverage": int(cov[-1][0]) if cov else None, "features": int(cov[-1][1]) if cov else None,
            "reproducers": [os.path.basename(s) for s in saved], "log": log, "saved": saved}


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--build-dir", required=True)
    p.add_argument("--corpus-dir", help="seed corpus root (one sub-directory per target); default <build-dir>/corpus")
    p.add_argument("--seconds", type=int, default=300, help="run time of each target")
    p.add_argument("--targets", nargs="*", help="binary names to run (default: all found)")
    p.add_argument("--ocudu-dir", help="checkout of the fuzzed OCUDU source; its HEAD is recorded as fuzz.ocudu_commit")
    p.add_argument("--out", required=True, help="fuzz result JSON to write")
    p.add_argument("--crash-dir", default="fuzz-crashes")
    p.add_argument("--log-dir", default="fuzz-logs")
    p.add_argument("--work-dir", default="fuzz-work")
    a = p.parse_args(argv)
    bins = find_binaries(a.build_dir, a.targets)
    if not bins:
        print(f"no fuzz binaries found under {a.build_dir}", file=sys.stderr)
        return 2
    corpus_root = a.corpus_dir or os.path.join(a.build_dir, "corpus")
    for d in (a.log_dir, a.work_dir):
        os.makedirs(d, exist_ok=True)
    rows, found = [], []
    for name, path in bins.items():
        print(f"== {name} for {a.seconds}s", flush=True)
        row = run_target(name, path, os.path.join(corpus_root, FUZZ_CORPUS[name]), a.seconds, a.work_dir, a.log_dir, a.crash_dir)
        f = parse_log(row["log"])
        if row["exit_code"] != 0 and not f:
            f = [{"kind": "fuzz_crash", "component": name, "detail": f"fuzzer exited with status {row['exit_code']} without a sanitizer report", "artifact": None}]
        for x in f:
            x["artifact"] = (row["reproducers"] or [None])[0]
        found += f
        print(f"   {row['execs']} execs, cov {row['coverage']}, {len(f)} finding(s)", flush=True)
        rows.append({k: v for k, v in row.items() if k not in ("log", "saved")})
    reg = merge({"failures": []}, found)
    reg["fuzz"] = {"seconds_per_target": a.seconds, "targets": rows, "sanitizers": ["address", "undefined"], "engine": "libFuzzer"}
    if a.ocudu_dir:
        try:
            reg["fuzz"]["ocudu_commit"] = subprocess.run(["git", "-C", a.ocudu_dir, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10).stdout.strip() or None
        except (OSError, subprocess.SubprocessError):
            pass
    stamp(reg, "fuzz")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(reg, open(a.out, "w"), indent=2)
    print(f"{len(found)} finding(s) across {len(rows)} target(s); wrote {a.out}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
