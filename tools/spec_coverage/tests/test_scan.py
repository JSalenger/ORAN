import json
import tempfile
import unittest
from pathlib import Path

from spec_coverage import cpp
from spec_coverage.cli import main
from spec_coverage.scan import run_scan
from spec_coverage.seed import cross_check

DL_DCCH = """
struct dl_dcch_msg_type_c {
  struct c1_c_ {
    struct types_opts { enum options { rrc_recfg, rrc_release, nulltype } value; };
    rrc_recfg_s& rrc_recfg() { return c; }
    const rrc_recfg_s& rrc_recfg() const { return c; }
    rrc_release_s& rrc_release();
    rrc_release_s& set_rrc_release();
  };
};
"""
SYS_INFO = """
struct sib2_s { int x; };
struct sib9_s { int y; };
struct sib_type_and_info_l_item_c_ {
  sib2_s& sib2() { return c; }
  sib9_s& sib9() { return c; }
};
struct sib1_s {
  bool uac_barr_info_present = false;
  bool ue_timers_present = false;
  uac_info_s uac_barr_info;
  ue_timers_s ue_timers;
};
struct uac_info_s { uint8_t set_idx = 1; };
struct ue_timers_s { int t300; };
"""
NGAP = """
struct ngap_elem_procs_o {
  struct init_msg_c {
    ng_setup_request_s& ng_setup_request();
    ho_cancel_s& ho_cancel();
  };
  struct successful_outcome_c { ng_setup_resp_s& ng_setup_resp(); };
  struct unsuccessful_outcome_c { ng_setup_fail_s& ng_setup_fail(); };
};
"""
MAC_DEF = "class lcid_dl_sch_t { enum options { TA_CMD = 61, DRX_CMD = 60 }; };"


def make_tree(root: Path):
    def w(rel, text):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    w("include/ocudu/asn1/rrc_nr/dl_dcch_msg.h", DL_DCCH)
    w("include/ocudu/asn1/rrc_nr/sys_info.h", SYS_INFO)
    w("include/ocudu/asn1/ngap/ngap.h", NGAP)
    w("include/ocudu/ran/logical_channel/lcid_dl_sch.h", MAC_DEF)
    w("lib/rrc/handler.cpp", '#include "ocudu/asn1/rrc_nr/dl_dcch_msg.h"\nusing namespace asn1::rrc_nr;\n'
      "void f(){ rrc_recfg_s r; sib2_s s; int t = x.t300; }\n")
    w("lib/ngap/ngap.cpp", "#include \"ocudu/asn1/ngap/ngap.h\"\nvoid g(){ asn1::ngap::ng_setup_request_s m; }\n")
    w("lib/mac/dl.cpp", "void h(){ auto l = lcid_dl_sch_t::TA_CMD; }\n")
    w("tests/unittests/rrc_test.cpp", "#include \"ocudu/asn1/rrc_nr/dl_dcch_msg.h\"\nvoid t(){ asn1::rrc_nr::sib9_s s; }\n")
    w("tests/unittests/ngap_test.cpp", "void t(){ asn1::ngap::ho_cancel_s s; }\n")


class ParserTest(unittest.TestCase):
    def test_choice_members_skips_const_and_setters(self):
        body = cpp.find_struct_body(cpp.strip_comments(DL_DCCH), "c1_c_", within="dl_dcch_msg_type_c")
        self.assertEqual(cpp.choice_members(body), [("rrc_recfg", "rrc_recfg_s"), ("rrc_release", "rrc_release_s")])

    def test_struct_fields(self):
        body = dict(cpp.top_level_structs(cpp.strip_comments(SYS_INFO)))["sib1_s"]
        self.assertIn(("uac_barr_info", "uac_info_s"), cpp.struct_fields(body))


class ScanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        make_tree(cls.root)
        cls.scan = run_scan(cls.root, field_depth=2)
        cls.by_id = {i["id"]: i for i in cls.scan["items"]}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def status(self, id_):
        return self.by_id[id_]["status"]

    def test_rrc_messages(self):
        self.assertEqual(self.status("rrc.dl_dcch.rrc_recfg"), "implemented")
        self.assertEqual(self.status("rrc.dl_dcch.rrc_release"), "packed_unused")

    def test_sibs(self):
        self.assertEqual(self.status("rrc.sib.sib2"), "implemented")
        self.assertEqual(self.status("rrc.sib.sib9"), "test_only")

    def test_ngap_directions_and_test_only(self):
        self.assertEqual(self.status("ngap.init.ng_setup_request"), "implemented")
        self.assertEqual(self.status("ngap.init.ho_cancel"), "test_only")
        self.assertEqual(self.status("ngap.successful.ng_setup_resp"), "packed_unused")

    def test_ie_walk_follows_nested_structs(self):
        self.assertEqual(self.status("rrc.ie.sib1.ue_timers.t300"), "implemented")
        self.assertEqual(self.status("rrc.ie.sib1.uac_barr_info"), "packed_unused")
        self.assertEqual(self.status("rrc.ie.sib1.uac_barr_info.set_idx"), "packed_unused")
        self.assertNotIn("rrc.ie.sib1.uac_barr_info_present", self.by_id)

    def test_mac_catalog_uses_qualified_enumerators(self):
        self.assertEqual(self.status("mac.dl.ta_cmd"), "implemented")
        self.assertEqual(self.status("mac.dl.drx_cmd"), "packed_unused")
        self.assertEqual(self.status("mac.dl.sp_srs"), "missing")

    def test_nas_is_out_of_scope(self):
        self.assertEqual(self.status("nas.5gmm.registration_request"), "out_of_scope")

    def test_cross_check(self):
        seed = self.root / "seed.json"
        seed.write_text(json.dumps({"entries": [
            {"id": "a", "need": "recfg", "seed_status": "implemented", "scan_ids": ["rrc.dl_dcch.rrc_recfg"]},
            {"id": "b", "need": "release", "seed_status": "implemented", "scan_ids": ["rrc.dl_dcch.rrc_release"]},
            {"id": "c", "need": "sib9", "seed_status": "missing", "scan_ids": ["rrc.sib.sib9"]},
            {"id": "d", "need": "sim", "seed_status": "missing", "scan_ids": []},
            {"id": "e", "need": "gone", "seed_status": "missing", "scan_ids": ["rrc.nope"]},
        ]}))
        verdicts = {x["id"]: x["verdict"] for x in cross_check(seed, self.scan["items"])}
        self.assertEqual(verdicts, {"a": "agree", "b": "disagree", "c": "agree", "d": "not_scanned", "e": "unmapped"})


class CliTest(unittest.TestCase):
    def test_json_and_report_and_gate(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "repo"
            make_tree(root)
            out = Path(d) / "out"
            rc = main(["scan", str(root), "--json", str(out / "c.json"), "--report", str(out / "c.md"), "--seed", ""])
            self.assertEqual(rc, 0)
            data = json.loads((out / "c.json").read_text())
            self.assertIn("summary", data)
            self.assertIn("# 5G spec coverage report", (out / "c.md").read_text())
            self.assertEqual(main(["scan", str(root), "--seed", "", "--only", "rrc", "--only", "ngap", "--no-ie",
                                   "--fail-under", "99", "--json", str(out / "d.json")]), 1)

    def test_rejects_non_checkout(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(main(["scan", d]), 2)


if __name__ == "__main__":
    unittest.main()
