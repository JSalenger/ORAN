"""Writes a believable week of dashboard data into tests/fixtures/dashboard (also what the dashboard tests read).

    python3 tests/make_demo_data.py            # regenerate; output is deterministic
    python3 -m oran_homelab dashboard --data tests/fixtures/dashboard

The attach runs are real tracer output from the logs next to this file; the doctor, soak, fuzz and bench runs are invented
to exercise every flag the panels can raise (a regression between commits, a flaky run on one commit, a flapping check).
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from oran_homelab.trace import analyse, to_json  # noqa: E402

OUT = os.path.join(HERE, "fixtures", "dashboard")
C = {i: f"{i}{i}{i}{i}{i}{i}{i}{i}a1b2c3d4e5f60718293a4b5c6d7e8f90" for i in "123456"}


def lines(*names):
    out = []
    for n in names:
        with open(os.path.join(HERE, "fixtures", n), errors="replace") as f:
            out += f.read().splitlines()
    return out


def put(path, doc):
    os.makedirs(os.path.dirname(os.path.join(OUT, path)), exist_ok=True)
    with open(os.path.join(OUT, path), "w") as f:
        json.dump(doc, f, indent=2)
        f.write("\n")


def r(status, name, msg, fix=""):
    return {"status": status, "name": name, "msg": msg, "fix": fix}


def doctor(day, usb_speed=5000, gps="PASS", gov="PASS", nat="PASS", udev="PASS", lock="PASS"):
    return {"kind": "doctor", "generated_at": f"2026-12-{day:02d}T08:00:00Z", "commit": None, "results": [
        r("PASS", "UHD", "installed (4.8.0)."),
        r("PASS", "UHD images", "B2xx FPGA images found."),
        r("PASS" if usb_speed >= 5000 else "FAIL", "B210 on USB", f"found, link speed {usb_speed} Mbit/s.", "" if usb_speed >= 5000 else "Use a USB 3 port and a short, good cable."),
        r(udev, "udev rules", "present." if udev == "PASS" else "UHD udev rules not found.", "" if udev == "PASS" else "Install uhd-host udev rules."),
        r("PASS", "SoapySDR device", "found B210; using driver 'uhd'."),
        r(lock, "Clock lock", "the B210 locked to the gpsdo." if lock == "PASS" else "the B210 did not lock to the gpsdo.", "" if lock == "PASS" else "Check the GPS antenna has sky view and the PPS cable."),
        r(gps, "GPSDO", "GPSDO detected." if gps == "PASS" else "the B210 reports no GPSDO.", "" if gps == "PASS" else "Reseat the GPSDO header."),
        r(gov, "CPU governor", "all cores on 'performance'." if gov == "PASS" else "governors in use: powersave.", "" if gov == "PASS" else "sudo cpupower frequency-set -g performance"),
        r("PASS", "Clock sync", "host clock is synchronised (chrony)."),
        r("PASS", "homelab.toml", "values are consistent (PLMN, SIM identities, band)."),
        r("PASS", "Frequency", "ARFCN 632628 = 3489.420 MHz, inside n78 with 20 MHz."),
        r("WARN", "Authorisation", "you state you are authorised to transmit on n78.", "Verify the licence terms yourself."),
        r("PASS", "Open5GS services", "AMF, SMF, UPF, NRF, UDM, UDR, AUSF active."),
        r("PASS", "PLMN/TAC match", "AMF and gNB both use PLMN 00101, TAC 7."),
        r(nat, "NAT", "masquerade rule present." if nat == "PASS" else "no MASQUERADE rule for 10.45.0.0/16.", "" if nat == "PASS" else "oran-homelab nat"),
    ]}


def main():
    # One week of doctor runs: USB 2 cable fixed on the 14th, governor drifting back, NAT lost after a reboot, GPS lock flapping.
    put("doctor/doctor-01.json", doctor(13, usb_speed=480, gps="FAIL", lock="FAIL", gov="WARN"))
    put("doctor/doctor-02.json", doctor(14, gps="FAIL", lock="FAIL", gov="WARN"))
    put("doctor/doctor-03.json", doctor(15, gps="PASS", lock="FAIL", gov="PASS"))
    put("doctor/doctor-04.json", doctor(16, lock="PASS"))
    put("doctor/doctor-05.json", doctor(17, lock="FAIL"))
    put("doctor/doctor-06.json", doctor(18, lock="PASS", nat="FAIL"))
    put("doctor/doctor-07.json", doctor(19, lock="FAIL", nat="PASS", gov="WARN"))

    good, bad = lines("gnb_attach_ok.log", "core_attach_ok.log"), lines("gnb_attach_no_pdu_session.log", "core_attach_no_pdu_session.log")
    plan = [("1", good), ("2", good), ("3", bad), ("3", bad), ("4", good), ("5", good), ("5", bad), ("6", good)]
    for n, (c, src) in enumerate(plan, 1):
        put(f"attach/attach-{n:02d}.json", {**json.loads(to_json(analyse(src))), "suite": "ci_attach", "commit": C[c], "generated_at": f"2026-12-{12 + n:02d}T12:00:00Z"})

    def soak(n, c, rate, mbps, failures):
        att = 40
        put(f"soak/soak-{n:02d}.json", {"suite": "soak", "commit": C[c], "generated_at": f"2026-12-{13 + n:02d}T03:00:00Z", "stages": [], "signatures": {}, "failures": failures,
             "soak": {"duration_s": 3600.0, "seed": n, "ues": 4, "attach_attempts": att, "attach_ok": round(att * rate), "attach_success_rate": rate,
                      "detach_attempts": att, "detach_ok": round(att * rate), "mbps_min": 3.0, "mbps_median": mbps, "mbps_max": mbps * 1.3}})
    soak(1, "1", 1.0, 42.0, [])
    soak(2, "2", 1.0, 41.0, [])
    soak(3, "4", 0.85, 40.5, [{"kind": "attach_timeout", "component": "ue", "detail": "UE 2 got no RRCSetup within 10 s", "count": 6, "t_s": 1200, "ue": 2}])
    soak(4, "5", 1.0, 18.0, [])
    soak(5, "6", 1.0, 41.0, [])

    crash = {"kind": "fuzz_crash", "component": "f1ap_pdu", "detail": "AddressSanitizer: heap-buffer-overflow in f1ap_cu_decode", "count": 1, "t_s": 0, "ue": None, "artifact": None}
    for n, (c, f) in enumerate([("1", []), ("2", []), ("4", [crash]), ("6", [])], 1):
        put(f"fuzz/fuzz-{n:02d}.json", {"suite": "fuzz", "commit": C[c], "generated_at": f"2026-12-{14 + 2 * n:02d}T01:00:00Z", "failures": f})

    for n, (day, phone, res, c, note) in enumerate([
            (15, "Pixel 8", "pass", "2", "Attached on n78 in 3 s, speedtest 38 Mbit/s down."),
            (16, "iPhone 15", "partial", "2", "Attached but no data until APN set to internet."),
            (18, "Pixel 8", "pass", "4", "Still fine after SIB changes."),
            (19, "iPhone 15", "pass", "5", "Data works with APN internet."),
            (19, "Pixel 8", "fail", "5", "No PDU session; same symptom as CI attach on this commit.")], 1):
        put(f"bench/bench-{n:02d}.json", {"kind": "bench_test", "generated_at": f"2026-12-{day:02d}T18:{n:02d}:00Z", "phone_model": phone, "result": res, "notes": note, "commit": C[c], "band": "n78"})


if __name__ == "__main__":
    main()
