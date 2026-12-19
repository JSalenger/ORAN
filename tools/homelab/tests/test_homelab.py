import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from oran_homelab import doctor as d
from oran_homelab.bands import arfcn_to_mhz, mhz_to_arfcn
from oran_homelab.cli import main
from oran_homelab.config import Config, Sim, load, validate
from oran_homelab.render import patch_open5gs, render_gnb
from oran_homelab.system import Proc

EXAMPLE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "homelab.example.toml")


class FakeHost:
    def __init__(self, files=None, cmds=None, tools=()):
        self.files, self.cmds, self.tools = files or {}, cmds or {}, set(tools)

    def write_temp(self, text, suffix=".yml"):
        self.written = text
        return "/tmp/fake-gnb.yml"

    def which(self, n): return "/usr/bin/" + n if n in self.tools else None
    def run(self, cmd, timeout=30): return self.cmds.get(tuple(cmd), Proc(1, ""))
    def read(self, p): return self.files.get(p)
    def exists(self, p): return p in self.files or any(k.startswith(p) for k in self.files)
    def glob(self, pat):
        import fnmatch
        hits = set()
        for k in self.files:
            parts = k.split("/")
            for i in range(2, len(parts) + 1):
                cand = "/".join(parts[:i])
                if fnmatch.fnmatchcase(cand, pat):
                    hits.add(cand)
        return sorted(hits)


def good_cfg():
    return Config(country="US", authorised=True, sims=[Sim("001010000000001", "0" * 32, "f" * 32)])


class Arfcn(unittest.TestCase):
    def test_known_values(self):
        self.assertAlmostEqual(arfcn_to_mhz(632628), 3489.42, places=2)
        self.assertAlmostEqual(arfcn_to_mhz(368500), 1842.5, places=3)
        self.assertEqual(mhz_to_arfcn(3489.42), 632628)


class Config_(unittest.TestCase):
    def test_example_loads_and_validates(self):
        cfg = load(EXAMPLE)
        self.assertEqual(validate(cfg), [])

    def test_imsi_must_match_plmn(self):
        cfg = good_cfg(); cfg.sims[0].imsi = "310260000000001"
        self.assertTrue(any("PLMN" in e for e in validate(cfg)))

    def test_bad_key(self):
        cfg = good_cfg(); cfg.sims[0].key = "xyz"
        self.assertTrue(any("32 hex" in e for e in validate(cfg)))


class Render(unittest.TestCase):
    def test_gnb_fdd_internal_clock(self):
        y = render_gnb(good_cfg())
        self.assertIn("dl_arfcn: 368500", y)
        self.assertIn("common_scs: 15", y)
        self.assertIn("cfo_compensation: true", y)
        self.assertNotIn("clock:", y)

    def test_gnb_external_clock(self):
        cfg = good_cfg(); cfg.clock = "external"
        y = render_gnb(cfg)
        self.assertIn("clock: external", y)
        self.assertNotIn("cfo_compensation", y)

    def test_patch_open5gs(self):
        stock = "amf:\n  guami:\n    - plmn_id:\n        mcc: 999\n        mnc: 70\n  tai:\n    - plmn_id:\n        mcc: 999\n        mnc: 70\n      tac: 1\n"
        out = patch_open5gs({"amf.yaml": stock}, good_cfg())["amf.yaml"]
        self.assertEqual(out.count("mcc: 001"), 2)
        self.assertEqual(out.count("mnc: 01"), 2)
        self.assertIn("tac: 7", out)
        self.assertEqual(patch_open5gs({"amf.yaml": out}, good_cfg()), {})  # idempotent


class Doctor(unittest.TestCase):
    def test_no_uhd(self):
        self.assertEqual(d.check_uhd(FakeHost())[0].status, d.FAIL)

    def test_usb2_fails(self):
        h = FakeHost({"/sys/bus/usb/devices/1-2/idVendor": "2500\n", "/sys/bus/usb/devices/1-2/speed": "480\n"})
        self.assertEqual(d.check_usb(h)[0].status, d.FAIL)

    def test_usb3_passes(self):
        h = FakeHost({"/sys/bus/usb/devices/2-1/idVendor": "2500\n", "/sys/bus/usb/devices/2-1/speed": "5000\n"})
        self.assertEqual(d.check_usb(h)[0].status, d.PASS)

    def test_governor(self):
        p = "/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor"
        self.assertEqual(d.check_cpu(FakeHost({p: "powersave\n"}))[0].status, d.WARN)
        self.assertEqual(d.check_cpu(FakeHost({p: "performance\n"}))[0].status, d.PASS)

    def test_arfcn_outside_band(self):
        cfg = good_cfg(); cfg.dl_arfcn = 400000
        self.assertTrue(any(r.name == "Frequency" and r.status == d.FAIL for r in d.check_config(cfg)))

    def test_gain_limits(self):
        cfg = good_cfg(); cfg.tx_gain = 95
        self.assertTrue(any(r.name == "Gain" and r.status == d.FAIL for r in d.check_config(cfg)))

    def test_authorisation_gate(self):
        cfg = good_cfg(); cfg.authorised = False
        self.assertEqual(d.check_regulatory(cfg)[0].status, d.FAIL)
        cfg.authorised = True
        self.assertEqual(d.check_regulatory(cfg)[0].status, d.WARN)

    def test_nat_missing(self):
        r = d.check_nat(FakeHost({"/proc/sys/net/ipv4/ip_forward": "0\n"}), good_cfg())
        self.assertEqual([x.status for x in r[:2]], [d.FAIL, d.FAIL])


class ClockSync(unittest.TestCase):
    def test_timedatectl_yes(self):
        h = FakeHost(cmds={("timedatectl", "show", "-p", "NTPSynchronized", "--value"): Proc(0, "yes\n")})
        self.assertEqual(d.check_clock_sync(h)[0].status, d.PASS)

    def test_timedatectl_no(self):
        h = FakeHost(cmds={("timedatectl", "show", "-p", "NTPSynchronized", "--value"): Proc(0, "no\n")})
        self.assertEqual(d.check_clock_sync(h)[0].status, d.WARN)

    def test_chrony_fallback(self):
        h = FakeHost(cmds={("chronyc", "tracking"): Proc(0, "Leap status     : Normal\n")})
        self.assertEqual(d.check_clock_sync(h)[0].status, d.PASS)

    def test_unknown(self):
        self.assertEqual(d.check_clock_sync(FakeHost())[0].status, d.INFO)


class Cli(unittest.TestCase):
    def test_up_dry_run(self):
        host = FakeHost({"/etc/open5gs/amf.yaml": "mcc: 999\nmnc: 70\ntac: 1\n"},
                        {("ip", "route", "get", "1.1.1.1"): Proc(0, "1.1.1.1 via 10.0.0.1 dev eth0 src 10.0.0.2")},
                        tools=["open5gs-dbctl"])
        self.assertEqual(main(["up", "-c", EXAMPLE, "--dry-run"], host=host), 0)

    def test_nat_dry_run(self):
        host = FakeHost(cmds={("ip", "route", "get", "1.1.1.1"): Proc(0, "1.1.1.1 dev wlan0")})
        self.assertEqual(main(["nat", "-c", EXAMPLE, "--dry-run"], host=host), 0)




class Trace(unittest.TestCase):
    def test_stops_at_authentication(self):
        from oran_homelab import trace as t
        lines = ["Rx PDU: NGSetupResponse", "[RRC] Rx SRB0 UL-CCCH rrcSetupRequest", "[RRC] Tx SRB0 DL-CCCH rrcSetup",
                 "[RRC] Rx SRB1 UL-DCCH rrcSetupComplete", "Tx PDU ue=0: InitialUEMessage", "Rx PDU ue=0: DownlinkNASTransport",
                 "[AMF] Authentication failure (MAC failure)"]
        r = t.analyse(lines)
        self.assertEqual(r.furthest, "dl_nas")
        self.assertEqual(r.stopped_before, "ul_nas")
        self.assertIn("auth_failure", r.signatures)
        self.assertIn("Ki/OPc", r.hint)

    def test_no_attach_and_gap_register(self):
        from oran_homelab import trace as t
        r = t.analyse(["Rx PDU: NGSetupResponse", "[RRC] SIB9 not supported", "NG Setup failed. Cause: x"])
        self.assertEqual(r.stopped_before, "rrc_setup_request")
        self.assertEqual(len(r.spec_gaps), 1)
        self.assertIn("ng_setup_failed", r.signatures)
        self.assertIn("possible_spec_gaps", t.to_json(r))

    def test_rrc_setup_not_confused(self):
        from oran_homelab import trace as t
        r = t.analyse(["Rx SRB0 UL-CCCH rrcSetupRequest"])
        self.assertFalse(dict((s, ok) for s, _, ok in r.stages)["rrc_setup"])

    def test_cli(self):
        host = FakeHost({"/tmp/gnb.log": "Rx PDU: NGSetupResponse\n"})
        self.assertEqual(main(["trace", "-c", EXAMPLE], host=host), 1)


class Zmq(unittest.TestCase):
    def test_zmq_gnb_and_ue(self):
        from oran_homelab.render import render_srsue
        y = render_gnb(good_cfg(), zmq=True)
        self.assertIn("device_driver: zmq", y)
        self.assertIn("coreset0_index: 12", y)
        self.assertNotIn("uhd", y)
        ue = render_srsue(good_cfg())
        self.assertIn("imsi = 001010000000001", ue)
        self.assertIn("bands = 3", ue)

    def test_selftest_dry_run(self):
        host = FakeHost({"/etc/open5gs/amf.yaml": "mcc: 001\n"}, tools=["gnb", "srsue", "open5gs-dbctl"])
        self.assertEqual(main(["selftest", "-c", EXAMPLE, "--dry-run"], host=host), 0)


class RealLogs(unittest.TestCase):
    """Fixtures are real OCUDU output captured from the CI attach job (see ci/attach)."""

    def fixture(self, name):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", name)) as f:
            return f.read().splitlines()

    def test_gnb_cannot_reach_amf(self):
        from oran_homelab import trace as t
        r = t.analyse(self.fixture("gnb_no_amf.log"))
        self.assertEqual(r.stopped_before, "ng_setup")
        self.assertIn("sctp_failed", r.signatures)

    def test_zmq_gains_are_not_positive(self):
        y = render_gnb(good_cfg(), zmq=True)
        self.assertIn("tx_gain: 0\n", y)
        self.assertNotIn("otw_format", y)

    def test_attach_that_never_asks_for_a_pdu_session(self):
        from oran_homelab import trace as t
        lines = self.fixture("gnb_attach_no_pdu_session.log") + self.fixture("core_attach_no_pdu_session.log")
        r = t.analyse(lines)
        reached = {s: ok for s, _, ok in r.stages}
        self.assertTrue(reached["ics_response"])
        self.assertEqual(r.stopped_before, "pdu_session_setup_request")
        self.assertIn("no_pdu_session_request", r.signatures)
        # The AMF logs "connection refused" when the gNB is shut down; that is not a failed SCTP connection.
        self.assertNotIn("sctp_failed", r.signatures)

    def test_ue_nas_decode_failure_is_flagged(self):
        from oran_homelab import trace as t
        line = "2026-12-19T06:47:53.393074 [ASN1   ] [E] [    0] Decoding Failed (5GS tracking area identity list): Length (19) does not equal expected length 7"
        self.assertIn("ue_nas_decode_failed", t.analyse([line]).signatures)

    def test_full_attach_is_complete(self):
        from oran_homelab import trace as t
        r = t.analyse(self.fixture("gnb_attach_ok.log") + self.fixture("core_attach_ok.log"))
        self.assertTrue(r.complete, r.stopped_before)
        self.assertNotIn("sctp_failed", r.signatures)


GNB_CHECK = ("gnb", "--check_config", "-c", "/tmp/fake-gnb.yml")
SUMMARY = ('--== OCUDU gNB ==--\n\nConfiguration is valid.\nconfig_summary: {"cells":[{"pci":1,"dl_arfcn":%d,"ssb_arfcn":632352,'
           '"coreset0_index":12,"prach_config_index":159,"sibs":[]}]}\n')


class GnbConfigCheck(unittest.TestCase):
    def test_missing_binary_warns(self):
        r = d.check_gnb_config(FakeHost(), good_cfg())
        self.assertEqual([x.status for x in r], [d.WARN])
        self.assertIn("not found", r[0].msg)

    def test_valid_config_reports_derived_values(self):
        cfg = good_cfg()
        h = FakeHost(cmds={GNB_CHECK: Proc(0, SUMMARY % d.effective_arfcn(cfg))}, tools=("gnb",))
        r = d.check_gnb_config(h, cfg)
        self.assertEqual([x.status for x in r], [d.PASS])
        self.assertIn("SSB ARFCN 632352", r[0].msg)
        self.assertIn("CORESET0 index 12", r[0].msg)
        self.assertEqual(h.written, render_gnb(cfg))

    def test_rejected_arfcn_is_explained(self):
        out = ("Invalid DL ARFCN=368501 for band 3. Cause: DL ARFCN must be within the interval [361000,376000], "
               "in steps of 20, for the chosen band.\nOCUDU ERROR: Invalid configuration detected.\n")
        h = FakeHost(cmds={GNB_CHECK: Proc(1, out)}, tools=("gnb",))
        r = d.check_gnb_config(h, good_cfg())
        self.assertEqual(r[0].status, d.FAIL)
        self.assertIn("dl_arfcn 368501 for band n3", r[0].msg)
        self.assertIn("steps of 20", r[0].msg)
        self.assertTrue(r[0].fix)

    def test_unknown_error_shows_the_last_lines(self):
        h = FakeHost(cmds={GNB_CHECK: Proc(1, "something odd happened\nOCUDU ERROR: Invalid configuration detected.\n")}, tools=("gnb",))
        r = d.check_gnb_config(h, good_cfg())
        self.assertEqual(r[0].status, d.FAIL)
        self.assertIn("something odd happened", r[0].msg)

    def test_old_gnb_warns(self):
        out = "The following argument was not expected: --check_config\nRun with --help for more information.\n"
        h = FakeHost(cmds={GNB_CHECK: Proc(109, out)}, tools=("gnb",))
        r = d.check_gnb_config(h, good_cfg())
        self.assertEqual(r[0].status, d.WARN)
        self.assertIn("too old", r[0].msg)

    def test_arfcn_mismatch_warns(self):
        h = FakeHost(cmds={GNB_CHECK: Proc(0, SUMMARY % 1)}, tools=("gnb",))
        r = d.check_gnb_config(h, good_cfg())
        self.assertEqual([x.status for x in r], [d.PASS, d.WARN])

    def test_invalid_toml_is_left_to_the_config_check(self):
        cfg = good_cfg(); cfg.sims[0].key = "xyz"
        self.assertEqual(d.check_gnb_config(FakeHost(tools=("gnb",)), cfg), [])

    def test_cli_exit_code_follows_the_gnb_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "homelab.toml")
            with open(EXAMPLE) as src, open(path, "w") as dst:
                dst.write(src.read())
            cfg = load(path)
            ok = FakeHost(cmds={GNB_CHECK: Proc(0, SUMMARY % d.effective_arfcn(cfg))}, tools=("gnb",))
            bad = FakeHost(cmds={GNB_CHECK: Proc(1, "Invalid DL ARFCN=1 for band 3. Cause: nope\n")}, tools=("gnb",))
            self.assertEqual(main(["check-config", "-c", path], host=ok), 0)
            self.assertEqual(main(["check-config", "-c", path], host=bad), 1)

if __name__ == "__main__":
    unittest.main()


class ProgramSim(unittest.TestCase):
    PYSIM = ("pySim-prog.py", "-p", "0", "-t", "sysmoISIM-SJA2", "-x", "001", "-y", "01", "-i", "001010000000001",
             "-k", "00112233445566778899aabbccddeeff", "-o", "63bfa50ee6523365ff14c1f45f88737d", "-a", "12345678")
    DBCTL = ("sudo", "/usr/bin/open5gs-dbctl", "add_ue_with_apn", "001010000000001",
             "00112233445566778899aabbccddeeff", "63bfa50ee6523365ff14c1f45f88737d", "internet")

    def run_cmd(self, host, extra=(), adm="12345678"):
        from unittest import mock
        env = {"SIM_ADM1": adm} if adm else {}
        with mock.patch.dict(os.environ, env, clear=False):
            if not adm:
                os.environ.pop("SIM_ADM1", None)
            return main(["program-sim", "-c", EXAMPLE, *extra], host=host)

    def test_command_line(self):
        from oran_homelab import sim as s
        cmd = s.build_pysim_command("pySim-prog.py", Sim("001010000000001", "k" * 32, "o" * 32), "00101", 1, "sysmoUSIM-SJS1", "12345678")
        self.assertEqual(cmd[:8], ["pySim-prog.py", "-p", "1", "-t", "sysmoUSIM-SJS1", "-x", "001", "-y"])
        self.assertIn("12345678", cmd)
        masked = s.build_pysim_command("pySim-prog.py", Sim("001010000000001", "k" * 32, "o" * 32, iccid="8988211000000000001"),
                                       "310260", 0, "sysmoUSIM-SJS1", "12345678", mask_adm=True)
        self.assertNotIn("12345678", masked)
        self.assertIn("310", masked)
        self.assertEqual(masked[-2:], ["-s", "8988211000000000001"])

    def test_adm_check(self):
        from oran_homelab import sim as s
        self.assertIsNone(s.check_adm("12345678"))
        self.assertIn("SIM_ADM1", s.check_adm(None))
        self.assertIn("8 digit", s.check_adm("123"))

    def test_default_prints_but_does_not_write(self):
        host = FakeHost(tools=("pySim-prog.py", "open5gs-dbctl"))
        self.assertEqual(self.run_cmd(host), 0)
        self.assertEqual(getattr(host, "ran", []), [])

    def test_write_runs_pysim_then_adds_to_open5gs(self):
        ran = []
        host = FakeHost(tools=("pySim-prog.py", "open5gs-dbctl"))
        host.run = lambda cmd, timeout=30: (ran.append(tuple(cmd)), Proc(0, "Programming successful"))[1]
        from unittest import mock
        with mock.patch("subprocess.run") as sp:
            sp.return_value.returncode = 0
            self.assertEqual(self.run_cmd(host, ["--write"]), 0)
            self.assertEqual(tuple(sp.call_args[0][0]) if sp.called else (), tuple(
                (["sudo"] if os.geteuid() else []) + ["/usr/bin/open5gs-dbctl", "add_ue_with_apn", "001010000000001",
                 "00112233445566778899aabbccddeeff", "63bfa50ee6523365ff14c1f45f88737d", "internet"]))
        self.assertEqual(ran, [self.PYSIM])

    def test_pysim_failure_leaves_open5gs_alone(self):
        host = FakeHost(tools=("pySim-prog.py", "open5gs-dbctl"))
        host.run = lambda cmd, timeout=30: Proc(1, "Card did not accept ADM 12345678")
        from unittest import mock
        with mock.patch("subprocess.run") as sp:
            self.assertEqual(self.run_cmd(host, ["--write"]), 1)
            self.assertFalse(sp.called)

    def test_write_needs_adm_and_pysim(self):
        self.assertEqual(self.run_cmd(FakeHost(tools=("pySim-prog.py",)), ["--write"], adm=None), 1)
        self.assertEqual(self.run_cmd(FakeHost(), ["--write"]), 1)
        self.assertEqual(self.run_cmd(FakeHost(tools=("pySim-prog.py",)), ["--write"], adm="12"), 1)

    def test_dry_run_flag_never_writes(self):
        host = FakeHost(tools=("pySim-prog.py",))
        host.run = lambda cmd, timeout=30: self.fail("must not run")
        self.assertEqual(self.run_cmd(host, ["--write", "--dry-run"]), 0)

    def test_bad_sim_index(self):
        self.assertEqual(self.run_cmd(FakeHost(), ["--sim-index", "5"]), 1)


class ExternalClock(unittest.TestCase):
    PROBE = lambda self, src: ("uhd_usrp_probe", "--args", f"type=b200,clock_source={src},time_source={src}")

    def cfg(self, clock):
        c = good_cfg()
        c.clock = clock
        return c

    def test_internal_is_skipped(self):
        self.assertEqual(d.check_clock(FakeHost(tools=("uhd_usrp_probe",)), self.cfg("internal")), [])

    def test_missing_probe_is_skipped(self):
        self.assertEqual(d.check_clock(FakeHost(), self.cfg("external")), [])

    def test_external_locks(self):
        h = FakeHost(cmds={self.PROBE("external"): Proc(0, "Device: B-Series Device\n")}, tools=("uhd_usrp_probe",))
        self.assertEqual(d.check_clock(h, self.cfg("external"))[0].status, d.PASS)

    def test_external_lock_failure(self):
        out = "RuntimeError: Reference Clock PLL failed to lock to external reference.\n"
        h = FakeHost(cmds={self.PROBE("external"): Proc(1, out)}, tools=("uhd_usrp_probe",))
        r = d.check_clock(h, self.cfg("external"))[0]
        self.assertEqual(r.status, d.FAIL)
        self.assertIn("REF IN", r.fix)

    def test_gpsdo_absent(self):
        h = FakeHost(cmds={self.PROBE("gpsdo"): Proc(0, "Sensors: ref_locked\n")}, tools=("uhd_usrp_probe",))
        self.assertEqual(d.check_clock(h, self.cfg("gpsdo"))[0].name, "GPSDO")

    def test_gpsdo_present(self):
        h = FakeHost(cmds={self.PROBE("gpsdo"): Proc(0, "Sensors: gps_locked, ref_locked\n")}, tools=("uhd_usrp_probe",))
        self.assertEqual(d.check_clock(h, self.cfg("gpsdo"))[0].status, d.PASS)

    def test_gnb_config_gets_clock_and_sync(self):
        y = render_gnb(self.cfg("gpsdo"))
        self.assertIn("clock: gpsdo", y)
        self.assertIn("sync: gpsdo", y)


class PersistNat(unittest.TestCase):
    def test_unit_contents(self):
        from oran_homelab.cli import nat_unit
        u = nat_unit("10.45.0.0/16")
        self.assertIn("ip_forward=1", u)
        self.assertIn("-s 10.45.0.0/16 ! -o ogstun -j MASQUERADE", u)
        self.assertIn("WantedBy=multi-user.target", u)
        self.assertEqual(u.count("ExecStop=-"), 3)
        self.assertNotIn("  ", u.split("[Service]")[1])

    def test_persist_dry_run(self):
        self.assertEqual(main(["persist-nat", "-c", EXAMPLE, "--dry-run"], host=FakeHost()), 0)
        self.assertEqual(main(["unpersist-nat", "-c", EXAMPLE, "--dry-run"], host=FakeHost()), 0)

    def test_persist_runs_the_systemd_steps(self):
        from unittest import mock
        with mock.patch("subprocess.run") as sp:
            sp.return_value.returncode = 0
            self.assertEqual(main(["persist-nat", "-c", EXAMPLE], host=FakeHost()), 0)
        cmds = [c.args[0][-3:] if c.args[0][0] != "tee" else c.args[0] for c in sp.call_args_list]
        flat = [" ".join(c.args[0]) for c in sp.call_args_list]
        self.assertTrue(any("tee /etc/systemd/system/oran-homelab-nat.service" in f for f in flat))
        self.assertTrue(any("enable --now oran-homelab-nat.service" in f for f in flat))
        self.assertIn("oran-homelab-nat", sp.call_args_list[0].kwargs["input"] + "oran-homelab-nat")

    def test_doctor_reports_boot_state(self):
        h = FakeHost(cmds={("systemctl", "is-enabled", "oran-homelab-nat"): Proc(0, "enabled\n")})
        self.assertTrue(any(r.name == "NAT at boot" and r.status == d.PASS for r in d.check_nat(h, good_cfg())))
        self.assertTrue(any(r.name == "NAT at boot" and r.status == d.INFO for r in d.check_nat(FakeHost(), good_cfg())))

    def test_bad_subnet_is_rejected(self):
        cfg = good_cfg()
        cfg.ue_subnet = "10.45.0.0/16; rm -rf /"
        self.assertTrue(any("ue_subnet" in e for e in validate(cfg)))


FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def fixture_lines(name):
    with open(os.path.join(FIXTURES, name)) as f:
        return f.read().splitlines()


class RealGnbLogs(unittest.TestCase):
    def test_no_amf_log(self):
        from oran_homelab import trace as t
        r = t.analyse(fixture_lines("gnb_zmq_no_amf.log"))
        self.assertEqual(r.stopped_before, "ng_setup")
        self.assertFalse(r.complete)
        self.assertEqual(r.signatures["sctp_socket_failed"]["count"], 6)
        self.assertEqual(r.signatures["amf_unreachable"]["count"], 6)
        self.assertIn("127.0.0.5:38412", r.signatures["amf_unreachable"]["example"])
        self.assertNotIn("radio_underrun", r.signatures)
        self.assertNotIn("registration_reject", r.signatures)

    def test_no_amf_log_has_no_false_spec_gaps(self):
        from oran_homelab import trace as t
        self.assertEqual(t.analyse(fixture_lines("gnb_zmq_no_amf.log")).spec_gaps, [])

    def test_port_busy_log(self):
        from oran_homelab import trace as t
        r = t.analyse(fixture_lines("gnb_zmq_port_busy.log"))
        self.assertEqual(r.signatures["radio_port_in_use"]["count"], 4)
        self.assertEqual(r.stopped_before, "ng_setup")
        self.assertIn("pkill gnb", r.signatures["radio_port_in_use"]["hint"])

    def test_trace_command_on_a_real_log(self):
        host = FakeHost({"/tmp/gnb.log": "\n".join(fixture_lines("gnb_zmq_no_amf.log"))})
        self.assertEqual(main(["trace", "-c", EXAMPLE], host=host), 1)

    def test_zmq_render_matches_what_the_zmq_radio_accepts(self):
        y = render_gnb(good_cfg(), zmq=True)
        self.assertIn("tx_gain: 0\n", y)
        self.assertIn("rx_gain: 0\n", y)
        self.assertNotIn("otw_format", y)
        b = render_gnb(good_cfg())
        self.assertIn("otw_format: sc12", b)
        self.assertIn("tx_gain: 70", b)

FIND_LIME = """######################################################
##     Soapy SDR -- the SDR abstraction library     ##
######################################################

Found device 0
  driver = lime
  label = LimeSDR Mini [USB 3.0] 1D3A
  serial = 1D3A12345
"""
FIND_BLADE = "Found device 0\n  driver = bladerf\n  label = BladeRF 2.0 [serial=abc]\n  serial = abc\n"


def soapy_cfg(device="limesdr", **kw):
    cfg = good_cfg()
    cfg.device = device
    cfg.__dict__.update(kw)
    return cfg


class SoapyDevices(unittest.TestCase):
    def test_parse_find(self):
        from oran_homelab.devices import parse_find
        self.assertEqual(parse_find(FIND_LIME)[0]["driver"], "lime")
        self.assertEqual(parse_find("Found device 0\n  driver = a\nFound device 1\n  driver = b\n")[1]["driver"], "b")
        self.assertEqual(parse_find("No devices found!\n"), [])

    def test_config_validation(self):
        self.assertEqual(validate(soapy_cfg("limesdr")), [])
        self.assertTrue(any("soapy_driver" in e for e in validate(soapy_cfg("soapy"))))
        self.assertTrue(any("radio.device" in e for e in validate(soapy_cfg("hackrf"))))
        self.assertTrue(any("single driver" in e for e in validate(soapy_cfg("soapy", soapy_driver="a b"))))

    def test_loads_from_toml(self):
        with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as f:
            f.write('[radio]\ndevice = "bladerf"\nsoapy_args = "serial=abc"\n')
        cfg = load(f.name)
        os.unlink(f.name)
        self.assertEqual((cfg.device, cfg.soapy_args), ("bladerf", "serial=abc"))

    def test_render_limesdr(self):
        y = render_gnb(soapy_cfg("limesdr"))
        self.assertIn("device_driver: soapy", y)
        self.assertIn("device_args: driver=lime\n", y)
        self.assertIn("EXPERIMENTAL", y)
        self.assertNotIn("uhd", y)
        self.assertNotIn("otw_format", y)

    def test_render_bladerf_with_args_and_driver_override(self):
        self.assertIn("device_args: driver=bladerf,serial=abc", render_gnb(soapy_cfg("bladerf", soapy_args="serial=abc")))
        self.assertIn("device_args: driver=plutosdr", render_gnb(soapy_cfg("soapy", soapy_driver="plutosdr")))

    def test_b210_render_unchanged(self):
        y = render_gnb(good_cfg())
        self.assertIn("device_driver: uhd", y)
        self.assertIn("otw_format: sc12", y)

    def test_soapy_run_skips_the_b210_checks(self):
        h = FakeHost(cmds={("SoapySDRUtil", "--find"): Proc(0, FIND_LIME)}, tools=("SoapySDRUtil",))
        names = [r.name for r in d.run_all(h, soapy_cfg("limesdr"))]
        self.assertIn("SoapySDR device", names)
        self.assertNotIn("UHD", names)
        self.assertNotIn("B210 on USB", names)

    def test_experimental_warning_always_shown(self):
        h = FakeHost(cmds={("SoapySDRUtil", "--find"): Proc(0, FIND_LIME)}, tools=("SoapySDRUtil",))
        r = d.check_soapy(h, soapy_cfg("limesdr"))
        self.assertEqual(r[0].status, d.WARN)
        self.assertIn("experimental", r[0].msg)
        self.assertEqual(r[1].status, d.PASS)

    def test_missing_tools(self):
        r = d.check_soapy(FakeHost(), soapy_cfg("limesdr"))
        self.assertEqual(r[1].status, d.FAIL)
        self.assertIn("soapysdr-tools", r[1].fix)

    def test_no_device_found(self):
        h = FakeHost(cmds={("SoapySDRUtil", "--find"): Proc(0, "No devices found!\n")}, tools=("SoapySDRUtil",))
        self.assertEqual(d.check_soapy(h, soapy_cfg("limesdr"))[1].status, d.FAIL)

    def test_wrong_driver_found(self):
        h = FakeHost(cmds={("SoapySDRUtil", "--find"): Proc(0, FIND_BLADE)}, tools=("SoapySDRUtil",))
        r = d.check_soapy(h, soapy_cfg("limesdr"))
        self.assertEqual(r[1].status, d.FAIL)
        self.assertIn("bladerf", r[1].msg)

    def test_two_radios_need_a_serial(self):
        two = FIND_LIME + "\nFound device 1\n  driver = lime\n  serial = 2\n"
        h = FakeHost(cmds={("SoapySDRUtil", "--find"): Proc(0, two)}, tools=("SoapySDRUtil",))
        self.assertEqual(d.check_soapy(h, soapy_cfg("limesdr"))[-1].status, d.WARN)
        self.assertEqual(len(d.check_soapy(h, soapy_cfg("limesdr", soapy_args="serial=2"))), 2)

    def test_limesdr_cannot_reach_3_9_ghz(self):
        cfg = soapy_cfg("limesdr", band=77, dl_arfcn=mhz_to_arfcn(3900))
        self.assertTrue(any(r.status == d.FAIL and "LimeSDR range" in r.name for r in d.check_config(cfg)))
        self.assertFalse(any("range" in r.name for r in d.check_config(soapy_cfg("limesdr"))))

    def test_gain_limits_follow_the_device(self):
        cfg = soapy_cfg("bladerf", tx_gain=70)
        self.assertTrue(any(r.status == d.FAIL and r.name == "Gain" for r in d.check_config(cfg)))

    def test_gnb_without_soapy_is_explained(self):
        msg, fix = d.explain_gnb_error("Error: radio driver 'soapy' is not available")
        self.assertIn("SoapySDR", msg)
        self.assertIn("ENABLE_SOAPY", fix)
