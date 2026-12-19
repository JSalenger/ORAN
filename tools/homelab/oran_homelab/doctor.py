"""Setup doctor: checks everything around the gNB that makes B210 first-use painful."""

import json
import re
from dataclasses import dataclass

from .bands import BANDS, SRATE_MHZ, arfcn_to_mhz, regime_for
from .config import Config, validate
from .devices import DEVICES, EXPERIMENTAL_WARNING, parse_find
from .render import effective_arfcn, render_gnb

PASS, WARN, FAIL, INFO = "PASS", "WARN", "FAIL", "INFO"

ETTUS_VID = "2500"


@dataclass
class Result:
    status: str
    name: str
    msg: str
    fix: str = ""


def check_uhd(h) -> list[Result]:
    if not h.which("uhd_find_devices"):
        return [Result(FAIL, "UHD", "UHD is not installed.",
                       "Ubuntu/Debian: sudo apt install libuhd-dev uhd-host && sudo uhd_images_downloader")]
    ver = h.run(["uhd_config_info", "--version"]).out.strip() or "unknown version"
    res = [Result(PASS, "UHD", f"installed ({ver}).")]
    imgs = h.run(["uhd_config_info", "--images-dir"]).out.strip()
    if imgs and h.exists(imgs) and h.glob(f"{imgs}/usrp_b2*"):
        res.append(Result(PASS, "UHD images", f"B2xx FPGA images found in {imgs}."))
    else:
        res.append(Result(FAIL, "UHD images", "B2xx FPGA/firmware images not found.",
                          "sudo uhd_images_downloader  (or: sudo apt install uhd-host)"))
    return res


def check_usb(h) -> list[Result]:
    found = []
    for d in h.glob("/sys/bus/usb/devices/*"):
        if (h.read(f"{d}/idVendor") or "").strip() == ETTUS_VID:
            found.append((d, (h.read(f"{d}/speed") or "").strip()))
    if not found:
        return [Result(FAIL, "B210 on USB", "No Ettus USRP seen on USB.",
                       "Plug it into a USB 3 port with the supplied cable, then re-run. Check `lsusb` for 2500:0020.")]
    d, speed = found[0]
    if speed in ("5000", "10000", "20000"):
        return [Result(PASS, "B210 on USB", f"found, link speed {speed} Mbit/s (USB 3).")]
    return [Result(FAIL, "B210 on USB", f"found but link speed is {speed or '?'} Mbit/s (USB 2 or worse).",
                   "Use a blue/SS USB 3 port, a short good cable, and avoid hubs. USB 2 cannot carry 20 MHz.")]


def check_udev(h) -> list[Result]:
    rules = h.glob("/etc/udev/rules.d/*uhd*") + h.glob("/lib/udev/rules.d/*uhd*") + h.glob("/usr/lib/udev/rules.d/*uhd*")
    if rules:
        return [Result(PASS, "udev rules", f"present ({rules[0]}).")]
    return [Result(WARN, "udev rules", "UHD udev rules not found; you may need root to open the B210.",
                   "sudo cp /usr/lib/uhd/utils/uhd-usrp.rules /etc/udev/rules.d/ && sudo udevadm control --reload-rules && sudo udevadm trigger")]


def check_cpu(h) -> list[Result]:
    govs = {(h.read(p) or "").strip() for p in h.glob("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_governor")}
    govs.discard("")
    if not govs:
        return [Result(INFO, "CPU governor", "no cpufreq information (VM or unsupported); skipping.")]
    if govs == {"performance"}:
        return [Result(PASS, "CPU governor", "all cores on 'performance'.")]
    return [Result(WARN, "CPU governor", f"governors in use: {', '.join(sorted(govs))}. Frequency scaling causes late/underrun samples.",
                   "sudo cpupower frequency-set -g performance   (or: echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor)")]


def check_clock_sync(h) -> list[Result]:
    """SIB9 time of day (TS 38.331) is taken from the host clock, so it has to be disciplined."""
    tdc = h.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"])
    if tdc.rc == 0 and tdc.out.strip() in ("yes", "no"):
        if tdc.out.strip() == "yes":
            return [Result(PASS, "Clock sync", "host clock is synchronised (timedatectl).")]
        synced = False
    else:
        chrony = h.run(["chronyc", "tracking"])
        if chrony.rc != 0:
            return [Result(INFO, "Clock sync", "could not tell whether the host clock is synchronised "
                           "(no timedatectl/chronyc).")]
        synced = "Leap status     : Normal" in chrony.out
        if synced:
            return [Result(PASS, "Clock sync", "host clock is synchronised (chrony).")]
    return [Result(WARN, "Clock sync", "host clock is not synchronised; phones that use SIB9 time of day will "
                   "set a wrong clock.",
                   "sudo timedatectl set-ntp true   (or install chrony), then wait for synchronisation. "
                   "A GPSDO-disciplined clock also works.")]


def check_config(cfg: Config) -> list[Result]:
    errs = validate(cfg)
    if errs:
        return [Result(FAIL, "homelab.toml", e) for e in errs]
    res = [Result(PASS, "homelab.toml", "values are consistent (PLMN, SIM identities, band).")]
    band = BANDS[cfg.band]
    arfcn = effective_arfcn(cfg)
    mhz = arfcn_to_mhz(arfcn)
    half = cfg.bandwidth_mhz / 2
    if band.dl_low_mhz + half <= mhz <= band.dl_high_mhz - half:
        res.append(Result(PASS, "Frequency", f"ARFCN {arfcn} = {mhz:.3f} MHz, inside n{cfg.band} with {cfg.bandwidth_mhz} MHz."))
    else:
        res.append(Result(FAIL, "Frequency", f"ARFCN {arfcn} = {mhz:.3f} MHz leaves n{cfg.band} "
                          f"({band.dl_low_mhz}-{band.dl_high_mhz} MHz) with {cfg.bandwidth_mhz} MHz bandwidth.",
                          "Pick a dl_arfcn that puts the whole channel inside the band."))
    dev = DEVICES[cfg.device]
    if mhz > dev.max_mhz or mhz < dev.min_mhz:
        res.append(Result(FAIL, f"{dev.title} range", f"{mhz:.0f} MHz is outside the {dev.title} range "
                          f"({dev.min_mhz:g} MHz - {dev.max_mhz:g} MHz). {dev.note}".rstrip(),
                          "Pick a band the radio covers." if cfg.device != "b210" else ""))
    if cfg.tx_gain > dev.max_tx_gain or cfg.rx_gain > dev.max_rx_gain or cfg.tx_gain < 0 or cfg.rx_gain < 0:
        res.append(Result(FAIL, "Gain", f"{dev.title} gain range is tx 0-{dev.max_tx_gain:g} dB, rx 0-{dev.max_rx_gain:g} dB.",
                          "Lower the value in homelab.toml."))
    elif cfg.tx_gain > 80 and cfg.device == "b210":
        res.append(Result(WARN, "Gain", f"tx_gain {cfg.tx_gain:g} is high; harmonics/spurs grow and you radiate further than you may be allowed to.",
                          "Start near 60-70 with the phone close, or cabled via attenuators."))
    else:
        res.append(Result(PASS, "Gain", f"tx {cfg.tx_gain:g} dB, rx {cfg.rx_gain:g} dB, srate {SRATE_MHZ[cfg.bandwidth_mhz]} MS/s."))
    if cfg.clock == "internal":
        res.append(Result(INFO, "Clock", f"using the {dev.title}'s internal oscillator (about +-2 ppm). Phones usually attach, but "
                          "an external 10 MHz/GPSDO (radio.clock = \"external\" or \"gpsdo\") is more stable, especially above 3 GHz."))
    else:
        res.append(Result(INFO, "Clock", f"configured for {cfg.clock} reference. The gNB fails to start if the B210 sees no lock, so check wiring first."))
    return res


# gNB validation messages and what they mean for a B210 user: (regular expression, explanation, fix).
GNB_MESSAGES = [
    (r"Invalid DL ARFCN=(\d+) for band (\d+)\. Cause: ([^\n]*)",
     "The gNB rejects dl_arfcn {0} for band n{1}. {2}",
     "Pick a dl_arfcn that the band allows, for example the one in homelab.example.toml."),
    (r"(?i)channel bandwidth",
     "The channel bandwidth is not supported for this band and subcarrier spacing.",
     "Pick a bandwidth the band allows (for example 10 or 20 MHz) in homelab.toml."),
    (r"\bSSB\b",
     "The gNB cannot place the synchronisation signal (SSB) for this frequency and subcarrier spacing.",
     "Change dl_arfcn or the bandwidth so an SSB position exists inside the channel."),
    (r"\bPRACH\b",
     "The random access (PRACH) settings are not valid for this band and duplex mode.",
     "Remove custom PRACH settings from the gNB config and let the gNB derive them."),
    (r"(?i)\bsoapy\b",
     "This gnb was built without the experimental SoapySDR radio, or the SoapySDR settings are not valid.",
     "Rebuild OCUDU from the JSalenger/ocudu fork with -DENABLE_SOAPY=ON (needs libsoapysdr-dev)."),
    (r"\b(PLMN|TAC)\b",
     "The PLMN or tracking area code is not accepted by the gNB.",
     "Check site.plmn and site.tac in homelab.toml (PLMN is 5 or 6 digits, TAC is 1 to 16777215)."),
]


def explain_gnb_error(output: str) -> tuple[str, str]:
    """Turns the gNB validation output into a plain-language message and a fix."""
    for pattern, msg, fix in GNB_MESSAGES:
        m = re.search(pattern, output)
        if m:
            return msg.format(*m.groups()), fix
    lines = [ln.strip() for ln in output.splitlines() if ln.strip() and not ln.startswith("--==")]
    detail = " ".join(lines[-3:]) if lines else "no output"
    return f"The gNB rejected the generated configuration: {detail}", "Run `oran-homelab render` and `gnb --check_config -c ~/.oran-homelab/gnb.yml` to see the full message."


def check_gnb_config(h, cfg: Config) -> list[Result]:
    """Runs `gnb --check_config` on the rendered configuration and reports the outcome in plain language."""
    if validate(cfg):
        return []  # check_config already reports these.
    if not h.which(cfg.gnb_binary):
        return [Result(WARN, "gNB config check", f"{cfg.gnb_binary} not found, so the rendered gNB config was not validated.",
                       "Build OCUDU (see docs/homelab.md) or set gnb_binary in homelab.toml.")]
    path = h.write_temp(render_gnb(cfg))
    proc = h.run([cfg.gnb_binary, "--check_config", "-c", path], timeout=60)
    if "--check_config" in proc.out and "not expected" in proc.out:
        return [Result(WARN, "gNB config check", "this gnb is too old to have --check_config, so the rendered config was not validated.",
                       "Rebuild gnb from the JSalenger/ocudu fork (pull request \"Add gnb --check_config validation-only mode\").")]
    if proc.rc != 0:
        msg, fix = explain_gnb_error(proc.out)
        return [Result(FAIL, "gNB config check", msg, fix)]
    m = re.search(r"config_summary:\s*(\{.*\})", proc.out)
    if not m:
        return [Result(WARN, "gNB config check", "gnb accepted the config but printed no summary.")]
    try:
        cell = json.loads(m.group(1))["cells"][0]
    except (ValueError, KeyError, IndexError):
        return [Result(WARN, "gNB config check", "gnb accepted the config but the summary could not be read.")]
    res = [Result(PASS, "gNB config check",
                  f"gnb accepts the config: DL ARFCN {cell.get('dl_arfcn')}, SSB ARFCN {cell.get('ssb_arfcn')}, "
                  f"CORESET0 index {cell.get('coreset0_index')}, PRACH config index {cell.get('prach_config_index')}.")]
    if cell.get("dl_arfcn") != effective_arfcn(cfg):
        res.append(Result(WARN, "gNB config check", f"gnb uses DL ARFCN {cell.get('dl_arfcn')} but homelab.toml implies {effective_arfcn(cfg)}.",
                          "Run `oran-homelab render` again and use that file."))
    return res


# What UHD prints when the B200 series cannot lock to the selected reference.
CLOCK_LOCK_FAILURE = re.compile(r"(?i)(failed to lock|not locked|lock.*timed? ?out|timed? ?out.*lock)")


def check_clock(h, cfg: Config) -> list[Result]:
    """Opens the B210 with the configured reference and reports whether it locks. Skipped for the internal clock."""
    if cfg.clock == "internal" or DEVICES[cfg.device].driver != "uhd" or not h.which("uhd_usrp_probe"):
        return []
    src = cfg.clock
    proc = h.run(["uhd_usrp_probe", "--args", f"type=b200,clock_source={src},time_source={src}"], timeout=90)
    if src == "gpsdo" and not re.search(r"(?i)gps_locked|gpsdo", proc.out):
        return [Result(FAIL, "GPSDO", "the B210 reports no GPSDO.",
                       "Fit the GPSDO board, give it a GPS antenna with sky view and wait for lock (a few minutes), "
                       "then run the doctor again.")]
    if proc.rc != 0 or CLOCK_LOCK_FAILURE.search(proc.out):
        what = "10 MHz reference" if src == "external" else "GPSDO"
        return [Result(FAIL, "Clock lock", f"the B210 did not lock to the {what}.",
                       "Check the cable on the REF IN connector, a +7 to +15 dBm 10 MHz sine, and (for gpsdo) the GPS antenna. "
                       "Set radio.clock = \"internal\" to run without it.")]
    return [Result(PASS, "Clock lock", f"the B210 opened with clock_source={src} and time_source={src}.")]

def check_soapy(h, cfg: Config) -> list[Result]:
    """Checks the SoapySDR tools and that the configured device shows up. Always warns that Soapy is experimental."""
    res = [Result(WARN, "SoapySDR support", EXPERIMENTAL_WARNING,
                  "Use a B210 (device = \"b210\") for anything that must work.")]
    if not h.which("SoapySDRUtil"):
        return res + [Result(FAIL, "SoapySDR", "SoapySDRUtil is not installed.",
                             "Ubuntu/Debian: sudo apt install soapysdr-tools, plus the module of your radio "
                             "(soapysdr-module-lms7 for LimeSDR, soapysdr-module-bladerf for bladeRF)")]
    driver = cfg.soapy_driver or DEVICES[cfg.device].soapy_driver
    found = parse_find(h.run(["SoapySDRUtil", "--find"], timeout=60).out)
    if not found:
        return res + [Result(FAIL, "SoapySDR device", "SoapySDRUtil --find sees no radio.",
                             "Plug the radio in, install its SoapySDR module and udev rules, then check `SoapySDRUtil --info`.")]
    names = ", ".join(f"{d.get('driver', '?')} ({d.get('label', d.get('serial', 'no label'))})" for d in found)
    match = [d for d in found if d.get("driver") == driver]
    if not match:
        return res + [Result(FAIL, "SoapySDR device", f"found {names}, but none uses driver '{driver}'.",
                             "Set radio.device or radio.soapy_driver to one of the drivers listed above.")]
    res.append(Result(PASS, "SoapySDR device", f"found {names}; using driver '{driver}'."))
    if len(match) > 1 and "serial=" not in cfg.soapy_args:
        res.append(Result(WARN, "SoapySDR device", f"{len(match)} radios use driver '{driver}'.",
                          "Add radio.soapy_args = \"serial=<serial>\" so the gNB opens the one you mean."))
    return res


def check_device(h, cfg: Config) -> list[Result]:
    if DEVICES[cfg.device].driver == "soapy":
        return check_soapy(h, cfg)
    return check_uhd(h) + check_usb(h) + check_udev(h)


def check_regulatory(cfg: Config) -> list[Result]:
    regime = regime_for(cfg.country) if cfg.country else None
    if regime is None:
        return [Result(FAIL, "Authorisation", "site.country is not set.", "Set site.country to your ISO code, e.g. \"US\".")]
    hint = regime["hints"].get(cfg.band, regime["default"])
    if not cfg.authorised:
        return [Result(FAIL, "Authorisation",
                       f"site.authorised is false. {regime['name']}: {hint}",
                       "Get the licence/permission, or run cabled into a shielded box with attenuators (conducted only), "
                       "then set site.authorised = true. Regulatory text here is a hint, not legal advice.")]
    return [Result(WARN, "Authorisation",
                   f"you state you are authorised to transmit on n{cfg.band}. {regime['name']}: {hint}",
                   "Verify the licence terms (frequency, power, location) yourself.")]


def check_core(h, cfg: Config) -> list[Result]:
    res = []
    if not h.which("open5gs-amfd"):
        return [Result(FAIL, "Open5GS", "Open5GS is not installed.",
                       "oran-homelab install-core   (Ubuntu: uses the open5gs PPA)")]
    res.append(Result(PASS, "Open5GS", "installed."))
    down = [s for s in ("amfd", "smfd", "upfd", "nrfd", "udmd", "udrd", "ausfd")
            if h.run(["systemctl", "is-active", f"open5gs-{s}"]).out.strip() != "active"]
    if down:
        res.append(Result(FAIL, "Open5GS services", f"not running: {', '.join(down)}.",
                          "sudo systemctl restart open5gs-*  then: journalctl -u open5gs-amfd -n 50"))
    else:
        res.append(Result(PASS, "Open5GS services", "AMF, SMF, UPF, NRF, UDM, UDR, AUSF active."))
    amf = h.read(f"{cfg.open5gs_dir}/amf.yaml") or ""
    mcc, mnc = re.search(r"mcc:\s*(\S+)", amf), re.search(r"mnc:\s*(\S+)", amf)
    tac = re.search(r"tac:\s*(\S+)", amf)
    if not amf:
        res.append(Result(WARN, "PLMN/TAC match", f"could not read {cfg.open5gs_dir}/amf.yaml (needs root?)."))
    elif (mcc and mcc.group(1) == cfg.mcc and mnc and mnc.group(1) == cfg.mnc and tac and tac.group(1) == str(cfg.tac)):
        res.append(Result(PASS, "PLMN/TAC match", f"AMF and gNB both use PLMN {cfg.plmn}, TAC {cfg.tac}."))
    else:
        res.append(Result(FAIL, "PLMN/TAC match", "AMF PLMN/TAC differ from homelab.toml; NG setup will be rejected.",
                          "oran-homelab apply-core"))
    return res


def check_nat(h, cfg: Config) -> list[Result]:
    res = []
    fwd = (h.read("/proc/sys/net/ipv4/ip_forward") or "").strip()
    res.append(Result(PASS if fwd == "1" else FAIL, "IP forwarding",
                      "enabled." if fwd == "1" else "disabled: the phone attaches but has no internet.",
                      "" if fwd == "1" else "oran-homelab nat   (or: sudo sysctl -w net.ipv4.ip_forward=1)"))
    ipt = h.run(["iptables", "-t", "nat", "-S", "POSTROUTING"]).out
    if cfg.ue_subnet in ipt and "MASQUERADE" in ipt:
        res.append(Result(PASS, "NAT", f"masquerade rule for {cfg.ue_subnet} present."))
    else:
        res.append(Result(FAIL, "NAT", f"no MASQUERADE rule for {cfg.ue_subnet}.", "oran-homelab nat"))
    if h.run(["systemctl", "is-enabled", "oran-homelab-nat"]).out.strip() == "enabled":
        res.append(Result(PASS, "NAT at boot", "oran-homelab-nat.service is enabled."))
    else:
        res.append(Result(INFO, "NAT at boot", "the NAT rules are lost on reboot.", "oran-homelab persist-nat"))
    if "ogstun" in h.run(["ip", "-br", "link"]).out:
        res.append(Result(PASS, "ogstun", "UPF tunnel interface exists."))
    else:
        res.append(Result(WARN, "ogstun", "ogstun interface not found yet.", "oran-homelab nat creates it; the UPF also creates it when started."))
    return res


def run_all(h, cfg: Config) -> list[Result]:
    out: list[Result] = []
    for part in (check_device(h, cfg), check_clock(h, cfg), check_cpu(h), check_clock_sync(h), check_config(cfg),
                 check_gnb_config(h, cfg), check_regulatory(cfg), check_core(h, cfg), check_nat(h, cfg)):
        out += part
    return out


def format_results(results: list[Result]) -> str:
    lines = []
    for r in results:
        lines.append(f"[{r.status:4}] {r.name}: {r.msg}")
        if r.fix and r.status in (FAIL, WARN):
            lines.append(f"       fix: {r.fix}")
    n = {s: sum(r.status == s for r in results) for s in (PASS, WARN, FAIL)}
    lines.append(f"\n{n[PASS]} passed, {n[WARN]} warnings, {n[FAIL]} failed.")
    return "\n".join(lines)
