"""oran-homelab command line."""

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from datetime import datetime, timezone

from . import doctor as doc
from .config import load, validate
from .schemas import SCHEMA_VERSION
from .render import OPEN5GS_FILES, patch_open5gs, render_gnb, render_srsue
from . import sim as simtools
from . import report as rep
from . import schemas
from . import trace as tr
from .system import Host

OUT_DIR = os.path.expanduser("~/.oran-homelab")


class Ctx:
    def __init__(self, host, dry_run: bool):
        self.host, self.dry = host, dry_run

    def sudo(self, cmd: list[str], stdin: str | None = None) -> bool:
        full = cmd if os.geteuid() == 0 else ["sudo"] + cmd
        print("+", shlex.join(full))
        if self.dry:
            return True
        import subprocess
        return subprocess.run(full, input=stdin, text=True).returncode == 0


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def git_commit() -> str | None:
    """Commit the tools are running from (CI sha, else the checkout's HEAD), so the dashboard can say which commit a result belongs to."""
    sha = os.environ.get("GITHUB_SHA")
    if not sha:
        try:
            sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=os.path.dirname(os.path.abspath(__file__)), capture_output=True, text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return None
    return sha if re.fullmatch(r"[0-9a-f]{7,40}", sha or "") else None


def write_json(path: str, data: dict) -> None:
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def detect_uplink(host) -> str:
    m = re.search(r"dev\s+(\S+)", host.run(["ip", "route", "get", "1.1.1.1"]).out)
    return m.group(1) if m else ""


def doctor_doc(results) -> dict:
    return {"kind": "doctor", "schema_version": SCHEMA_VERSION, "generated_at": now_iso(), "commit": git_commit(),
            "results": [{"status": r.status, "name": r.name, "msg": r.msg, "fix": r.fix} for r in results]}


def cmd_doctor(args, cfg, ctx) -> int:
    results = doc.run_all(ctx.host, cfg)
    print(doc.format_results(results))
    if args.json:
        write_json(args.json, doctor_doc(results))
        print(f"\nwrote {args.json}")
    return 1 if any(r.status == doc.FAIL for r in results) else 0


def cmd_check_config(args, cfg, ctx) -> int:
    results = doc.check_config(cfg) + doc.check_gnb_config(ctx.host, cfg)
    print(doc.format_results(results))
    return 1 if any(r.status == doc.FAIL for r in results) else 0


def cmd_render(args, cfg, ctx) -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, "gnb.yml")
    with open(path, "w") as f:
        f.write(render_gnb(cfg))
    print(f"wrote {path}")
    return 0


def cmd_install_core(args, cfg, ctx) -> int:
    return 0 if all([
        ctx.sudo(["apt-get", "install", "-y", "software-properties-common", "gnupg"]),
        ctx.sudo(["add-apt-repository", "-y", "ppa:open5gs/latest"]),
        ctx.sudo(["apt-get", "update"]),
        ctx.sudo(["apt-get", "install", "-y", "open5gs"]),
    ]) else 1


def cmd_apply_core(args, cfg, ctx) -> int:
    files = {n: ctx.host.read(f"{cfg.open5gs_dir}/{n}") for n in OPEN5GS_FILES}
    files = {n: t for n, t in files.items() if t}
    if not files:
        print(f"cannot read Open5GS configs in {cfg.open5gs_dir}; is Open5GS installed (and are you root?)", file=sys.stderr)
        return 1
    patched = patch_open5gs(files, cfg)
    for name, text in patched.items():
        p = f"{cfg.open5gs_dir}/{name}"
        ctx.sudo(["cp", p, p + ".oran-bak"])
        ctx.sudo(["tee", p], stdin=text)
    if patched:
        ctx.sudo(["systemctl", "restart", "open5gs-nrfd", "open5gs-amfd"])
    else:
        print("Open5GS already matches homelab.toml.")
    return 0


def cmd_provision(args, cfg, ctx) -> int:
    if not cfg.sims:
        print("no [[sim]] entries in homelab.toml", file=sys.stderr)
        return 1
    dbctl = ctx.host.which("open5gs-dbctl")
    if not dbctl:
        print("open5gs-dbctl not found. Add subscribers in the Open5GS WebUI (http://localhost:9999) with the values from homelab.toml.", file=sys.stderr)
        return 1
    ok = True
    for s in cfg.sims:
        # dbctl add_ue_with_apn is idempotent enough: re-adding an IMSI reports it exists, which is fine.
        ok &= ctx.sudo([dbctl, "add_ue_with_apn", s.imsi, s.key, s.opc, s.apn])
    return 0 if ok else 1


def provision_sim(ctx, s) -> bool:
    dbctl = ctx.host.which("open5gs-dbctl")
    if not dbctl:
        print("open5gs-dbctl not found. Add the subscriber in the Open5GS WebUI (http://localhost:9999) "
              f"with IMSI {s.imsi} and the Ki/OPc written to the card.", file=sys.stderr)
        return False
    return ctx.sudo([dbctl, "add_ue_with_apn", s.imsi, s.key, s.opc, s.apn])


def cmd_program_sim(args, cfg, ctx) -> int:
    """Writes one [[sim]] to a sysmocom card with pySim, then adds the same subscriber to Open5GS.

    Without --write it only prints the command (the ADM1 PIN masked), because three wrong ADM1 attempts lock a card
    for good and a write cannot be undone.
    """
    if not cfg.sims:
        print("no [[sim]] entries in homelab.toml", file=sys.stderr)
        return 1
    if not 0 <= args.sim_index < len(cfg.sims):
        print(f"--sim-index {args.sim_index} is outside the {len(cfg.sims)} [[sim]] entries.", file=sys.stderr)
        return 1
    s = cfg.sims[args.sim_index]
    write = args.write and not ctx.dry
    adm = os.environ.get(simtools.ADM_ENV)
    problem = simtools.check_adm(adm)
    if problem and write:
        print(f"Cannot write the card: {problem}", file=sys.stderr)
        return 1
    tool = simtools.find_pysim(ctx.host)
    if not tool:
        if write:
            print("pySim is not installed. Install it: git clone https://github.com/osmocom/pysim && "
                  "pip install -r pysim/requirements.txt, and put pySim-prog.py on PATH. A PC/SC reader and pcscd are also needed "
                  "(sudo apt install pcscd pcsc-tools).", file=sys.stderr)
            return 1
        tool = simtools.PYSIM_NAMES[0]
    shown = simtools.build_pysim_command(tool, s, cfg.plmn, args.reader, args.card_type, adm or "", mask_adm=True)
    print("+", shlex.join(shown))
    if not write:
        if problem:
            print(f"Note: {problem}")
        print("Nothing was written. Re-run with --write to program the card. A card accepts only three wrong ADM1 attempts "
              "before it locks for good, so check the PIN first. Open5GS is updated after a successful write.")
        return 0
    if adm is None:
        print("No ADM1 PIN available; refusing to write the card.", file=sys.stderr)
        return 1
    cmd = simtools.build_pysim_command(tool, s, cfg.plmn, args.reader, args.card_type, adm)
    proc = ctx.host.run(cmd, timeout=120)
    if proc.rc != 0:
        tail = "\n".join(proc.out.strip().splitlines()[-5:]).replace(adm, "********")
        print(f"pySim failed (exit {proc.rc}). The Open5GS database was not changed.\n{tail}", file=sys.stderr)
        return 1
    print(f"Card written for IMSI {s.imsi}.")
    return 0 if provision_sim(ctx, s) else 1


def cmd_nat(args, cfg, ctx) -> int:
    iface = cfg.uplink_iface or detect_uplink(ctx.host)
    if not iface:
        print("could not detect the uplink interface; set core.uplink_iface in homelab.toml", file=sys.stderr)
        return 1
    ok = ctx.sudo(["sysctl", "-w", "net.ipv4.ip_forward=1"])
    if "ogstun" not in ctx.host.run(["ip", "-br", "link"]).out:
        gw = re.sub(r"\.\d+/", ".1/", cfg.ue_subnet)
        ok &= ctx.sudo(["ip", "tuntap", "add", "name", "ogstun", "mode", "tun"])
        ok &= ctx.sudo(["ip", "addr", "add", gw, "dev", "ogstun"])
        ok &= ctx.sudo(["ip", "link", "set", "ogstun", "up"])
    rule = ["POSTROUTING", "-s", cfg.ue_subnet, "!", "-o", "ogstun", "-j", "MASQUERADE"]
    if ctx.host.run(["iptables", "-t", "nat", "-C"] + rule).rc != 0:
        ok &= ctx.sudo(["iptables", "-t", "nat", "-A"] + rule)
    fwd = ["FORWARD", "-s", cfg.ue_subnet, "-j", "ACCEPT"]
    if ctx.host.run(["iptables", "-C"] + fwd).rc != 0:
        ok &= ctx.sudo(["iptables", "-I"] + fwd)
    back = ["FORWARD", "-d", cfg.ue_subnet, "-j", "ACCEPT"]
    if ctx.host.run(["iptables", "-C"] + back).rc != 0:
        ok &= ctx.sudo(["iptables", "-I"] + back)
    print(f"NAT for {cfg.ue_subnet} out via {iface} (not persistent across reboot: run persist-nat for that).")
    return 0 if ok else 1


NAT_UNIT = "/etc/systemd/system/oran-homelab-nat.service"


def nat_unit(subnet: str) -> str:
    """systemd unit that restores IP forwarding and the UE subnet NAT/forward rules at boot and removes them on stop."""
    rules = [
        ("-t nat", f"POSTROUTING -s {subnet} ! -o ogstun -j MASQUERADE"),
        ("", f"FORWARD -s {subnet} -j ACCEPT"),
        ("", f"FORWARD -d {subnet} -j ACCEPT"),
    ]
    add = [f"ExecStart=/bin/sh -c 'iptables {t} -C {r} 2>/dev/null || iptables {t} {'-A' if 'POSTROUTING' in r else '-I'} {r}'" for t, r in rules]
    rm = [f"ExecStop=-/bin/sh -c 'iptables {t} -D {r}'" for t, r in rules]
    unit = "\n".join([
        "# Generated by oran-homelab persist-nat. Remove with: oran-homelab unpersist-nat",
        "[Unit]", "Description=ORAN homelab NAT for the UE subnet", "After=network-online.target", "Wants=network-online.target",
        "", "[Service]", "Type=oneshot", "RemainAfterExit=yes",
        "ExecStart=/bin/sh -c 'sysctl -w net.ipv4.ip_forward=1'", *add, *rm,
        "", "[Install]", "WantedBy=multi-user.target", ""])
    return unit.replace("iptables  ", "iptables ")


def cmd_persist_nat(args, cfg, ctx) -> int:
    ok = ctx.sudo(["tee", NAT_UNIT], stdin=nat_unit(cfg.ue_subnet))
    ok &= ctx.sudo(["systemctl", "daemon-reload"])
    ok &= ctx.sudo(["systemctl", "enable", "--now", "oran-homelab-nat.service"])
    print("NAT and IP forwarding for the UE subnet now come back after a reboot. Undo with: oran-homelab unpersist-nat")
    return 0 if ok else 1


def cmd_unpersist_nat(args, cfg, ctx) -> int:
    # Stopping the unit removes its rules. IP forwarding is left on because other software may rely on it.
    ok = ctx.sudo(["systemctl", "disable", "--now", "oran-homelab-nat.service"])
    ok &= ctx.sudo(["rm", "-f", NAT_UNIT])
    ok &= ctx.sudo(["systemctl", "daemon-reload"])
    print("Removed oran-homelab-nat.service and its rules. IP forwarding stays enabled (sudo sysctl -w net.ipv4.ip_forward=0 to turn it off).")
    return 0 if ok else 1


def cmd_up(args, cfg, ctx) -> int:
    for step in (cmd_apply_core, cmd_provision, cmd_nat, cmd_render):
        if step(args, cfg, ctx):
            return 1
    results = doc.run_all(ctx.host, cfg)
    print(doc.format_results(results))
    if any(r.status == doc.FAIL for r in results) and not ctx.dry:
        print("\nNot starting the gNB: fix the failures above first.", file=sys.stderr)
        return 1
    cmd = [cfg.gnb_binary, "-c", os.path.join(OUT_DIR, "gnb.yml")]
    print("+", shlex.join(cmd))
    if not ctx.dry:
        os.execvp(cmd[0], cmd)
    return 0


def cmd_trace(args, cfg, ctx) -> int:
    lines: list[str] = []
    for path in [args.gnb_log] + list(args.core_log):
        text = ctx.host.read(os.path.expanduser(path))
        if text is None:
            print(f"cannot read {path}", file=sys.stderr)
            if path == args.gnb_log:
                return 2
            continue
        lines += text.splitlines()
    rep = tr.analyse(lines)
    print(tr.format_report(rep))
    if args.json:
        write_json(args.json, {**json.loads(tr.to_json(rep)), "generated_at": now_iso(), "suite": "ci_attach", "commit": git_commit()})
        print(f"\nwrote {args.json}")
    return 0 if rep.complete else 1


def cmd_bench(args, cfg, ctx) -> int:
    """Records a manual phone test into the dashboard's data folder (same record the dashboard's form writes)."""
    from . import history
    data = {"phone_model": args.phone, "result": args.result, "notes": args.notes, "commit": args.commit or git_commit(), "band": args.band}
    try:
        rid = history.record_bench(os.path.expanduser(args.data), data)
    except (history.BenchError, OSError) as e:
        print(f"cannot record: {e}", file=sys.stderr)
        return 2
    print(f"recorded {rid} in {args.data}")
    return 0


def cmd_selftest(args, cfg, ctx) -> int:
    """Hardware-free attach test: gNB + srsUE over ZMQ against the local Open5GS, then trace the log."""
    import subprocess
    import time
    if not cfg.sims:
        print("selftest needs a [[sim]] entry", file=sys.stderr)
        return 2
    for tool in (cfg.gnb_binary, "srsue"):
        if not ctx.host.which(tool):
            print(f"{tool} not found on PATH (srsue comes from srsRAN_4G, build it with ZMQ support).", file=sys.stderr)
            return 2
    os.makedirs(OUT_DIR, exist_ok=True)
    gnb_yml, ue_conf = os.path.join(OUT_DIR, "gnb-zmq.yml"), os.path.join(OUT_DIR, "ue-zmq.conf")
    open(gnb_yml, "w").write(render_gnb(cfg, zmq=True))
    open(ue_conf, "w").write(render_srsue(cfg))
    for step in (cmd_apply_core, cmd_provision):
        if step(args, cfg, ctx):
            return 1
    if ctx.dry:
        return 0
    open("/tmp/gnb.log", "w").close()
    gnb = subprocess.Popen(["sudo", cfg.gnb_binary, "-c", gnb_yml], stdout=subprocess.DEVNULL)
    try:
        time.sleep(5)
        ue = subprocess.Popen(["sudo", "srsue", ue_conf], stdout=subprocess.DEVNULL)
        try:
            time.sleep(args.timeout)
        finally:
            ue.terminate()
    finally:
        gnb.terminate()
    return cmd_trace(args, cfg, ctx)


def cmd_report(args, cfg, ctx) -> int:
    """Bundles doctor, trace, soak, spec-coverage and logs into a redacted zip plus a standalone report.html."""
    host = ctx.host
    sections: dict = {}
    if cfg is not None:
        sections["doctor"] = doctor_doc(doc.run_all(host, cfg))
    logs: dict[str, str] = {}
    for i, path in enumerate([args.gnb_log] + list(args.core_log)):
        text = host.read(os.path.expanduser(path))
        if text is not None:
            logs[f"{i}-{os.path.basename(path) or 'log'}"] = text
    gnb_text = logs.get(f"0-{os.path.basename(args.gnb_log)}")
    if gnb_text is not None:
        lines = [ln for t in logs.values() for ln in t.splitlines()]
        sections["trace"] = {**json.loads(tr.to_json(tr.analyse(lines))), "generated_at": now_iso()}
    else:
        sections["trace"] = rep.newest_of_kind(args.data, "trace")
    sections["soak"] = rep.load_json(args.soak) if args.soak else rep.newest_of_kind(args.data, "soak")
    sections["spec_coverage"] = rep.load_json(args.spec) if args.spec else rep.newest_of_kind(args.data, "spec_coverage")
    out = rep.build(sections, logs, cfg, redact=not args.no_redact)
    zip_path = os.path.expanduser(args.out) if args.out else os.path.join(OUT_DIR, "reports", f"oran-report-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.zip")
    os.makedirs(os.path.dirname(os.path.abspath(zip_path)), exist_ok=True)
    rep.write_zip(zip_path, out["files"])
    html_path = os.path.splitext(zip_path)[0] + ".html"
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(out["html"])
    for kind, m in out["manifest"]["sections"].items():
        print(f"{kind:<14} {m['status']}" + (f" ({m['note']})" if m.get("note") else ""))
    counts = out["manifest"]["redaction"]["counts"]
    print("redacted: " + (", ".join(f"{k} x{v}" for k, v in sorted(counts.items())) or "nothing found") if not args.no_redact else "NOT redacted (--no-redact)")
    print(f"wrote {zip_path}\nwrote {html_path}")
    return 0


def cmd_schema(args, cfg, ctx) -> int:
    """`schema` lists the output kinds; `schema KIND` prints its JSON schema; `schema validate FILE` checks an output file."""
    rest = args.rest
    if rest[:1] == ["validate"]:
        if len(rest) != 2:
            print("usage: oran-homelab schema validate FILE", file=sys.stderr)
            return 2
        try:
            with open(os.path.expanduser(rest[1]), encoding="utf-8") as f:
                problems = schemas.validate(json.load(f))
        except (OSError, ValueError) as e:
            print(f"cannot read {rest[1]}: {e}", file=sys.stderr)
            return 2
        print("\n".join(problems) if problems else "valid")
        return 1 if problems else 0
    if not rest:
        print("\n".join(f"{k}  (schema_version {schemas.SCHEMA_VERSION})" for k in schemas.KINDS))
        return 0
    try:
        print(json.dumps(schemas.load_schema(rest[0]), indent=2))
    except KeyError as e:
        print(e.args[0], file=sys.stderr)
        return 2
    return 0


def cmd_ladder(args, cfg, ctx) -> int:
    """Per-UE message ladder from the gNB pcaps and logs; exit 1 when any UE or setup failed."""
    import glob
    from . import ladder
    from .ladder_svg import render_ue
    pcaps = [os.path.expanduser(p) for p in args.pcap] or sorted(glob.glob("/tmp/gnb_*.pcap"))
    read = lambda path: open(os.path.expanduser(path), encoding="utf-8", errors="replace").read().splitlines() if os.path.exists(os.path.expanduser(path)) else None  # noqa: E731
    gnb = read(args.gnb_log)
    cores = [x for x in (read(p) for p in args.core_log) if x]
    if not pcaps and not gnb:
        print("No pcaps or gNB log found. Enable the pcap section in the gNB config (`oran-homelab render` does) and pass --pcap FILE (repeatable) or --gnb-log.", file=sys.stderr)
        return 2
    try:
        doc = ladder.build(pcaps=pcaps, gnb_log=gnb, core_logs=cores, log_utc_offset_hours=args.log_utc_offset)
    except (OSError, ValueError) as e:
        print(f"cannot read capture: {e}", file=sys.stderr)
        return 2
    print(ladder.format_text(doc))
    if args.json:
        write_json(args.json, {**doc, "generated_at": now_iso()})
        print(f"\nwrote {args.json}")
    if args.svg_dir:
        os.makedirs(args.svg_dir, exist_ok=True)
        for u in doc["ues"]:
            path = os.path.join(args.svg_dir, f"ue{u['index']}.svg")
            with open(path, "w", encoding="utf-8") as f:
                f.write(render_ue(doc, u))
            print(f"wrote {path}")
    return 1 if doc["summary"]["failed"] or not doc["summary"]["ues"] else 0


def cmd_dashboard(args, cfg, ctx) -> int:
    """Serves the diagnostics dashboard over a folder of tool JSON outputs (trace/doctor/soak/spec-coverage)."""
    if getattr(args, "snapshot", None):
        from . import demo
        return demo.write_snapshot(args.snapshot)
    if getattr(args, "demo", False):
        from . import demo
        return demo.serve_demo(args.host, args.port, args.demo_fixtures)
    from . import dashboard
    routes = []
    if args.live:
        from .live_panel import LivePanel
        ws = None
        if args.metrics_ws:
            host, _, port = args.metrics_ws.rpartition(":")
            ws = (host or "127.0.0.1", int(port or 8001))
        routes.append(LivePanel.from_files(os.path.expanduser(args.gnb_log), os.path.expanduser(args.metrics_json) if args.metrics_json else None, args.replay, ws))
        src = ([f"metrics at ws://{ws[0]}:{ws[1]}"] if ws else []) + ([args.metrics_json] if args.metrics_json else [])
        print(f"Live gNB view at /live: following {args.gnb_log}" + (" and " + " and ".join(src) if src else " (no --metrics-ws, so no RSRP/SNR/BLER/throughput)") + (" from the start" if args.replay else ""))
    return dashboard.serve(os.path.expanduser(args.data), args.host, args.port, args.plugins, routes, args.revisit, args.repo)



def cmd_gaps(args, cfg, ctx) -> int:
    """What the gNB is missing. Actions: show (default), snapshot (append totals to gaps-history.jsonl), issues (open GitHub issues)."""
    from . import gaps
    data = os.path.expanduser(args.data)
    if not os.path.isdir(data):
        print(f"{data} is not a folder. Put spec_coverage scan JSON (and trace/doctor JSON) there, or pass --data.", file=sys.stderr)
        return 2
    action = args.rest[0] if args.rest else "show"
    model = gaps.build(data, args.revisit, args.repo)
    if action == "snapshot":
        line = gaps.snapshot(data, args.revisit)
        print(json.dumps(line) if line else "No change since the last snapshot.")
        return 0
    if action == "issues":
        if not args.create:
            todo = [i for i in model["items"] if i["issue"]["state"] == "none" and {t["id"]: t["rank"] for t in model["tiers"]}[i["tier"]] <= {t["id"]: t["rank"] for t in model["tiers"]}[args.tier]]
            print(f"{len(todo)} item(s) in tier {args.tier} or above have no issue yet. Add --create to open them on {args.repo} (needs `gh auth login`), {args.limit} at a time.")
            return 0
        made = gaps.create_issues(data, model, args.tier, args.limit)
        for m in made:
            print(m.get("url") or f"FAILED {m['id']}: {m['error']}")
        return 1 if any("error" in m for m in made) else 0
    if action != "show":
        print(f"unknown gaps action {action!r}: use show, snapshot or issues", file=sys.stderr)
        return 2
    if args.json:
        write_json(args.json, model)
    print(gaps.render_text(model, args.tier, args.protocol, args.limit))
    return 0


def cmd_live_summary(args, cfg, ctx) -> int:
    """Replays a gNB log and saved metrics through the live monitor and prints where things ended up."""
    from . import live
    snap = live.replay_files(os.path.expanduser(args.gnb_log), os.path.expanduser(args.metrics_json) if args.metrics_json else None).snapshot()
    print(live.format_summary(snap))
    return 0


COMMANDS = {"live-summary": cmd_live_summary, "ladder": cmd_ladder, "bench": cmd_bench, "gaps": cmd_gaps, "report": cmd_report, "schema": cmd_schema, "dashboard": cmd_dashboard, "check-config": cmd_check_config, "selftest": cmd_selftest, "trace": cmd_trace, "doctor": cmd_doctor, "render": cmd_render, "install-core": cmd_install_core,
            "apply-core": cmd_apply_core, "provision": cmd_provision, "program-sim": cmd_program_sim, "nat": cmd_nat, "persist-nat": cmd_persist_nat, "unpersist-nat": cmd_unpersist_nat, "up": cmd_up}


def main(argv=None, host=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["soak"]:  # sibling tools behind the one entry point
        from oran_soak.cli import main as soak_main
        return soak_main(argv[1:])
    if argv[:1] == ["spec-coverage"]:
        from spec_coverage.cli import main as spec_main
        return spec_main(argv[1:])
    p = argparse.ArgumentParser(prog="oran-homelab", description="USRP B210 + Open5GS + OCUDU gNB homelab tooling")
    p.add_argument("command", choices=[*COMMANDS, "soak", "spec-coverage"])
    p.add_argument("rest", nargs="*", help="schema: KIND, or `validate FILE`")
    p.add_argument("-c", "--config", default="homelab.toml")
    p.add_argument("--gnb-log", default="/tmp/gnb.log", help="trace: gNB log file")
    p.add_argument("--core-log", action="append", default=[], help="trace: extra core log, e.g. /var/log/open5gs/amf.log (repeatable)")
    p.add_argument("--json", help="trace/doctor: also write the machine-readable report here")
    p.add_argument("--pcap", action="append", default=[], help="ladder: gNB pcap (ngap/f1ap/e1ap/mac), repeatable; default /tmp/gnb_*.pcap")
    p.add_argument("--svg-dir", help="ladder: also write one SVG ladder per UE into this folder")
    p.add_argument("--log-utc-offset", type=float, default=0.0, help="ladder: hours the logs' local clock is ahead of UTC (only needed with logs and no pcap)")
    p.add_argument("--timeout", type=int, default=40, help="selftest: seconds to wait for the attach")
    p.add_argument("--sim-index", type=int, default=0, help="program-sim: which [[sim]] entry to write (0 is the first)")
    p.add_argument("--reader", type=int, default=0, help="program-sim: PC/SC reader number")
    p.add_argument("--card-type", default="sysmoISIM-SJA2", choices=simtools.CARD_TYPES, help="program-sim: sysmocom card model")
    p.add_argument("--write", action="store_true", help="program-sim: really write the card (default only prints the command)")
    p.add_argument("--data", default=os.path.join(OUT_DIR, "runs"), help="dashboard: folder of tool JSON outputs to show")
    p.add_argument("--host", default="127.0.0.1", help="dashboard: address to listen on (default this machine only)")
    p.add_argument("--port", type=int, default=8765, help="dashboard: port")
    p.add_argument("--demo", action="store_true", help="dashboard: replay a recorded CI attach and a simulated soak run (no hardware needed)")
    p.add_argument("--demo-fixtures", action="store_true", help="dashboard --demo: also load INVENTED sample runs (doctor, soak, fuzz, bench) so every panel has data")
    p.add_argument("--snapshot", metavar="FILE", help="dashboard: write the demo as one self-contained HTML file and exit")
    p.add_argument("--out", help="report: where to write the .zip (the .html goes beside it; default ~/.oran-homelab/reports/)")
    p.add_argument("--soak", help="report: soak register JSON (default: newest soak output in --data)")
    p.add_argument("--spec", help="report: spec-coverage scan JSON (default: newest scan in --data)")
    p.add_argument("--no-redact", action="store_true", help="report: keep IMSIs, keys and IPs (only for your own eyes)")
    p.add_argument("--tier", default="homelab", choices=["blocker", "homelab", "lab", "later", "niche"], help="gaps: list items down to this tier (default homelab)")
    p.add_argument("--protocol", help="gaps show: only this protocol (rrc, ngap, f1ap, e1ap, mac, revisit, register, doctor)")
    p.add_argument("--limit", type=int, default=25, help="gaps: items per tier to print, or issues to open per run")
    p.add_argument("--revisit", help="gaps/dashboard: path to docs/revisit.md (default: the one in this checkout)")
    p.add_argument("--repo", default="JSalenger/ORAN", help="gaps/dashboard: GitHub repo that issue links point at")
    p.add_argument("--create", action="store_true", help="gaps issues: really open the issues (default only counts them)")
    p.add_argument("--phone", help="bench: phone model, e.g. \"Pixel 8\"")
    p.add_argument("--result", choices=["pass", "partial", "fail"], help="bench: how the test went")
    p.add_argument("--notes", default="", help="bench: what you saw (band, signal, what broke)")
    p.add_argument("--commit", help="bench: gNB commit tested (default: this checkout's HEAD)")
    p.add_argument("--band", help="bench: band or ARFCN used")
    p.add_argument("--plugins", action="append", default=[], metavar="DIR", help="dashboard: extra folder of panel plugins (*.py and *.panel.json), repeatable")
    p.add_argument("--live", action="store_true", help="dashboard: add the live gNB view (/live), following --gnb-log and --metrics-json")
    p.add_argument("--metrics-ws", nargs="?", const="127.0.0.1:8001", help="dashboard --live: subscribe to the gNB's JSON metrics over its remote-control WebSocket (default 127.0.0.1:8001; needs remote_control.enabled and metrics.enable_json in the gNB config)")
    p.add_argument("--metrics-json", help="dashboard --live: JSON metrics saved to a file, one report per line (for recordings; the gNB itself serves them over --metrics-ws)")
    p.add_argument("--replay", action="store_true", help="dashboard --live: read the files from their start (review a finished run) instead of only new lines")
    p.add_argument("--dry-run", action="store_true", help="print the privileged commands instead of running them")
    args = p.parse_args(argv)
    if args.command == "bench" and not (args.phone and args.result):
        p.error("bench needs --phone and --result")
    if args.command in ("dashboard", "gaps", "bench", "ladder", "live-summary"):  # need no homelab.toml
        return COMMANDS[args.command](args, None, None)
    if args.command == "schema":  # needs no homelab.toml
        return cmd_schema(args, None, None)
    try:
        cfg = load(args.config)
    except OSError as e:
        if args.command == "report":
            print(f"note: {args.config} not readable, the report will have no doctor section.", file=sys.stderr)
            return cmd_report(args, None, Ctx(host or Host(), args.dry_run))
        print(f"cannot read {args.config}: {e}. Copy homelab.example.toml to homelab.toml.", file=sys.stderr)
        return 2
    if args.command in ("render", "apply-core", "provision", "program-sim", "persist-nat", "up"):
        errs = validate(cfg)
        if errs:
            print("\n".join(errs), file=sys.stderr)
            return 2
    return COMMANDS[args.command](args, cfg, Ctx(host or Host(), args.dry_run))
