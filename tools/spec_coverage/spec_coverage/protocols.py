"""Where each protocol's generated ASN.1 lives and how to enumerate its messages."""

from __future__ import annotations

# Each group is (group_id, header file, container struct, parent struct or None).
# The members of the container struct (the CHOICE alternatives) are the messages.
PROTOCOLS: dict[str, dict] = {
    "rrc": {
        "title": "RRC (NR)",
        "spec": "3GPP TS 38.331",
        "asn1_dir": "include/ocudu/asn1/rrc_nr",
        "ns": "rrc_nr",
        "groups": [
            ("BCCH-BCH", "bcch_bch_msg.h", "bcch_bch_msg_type_c", None),
            ("BCCH-DL-SCH", "bcch_dl_sch_msg.h", "c1_c_", "bcch_dl_sch_msg_type_c"),
            ("DL-CCCH", "dl_ccch_msg.h", "c1_c_", "dl_ccch_msg_type_c"),
            ("DL-DCCH", "dl_dcch_msg.h", "c1_c_", "dl_dcch_msg_type_c"),
            ("PCCH", "pcch_msg.h", "c1_c_", "pcch_msg_type_c"),
            ("UL-CCCH", "ul_ccch_msg.h", "c1_c_", "ul_ccch_msg_type_c"),
            ("UL-CCCH1", "ul_ccch1_msg.h", "c1_c_", "ul_ccch1_msg_type_c"),
            ("UL-DCCH", "ul_dcch_msg.h", "c1_c_", "ul_dcch_msg_type_c"),
        ],
        "sib_group": ("SIB", "sys_info.h", "sib_type_and_info_l_item_c_", None),
        # Structs whose fields are walked for IE-level coverage (see fields.py).
        "field_roots": [
            "mib_s", "sib1_s", "sib2_s", "sib3_s", "sib4_s", "sib5_s", "sib6_s", "sib7_s", "sib8_s", "sib9_s",
            "rrc_setup_ies_s", "rrc_recfg_ies_s", "rrc_recfg_v1530_ies_s", "rrc_reest_ies_s", "rrc_release_ies_s",
            "sec_cfg_s", "radio_bearer_cfg_s", "cell_group_cfg_s", "mac_cell_group_cfg_s", "phys_cell_group_cfg_s",
            "sp_cell_cfg_s", "serving_cell_cfg_s", "serving_cell_cfg_common_s", "serving_cell_cfg_common_sib_s",
            "bwp_dl_ded_s", "bwp_ul_ded_s", "pdcch_cfg_s", "pdsch_cfg_s", "pucch_cfg_s", "pusch_cfg_s", "srs_cfg_s",
            "csi_meas_cfg_s", "meas_cfg_s", "rlc_cfg_s", "pdcp_cfg_s", "sdap_cfg_s", "ue_cap_s", "ue_nr_cap_s",
        ],
    },
    "ngap": {
        "title": "NGAP",
        "spec": "3GPP TS 38.413",
        "asn1_dir": "include/ocudu/asn1/ngap",
        "ns": "ngap",
        "pdu_header": ("ngap.h", "ngap_elem_procs_o"),
    },
    "f1ap": {
        "title": "F1AP",
        "spec": "3GPP TS 38.473",
        "asn1_dir": "include/ocudu/asn1/f1ap",
        "ns": "f1ap",
        "pdu_header": ("f1ap.h", "f1ap_elem_procs_o"),
    },
    "e1ap": {
        "title": "E1AP",
        "spec": "3GPP TS 38.463",
        "asn1_dir": "include/ocudu/asn1/e1ap",
        "ns": "e1ap",
        "pdu_header": ("e1ap.h", "e1ap_elem_procs_o"),
    },
    "xnap": {
        "title": "XnAP",
        "spec": "3GPP TS 38.423",
        "asn1_dir": "include/ocudu/asn1/xnap",
        "ns": "xnap",
        "pdu_header": ("xnap.h", "xnap_elem_procs_o"),
    },
    "nrppa": {
        "title": "NRPPa",
        "spec": "3GPP TS 38.455",
        "asn1_dir": "include/ocudu/asn1/nrppa",
        "ns": "nrppa",
        "pdu_header": ("nrppa.h", "nr_ppa_elem_procs_o"),
    },
}

PDU_DIRECTIONS = [
    ("init", "init_msg_c", "initiating message"),
    ("successful", "successful_outcome_c", "successful outcome"),
    ("unsuccessful", "unsuccessful_outcome_c", "unsuccessful outcome"),
]
