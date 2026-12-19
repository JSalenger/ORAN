# 5G spec coverage report

Scanned: `claude/project-thread-gjqc2b` @ `d9877af84f` (2026-12-18) - Merge pull request #14 from JSalenger/claude/ci-extras  
Files read: 4510 production, 1192 test.

**How to read this.** The generated ASN.1 codec is treated as the spec's message list. A message or field is *implemented* when hand-written production code references it, *packed-but-unused* when only the codec has it, and *missing* when not even the codec does. This is a name-based heuristic over source text: it shows where to look, it does not prove a feature works on air. Bench testing is the only proof.

| Status | Meaning |
|---|---|
| ✅ `implemented` | ASN.1/definition exists and hand-written production code references it |
| 🧪 `test_only` | only tests reference it |
| 📦 `packed_unused` | the codec/definition exists but no production code references it |
| ❌ `missing` | no codec, no definition, no references |
| ➖ `out_of_scope` | not a gNB responsibility (for example NAS, which the gNB forwards opaquely) |

## Summary

| Area | Items | ✅ implemented | 🧪 test_only | 📦 packed_unused | ❌ missing | ➖ out_of_scope | Implemented % |
|---|---:|---:|---:|---:|---:|---:|---:|
| RRC (NR) (TS 38.331) - ie | 4342 | 1417 | 110 | 2815 | 0 | 0 | 33% |
| RRC (NR) (TS 38.331) - message | 40 | 28 | 0 | 12 | 0 | 0 | 70% |
| RRC (NR) (TS 38.331) - sib | 25 | 15 | 0 | 10 | 0 | 0 | 60% |
| NGAP (TS 38.413) - ie | 2502 | 1041 | 98 | 1363 | 0 | 0 | 42% |
| NGAP (TS 38.413) - message | 131 | 60 | 6 | 65 | 0 | 0 | 46% |
| F1AP (TS 38.473) - ie | 2817 | 1196 | 55 | 1566 | 0 | 0 | 42% |
| F1AP (TS 38.473) - message | 158 | 58 | 1 | 99 | 0 | 0 | 37% |
| E1AP (TS 38.463) - ie | 1164 | 420 | 35 | 709 | 0 | 0 | 36% |
| E1AP (TS 38.463) - message | 72 | 23 | 1 | 48 | 0 | 0 | 32% |
| XnAP (TS 38.423) - ie | 2591 | 500 | 57 | 2034 | 0 | 0 | 19% |
| XnAP (TS 38.423) - message | 89 | 17 | 1 | 71 | 0 | 0 | 19% |
| NRPPa (TS 38.455) - ie | 636 | 333 | 31 | 272 | 0 | 0 | 52% |
| NRPPa (TS 38.455) - message | 39 | 16 | 2 | 21 | 0 | 0 | 41% |
| MAC control elements (TS 38.321) - mac_ce | 48 | 20 | 5 | 1 | 22 | 0 | 42% |
| NAS 5GMM/5GSM (TS 24.501) - nas_message | 44 | 0 | 0 | 0 | 0 | 44 | - |

## Cross-check against the hand-written gap spec

36 agree, 7 disagree, 1 inconclusive, 3 not scannable.

| Need | Recorded | Scanner | Verdict |
|---|---|---|---|
| MIB fields | implemented | implemented | agree |
| SIB1 message (BCCH-DL-SCH SIB1) | implemented | implemented | agree |
| SIB1 uac-BarringInfo (access control) | missing | implemented | disagree |
| SIB1 UE timers and constants | implemented | implemented | agree |
| SIB1 servingCellConfigCommon | implemented | implemented | agree |
| SIB2 | implemented | implemented | agree |
| SIB3 | implemented | implemented | agree |
| SIB4 | implemented | implemented | agree |
| SIB5 | implemented | implemented | agree |
| SIB6 (ETWS) | implemented | implemented | agree |
| SIB7 (ETWS) | implemented | implemented | agree |
| SIB8 (CMAS) | implemented | implemented | agree |
| SIB9 (GPS time and UTC) | missing | packed_unused | agree |
| SIB10 (HRNN) | missing | implemented | disagree |
| SIB11 (logged MDT) | missing | implemented | disagree |
| SIB12 (sidelink) | missing | implemented | disagree |
| SIB13 (V2X) | missing | packed_unused | agree |
| SIB14 (V2X) | missing | packed_unused | agree |
| SIB15 (disaster roaming) | missing | implemented | disagree |
| SIB16 (slice reselection) | implemented | implemented | agree |
| SIB17 (TRS) | missing | implemented | disagree |
| SIB18 (GIN for SNPN) | missing | implemented | disagree |
| SIB19 (NTN) | implemented | implemented | agree |
| On-demand SI (SI request by phone via RACH) | unknown | packed_unused | inconclusive |
| RRCSetupRequest | implemented | implemented | agree |
| RRCSetup | implemented | implemented | agree |
| RRCSetupComplete | implemented | implemented | agree |
| Security Mode Command | implemented | implemented | agree |
| Security Mode Complete | implemented | implemented | agree |
| UE capability enquiry | implemented | implemented | agree |
| UE capability information | implemented | implemented | agree |
| RRCReconfiguration | implemented | implemented | agree |
| RRC re-establishment | implemented | implemented, implemented | agree |
| RRC_INACTIVE (resume) | implemented | implemented, implemented | agree |
| Paging | implemented | implemented, implemented | agree |
| NG setup with AMF | implemented | implemented | agree |
| Initial Context Setup with security keys | implemented | implemented | agree |
| NAS carried as opaque payload (UL/DL NAS Transport) | implemented | implemented, implemented | agree |
| PDU Session Resource Setup | implemented | implemented | agree |
| PDU Session Resource Modify | implemented | implemented | agree |
| PDU Session Resource Release | implemented | implemented | agree |
| E1AP bearer context | implemented | implemented | agree |
| F1AP UE context | implemented | implemented | agree |
| F1AP Write-Replace Warning (PWS) | implemented | implemented | agree |
| Test PLMN 001/01 and SIM provisioning | missing | - | not_scanned |
| Other SDRs (LimeSDR, bladeRF, PlutoSDR) | missing | - | not_scanned |
| Stable throughput on real phones | unknown | - | not_scanned |

## Gaps to work on

### RRC (NR) (TS 38.331)

- 📦 `DL-DCCH` **counter_check**
- 📦 `DL-DCCH` **mob_from_nr_cmd**
- 📦 `DL-DCCH` **dl_ded_msg_segment_r16**
- 📦 `DL-DCCH` **dl_info_transfer_mrdc_r16**
- 📦 `DL-DCCH` **logged_meas_cfg_r16**
- 📦 `UL-CCCH` **rrc_sys_info_request**
- 📦 `UL-DCCH` **counter_check_resp**
- 📦 `UL-DCCH` **ue_assist_info**
- 📦 `UL-DCCH` **fail_info**
- 📦 `UL-DCCH` **ul_info_transfer_mrdc**
- 📦 `UL-DCCH` **scg_fail_info**
- 📦 `UL-DCCH` **scg_fail_info_eutra**

### RRC (NR) (TS 38.331) - SIBs

- 📦 `SIB` **sib9**
- 📦 `SIB` **sib13_v1610**
- 📦 `SIB` **sib14_v1610**
- 📦 `SIB` **sib20_v1700**
- 📦 `SIB` **sib21_v1700**
- 📦 `SIB` **sib22_v1800**
- 📦 `SIB` **sib23_v1800**
- 📦 `SIB` **sib24_v1800**
- 📦 `SIB` **sib25_v1800**
- 📦 `SIB` **sib17bis_v1820**

### NGAP (TS 38.413)

- 📦 `initiating message` **broadcast_session_mod_request**
- 📦 `initiating message` **broadcast_session_release_request**
- 📦 `initiating message` **broadcast_session_setup_request**
- 📦 `initiating message` **broadcast_session_transport_request**
- 📦 `initiating message` **distribution_setup_request**
- 📦 `initiating message` **distribution_release_request**
- 📦 `initiating message` **mt_communication_handling_request**
- 📦 `initiating message` **multicast_session_activation_request**
- 📦 `initiating message` **multicast_session_deactivation_request**
- 📦 `initiating message` **multicast_session_upd_request**
- 📦 `initiating message` **pws_cancel_request**
- 📦 `initiating message` **ran_cfg_upd**
- 📦 `initiating message` **timing_synchronisation_status_request**
- 📦 `initiating message` **ue_radio_cap_check_request**
- 📦 `initiating message` **ue_radio_cap_id_map_request**
- 📦 `initiating message` **amf_cp_relocation_ind**
- 📦 `initiating message` **broadcast_session_release_required**
- 📦 `initiating message` **cell_traffic_trace**
- 📦 `initiating message` **conn_establishment_ind**
- 📦 `initiating message` **deactiv_trace**
- 📦 `initiating message` **dl_ran_cfg_transfer**
- 📦 `initiating message` **dl_ran_early_status_transfer**
- 📦 `initiating message` **dl_rim_info_transfer**
- 🧪 `initiating message` **ho_success**
- 🧪 `initiating message` **location_report**
- 🧪 `initiating message` **location_report_fail_ind**
- 📦 `initiating message` **multicast_group_paging**
- 📦 `initiating message` **nas_non_delivery_ind**
- 🧪 `initiating message` **pdu_session_res_notify**
- 📦 `initiating message` **private_msg**
- 📦 `initiating message` **pws_fail_ind**
- 📦 `initiating message` **pws_restart_ind**
- 📦 `initiating message` **ran_cp_relocation_ind**
- 📦 `initiating message` **ran_paging_request**
- 📦 `initiating message` **retrieve_ue_info**
- 📦 `initiating message` **secondary_rat_data_usage_report**
- 📦 `initiating message` **timing_synchronisation_status_report**
- 📦 `initiating message` **trace_fail_ind**
- 📦 `initiating message` **trace_start**
- 📦 `initiating message` **ue_info_transfer**
- 📦 `initiating message` **ue_tnla_binding_release_request**
- 📦 `initiating message` **ul_non_ue_associated_nrppa_transport**
- 📦 `initiating message` **ul_ran_cfg_transfer**
- 📦 `initiating message` **ul_ran_early_status_transfer**
- 📦 `initiating message` **ul_rim_info_transfer**
- 📦 `initiating message` **ul_ue_associated_nrppa_transport**
- 🧪 `successful outcome` **amf_cfg_upd_ack**
- 📦 `successful outcome` **broadcast_session_mod_resp**
- 📦 `successful outcome` **broadcast_session_release_resp**
- 📦 `successful outcome` **broadcast_session_setup_resp**
- 📦 `successful outcome` **broadcast_session_transport_resp**
- 📦 `successful outcome` **distribution_setup_resp**
- 📦 `successful outcome` **distribution_release_resp**
- 📦 `successful outcome` **mt_communication_handling_resp**
- 📦 `successful outcome` **multicast_session_activation_resp**
- 📦 `successful outcome` **multicast_session_deactivation_resp**
- 📦 `successful outcome` **multicast_session_upd_resp**
- 📦 `successful outcome` **pws_cancel_resp**
- 📦 `successful outcome` **ran_cfg_upd_ack**
- 📦 `successful outcome` **timing_synchronisation_status_resp**
- 📦 `successful outcome` **ue_radio_cap_id_map_resp**
- 🧪 `unsuccessful outcome` **amf_cfg_upd_fail**
- 📦 `unsuccessful outcome` **broadcast_session_mod_fail**
- 📦 `unsuccessful outcome` **broadcast_session_setup_fail**
- 📦 `unsuccessful outcome` **broadcast_session_transport_fail**
- 📦 `unsuccessful outcome` **distribution_setup_fail**
- 📦 `unsuccessful outcome` **mt_communication_handling_fail**
- 📦 `unsuccessful outcome` **multicast_session_activation_fail**
- 📦 `unsuccessful outcome` **multicast_session_upd_fail**
- 📦 `unsuccessful outcome` **ran_cfg_upd_fail**
- 📦 `unsuccessful outcome` **timing_synchronisation_status_fail**

### F1AP (TS 38.473)

- 📦 `initiating message` **bap_map_cfg**
- 📦 `initiating message` **gnb_du_res_cfg**
- 📦 `initiating message` **iab_tnl_address_request**
- 📦 `initiating message` **iab_up_cfg_upd_request**
- 📦 `initiating message` **res_status_request**
- 📦 `initiating message` **broadcast_context_setup_request**
- 📦 `initiating message` **broadcast_context_release_cmd**
- 📦 `initiating message` **broadcast_context_mod_request**
- 📦 `initiating message` **multicast_context_setup_request**
- 📦 `initiating message` **multicast_context_release_cmd**
- 📦 `initiating message` **multicast_context_mod_request**
- 📦 `initiating message` **multicast_distribution_setup_request**
- 📦 `initiating message` **multicast_distribution_release_cmd**
- 📦 `initiating message` **pdc_meas_initiation_request**
- 📦 `initiating message` **prs_cfg_request**
- 📦 `initiating message` **meas_precfg_required**
- 📦 `initiating message` **timing_synchronisation_status_request**
- 📦 `initiating message` **multicast_context_notif_ind**
- 📦 `initiating message` **multicast_common_cfg_request**
- 📦 `initiating message` **ue_inactivity_notif**
- 📦 `initiating message` **private_msg**
- 📦 `initiating message` **sys_info_delivery_cmd**
- 📦 `initiating message` **notify**
- 📦 `initiating message` **pws_restart_ind**
- 📦 `initiating message` **pws_fail_ind**
- 📦 `initiating message` **gnb_du_status_ind**
- 🧪 `initiating message` **rrc_delivery_report**
- 📦 `initiating message` **network_access_rate_reduction**
- 📦 `initiating message` **trace_start**
- 📦 `initiating message` **deactiv_trace**
- 📦 `initiating message` **du_cu_radio_info_transfer**
- 📦 `initiating message` **cu_du_radio_info_transfer**
- 📦 `initiating message` **res_status_upd**
- 📦 `initiating message` **access_and_mob_ind**
- 📦 `initiating message` **cell_traffic_trace**
- 📦 `initiating message` **positioning_assist_info_ctrl**
- 📦 `initiating message` **positioning_assist_info_feedback**
- 📦 `initiating message` **positioning_meas_report**
- 📦 `initiating message` **positioning_meas_abort**
- 📦 `initiating message` **positioning_meas_fail_ind**
- 📦 `initiating message` **positioning_meas_upd**
- 📦 `initiating message` **positioning_deactivation**
- 📦 `initiating message` **positioning_info_upd**
- 📦 `initiating message` **multicast_group_paging**
- 📦 `initiating message` **broadcast_context_release_request**
- 📦 `initiating message` **multicast_context_release_request**
- 📦 `initiating message` **pdc_meas_report**
- 📦 `initiating message` **pdc_meas_termination_cmd**
- 📦 `initiating message` **pdc_meas_fail_ind**
- 📦 `initiating message` **meas_activation**
- 📦 `initiating message` **qo_e_info_transfer**
- 📦 `initiating message` **pos_sys_info_delivery_cmd**
- 📦 `initiating message` **du_cu_cell_switch_notif**
- 📦 `initiating message` **cu_du_cell_switch_notif**
- 📦 `initiating message` **du_cu_tai_nformation_transfer**
- 📦 `initiating message` **cu_du_tai_nformation_transfer**
- 📦 `initiating message` **qo_e_info_transfer_ctrl**
- 📦 `initiating message` **rach_ind**
- 📦 `initiating message` **timing_synchronisation_status_report**
- 📦 `initiating message` **miabf1_setup_trigger**
- 📦 `initiating message` **miabf1_setup_outcome_notif**
- 📦 `initiating message` **broadcast_transport_res_request**
- 📦 `initiating message` **du_cu_access_and_mob_ind**
- 📦 `initiating message` **srs_info_reserv_notif**
- 📦 `initiating message` **cu_du_mob_initiation_request**
- 📦 `successful outcome` **bap_map_cfg_ack**
- 📦 `successful outcome` **gnb_du_res_cfg_ack**
- 📦 `successful outcome` **iab_tnl_address_resp**
- 📦 `successful outcome` **iab_up_cfg_upd_resp**
- 📦 `successful outcome` **res_status_resp**
- 📦 `successful outcome` **broadcast_context_setup_resp**
- 📦 `successful outcome` **broadcast_context_release_complete**
- 📦 `successful outcome` **broadcast_context_mod_resp**
- 📦 `successful outcome` **multicast_context_setup_resp**
- 📦 `successful outcome` **multicast_context_release_complete**
- 📦 `successful outcome` **multicast_context_mod_resp**
- 📦 `successful outcome` **multicast_distribution_setup_resp**
- 📦 `successful outcome` **multicast_distribution_release_complete**
- 📦 `successful outcome` **pdc_meas_initiation_resp**
- 📦 `successful outcome` **prs_cfg_resp**
- 📦 `successful outcome` **meas_precfg_confirm**
- 📦 `successful outcome` **timing_synchronisation_status_resp**
- 📦 `successful outcome` **multicast_context_notif_confirm**
- 📦 `successful outcome` **multicast_common_cfg_resp**
- 📦 `unsuccessful outcome` **bap_map_cfg_fail**
- 📦 `unsuccessful outcome` **gnb_du_res_cfg_fail**
- 📦 `unsuccessful outcome` **iab_tnl_address_fail**
- 📦 `unsuccessful outcome` **iab_up_cfg_upd_fail**
- 📦 `unsuccessful outcome` **res_status_fail**
- 📦 `unsuccessful outcome` **broadcast_context_setup_fail**
- 📦 `unsuccessful outcome` **broadcast_context_mod_fail**
- 📦 `unsuccessful outcome` **multicast_context_setup_fail**
- 📦 `unsuccessful outcome` **multicast_context_mod_fail**
- 📦 `unsuccessful outcome` **multicast_distribution_setup_fail**
- 📦 `unsuccessful outcome` **pdc_meas_initiation_fail**
- 📦 `unsuccessful outcome` **prs_cfg_fail**
- 📦 `unsuccessful outcome` **meas_precfg_refuse**
- 📦 `unsuccessful outcome` **timing_synchronisation_status_fail**
- 📦 `unsuccessful outcome` **multicast_context_notif_refuse**
- 📦 `unsuccessful outcome` **multicast_common_cfg_refuse**

### E1AP (TS 38.463)

- 📦 `initiating message` **gnb_cu_cp_e1_setup_request**
- 📦 `initiating message` **gnb_cu_up_cfg_upd**
- 📦 `initiating message` **gnb_cu_cp_cfg_upd**
- 📦 `initiating message` **res_status_request**
- 📦 `initiating message` **iab_up_tnl_address_upd**
- 📦 `initiating message` **bc_bearer_context_setup_request**
- 📦 `initiating message` **bc_bearer_context_mod_request**
- 📦 `initiating message` **bc_bearer_context_mod_required**
- 📦 `initiating message` **bc_bearer_context_release_cmd**
- 📦 `initiating message` **mc_bearer_context_setup_request**
- 📦 `initiating message` **mc_bearer_context_mod_request**
- 📦 `initiating message` **mc_bearer_context_mod_required**
- 📦 `initiating message` **mc_bearer_context_release_cmd**
- 📦 `initiating message` **ul_data_notif**
- 📦 `initiating message` **data_usage_report**
- 📦 `initiating message` **gnb_cu_up_counter_check_request**
- 📦 `initiating message` **gnb_cu_up_status_ind**
- 📦 `initiating message` **mrdc_data_usage_report**
- 📦 `initiating message` **deactiv_trace**
- 📦 `initiating message` **trace_start**
- 📦 `initiating message` **private_msg**
- 📦 `initiating message` **cell_traffic_trace**
- 📦 `initiating message` **res_status_upd**
- 📦 `initiating message` **early_forwarding_sn_transfer**
- 📦 `initiating message` **gnb_cu_cp_meas_results_info**
- 📦 `initiating message` **iabpsk_notif**
- 📦 `initiating message` **bc_bearer_context_release_request**
- 📦 `initiating message` **mc_bearer_context_release_request**
- 📦 `initiating message` **mc_bearer_notif**
- 📦 `successful outcome` **gnb_cu_cp_e1_setup_resp**
- 📦 `successful outcome` **gnb_cu_up_cfg_upd_ack**
- 📦 `successful outcome` **gnb_cu_cp_cfg_upd_ack**
- 🧪 `successful outcome` **bearer_context_mod_confirm**
- 📦 `successful outcome` **res_status_resp**
- 📦 `successful outcome` **iab_up_tnl_address_upd_ack**
- 📦 `successful outcome` **bc_bearer_context_setup_resp**
- 📦 `successful outcome` **bc_bearer_context_mod_resp**
- 📦 `successful outcome` **bc_bearer_context_mod_confirm**
- 📦 `successful outcome` **bc_bearer_context_release_complete**
- 📦 `successful outcome` **mc_bearer_context_setup_resp**
- 📦 `successful outcome` **mc_bearer_context_mod_resp**
- 📦 `successful outcome` **mc_bearer_context_mod_confirm**
- 📦 `successful outcome` **mc_bearer_context_release_complete**
- 📦 `unsuccessful outcome` **res_status_fail**
- 📦 `unsuccessful outcome` **iab_up_tnl_address_upd_fail**
- 📦 `unsuccessful outcome` **bc_bearer_context_setup_fail**
- 📦 `unsuccessful outcome` **bc_bearer_context_mod_fail**
- 📦 `unsuccessful outcome` **mc_bearer_context_setup_fail**
- 📦 `unsuccessful outcome` **mc_bearer_context_mod_fail**

### XnAP (TS 38.423)

- 📦 `initiating message` **sn_ode_addition_request**
- 📦 `initiating message` **sn_ode_mod_request**
- 📦 `initiating message` **sn_ode_mod_required**
- 📦 `initiating message` **sn_ode_release_request**
- 📦 `initiating message` **sn_ode_release_required**
- 📦 `initiating message` **sn_ode_change_required**
- 📦 `initiating message` **xn_removal_request**
- 📦 `initiating message` **e_utra_nr_cell_res_coordination_request**
- 📦 `initiating message` **cell_activation_request**
- 📦 `initiating message` **reset_request**
- 📦 `initiating message` **res_status_request**
- 📦 `initiating message` **mob_change_request**
- 📦 `initiating message` **iab_transport_migration_management_request**
- 📦 `initiating message` **iab_transport_migration_mod_request**
- 📦 `initiating message` **iab_res_coordination_request**
- 📦 `initiating message` **partial_ue_context_transfer**
- 📦 `initiating message` **data_collection_request**
- 📦 `initiating message` **ran_paging**
- 📦 `initiating message` **xn_u_address_ind**
- 📦 `initiating message` **sn_ode_recfg_complete**
- 📦 `initiating message` **sn_ode_counter_check_request**
- 📦 `initiating message` **rrc_transfer**
- 🧪 `initiating message` **error_ind**
- 📦 `initiating message` **private_msg**
- 📦 `initiating message` **notif_ctrl_ind**
- 📦 `initiating message` **activity_notif**
- 📦 `initiating message` **secondary_rat_data_usage_report**
- 📦 `initiating message` **deactiv_trace**
- 📦 `initiating message` **trace_start**
- 📦 `initiating message` **early_status_transfer**
- 📦 `initiating message` **fail_ind**
- 📦 `initiating message` **ho_report**
- 📦 `initiating message` **res_status_upd**
- 📦 `initiating message` **access_and_mob_ind**
- 📦 `initiating message` **cell_traffic_trace**
- 📦 `initiating message` **ran_multicast_group_paging**
- 📦 `initiating message` **scg_fail_info_report**
- 📦 `initiating message` **scg_fail_transfer**
- 📦 `initiating message` **f1_c_traffic_transfer**
- 📦 `initiating message` **retrieve_ue_context_confirm**
- 📦 `initiating message` **cp_c_cancel**
- 📦 `initiating message` **rach_ind**
- 📦 `initiating message` **data_collection_upd**
- 📦 `successful outcome` **sn_ode_addition_request_ack**
- 📦 `successful outcome` **sn_ode_mod_request_ack**
- 📦 `successful outcome` **sn_ode_mod_confirm**
- 📦 `successful outcome` **sn_ode_release_request_ack**
- 📦 `successful outcome` **sn_ode_release_confirm**
- 📦 `successful outcome` **sn_ode_change_confirm**
- 📦 `successful outcome` **xn_removal_resp**
- 📦 `successful outcome` **e_utra_nr_cell_res_coordination_resp**
- 📦 `successful outcome` **cell_activation_resp**
- 📦 `successful outcome` **reset_resp**
- 📦 `successful outcome` **res_status_resp**
- 📦 `successful outcome` **mob_change_ack**
- 📦 `successful outcome` **iab_transport_migration_management_resp**
- 📦 `successful outcome` **iab_transport_migration_mod_resp**
- 📦 `successful outcome` **iab_res_coordination_resp**
- 📦 `successful outcome` **partial_ue_context_transfer_ack**
- 📦 `successful outcome` **data_collection_resp**
- 📦 `unsuccessful outcome` **sn_ode_addition_request_reject**
- 📦 `unsuccessful outcome` **sn_ode_mod_request_reject**
- 📦 `unsuccessful outcome` **sn_ode_mod_refuse**
- 📦 `unsuccessful outcome` **sn_ode_release_reject**
- 📦 `unsuccessful outcome` **sn_ode_change_refuse**
- 📦 `unsuccessful outcome` **xn_removal_fail**
- 📦 `unsuccessful outcome` **cell_activation_fail**
- 📦 `unsuccessful outcome` **res_status_fail**
- 📦 `unsuccessful outcome` **mob_change_fail**
- 📦 `unsuccessful outcome` **iab_transport_migration_management_reject**
- 📦 `unsuccessful outcome` **partial_ue_context_transfer_fail**
- 📦 `unsuccessful outcome` **data_collection_fail**

### NRPPa (TS 38.455)

- 📦 `initiating message` **prs_cfg_request**
- 📦 `initiating message` **meas_precfg_required**
- 🧪 `initiating message` **e_c_id_meas_fail_ind**
- 🧪 `initiating message` **e_c_id_meas_report**
- 📦 `initiating message` **error_ind**
- 📦 `initiating message` **private_msg**
- 📦 `initiating message` **assist_info_ctrl**
- 📦 `initiating message` **assist_info_feedback**
- 📦 `initiating message` **positioning_info_upd**
- 📦 `initiating message` **meas_report**
- 📦 `initiating message` **meas_upd**
- 📦 `initiating message` **meas_abort**
- 📦 `initiating message` **meas_fail_ind**
- 📦 `initiating message` **positioning_deactivation**
- 📦 `initiating message` **meas_activation**
- 📦 `initiating message` **srs_info_reserv_notif**
- 📦 `successful outcome` **otdoa_info_resp**
- 📦 `successful outcome` **trp_info_resp**
- 📦 `successful outcome` **prs_cfg_resp**
- 📦 `successful outcome` **meas_precfg_confirm**
- 📦 `unsuccessful outcome` **otdoa_info_fail**
- 📦 `unsuccessful outcome` **prs_cfg_fail**
- 📦 `unsuccessful outcome` **meas_precfg_refuse**

### MAC control elements (TS 38.321)

- 🧪 `DL-SCH` **Recommended bit rate** (LCID 47.)
- ❌ `DL-SCH` **SP ZP CSI-RS Resource Set Activation/Deactivation** (LCID 48.)
- ❌ `DL-SCH` **PUCCH spatial relation Activation/Deactivation** (LCID 49.)
- ❌ `DL-SCH` **SP SRS Activation/Deactivation** (LCID 50.)
- ❌ `DL-SCH` **SP CSI reporting on PUCCH Activation/Deactivation** (LCID 51.)
- ❌ `DL-SCH` **TCI State Indication for UE-specific PDCCH** (LCID 52.)
- ❌ `DL-SCH` **TCI States Activation/Deactivation for UE-specific PDSCH** (LCID 53.)
- ❌ `DL-SCH` **Aperiodic CSI Trigger State Subselection** (LCID 54.)
- ❌ `DL-SCH` **SP CSI-RS/CSI-IM Resource Set Activation/Deactivation** (LCID 55.)
- ❌ `DL-SCH` **Duplication Activation/Deactivation** (LCID 56.)
- 🧪 `DL-SCH` **SCell Activation/Deactivation (4 octets)** (LCID 57.)
- 🧪 `DL-SCH` **SCell Activation/Deactivation (1 octet)** (LCID 58.)
- 🧪 `DL-SCH` **Long DRX Command** (LCID 59.)
- 🧪 `DL-SCH` **DRX Command** (LCID 60.)
- 📦 `UL-SCH` **Recommended bit rate query** (symbol defined in the LCID enum but never used. LCID 53.)
- ❌ `DL-SCH` **Absolute Timing Advance Command (NTN, Rel-17)** (LCID eLCID.)
- ❌ `DL-SCH` **Enhanced TCI States Activation/Deactivation for UE-specific PDSCH (Rel-16)** (LCID eLCID.)
- ❌ `DL-SCH` **Unified TCI States Activation/Deactivation (Rel-17)** (LCID eLCID.)
- ❌ `DL-SCH` **Enhanced PUCCH spatial relation Activation/Deactivation (Rel-16)** (LCID eLCID.)
- ❌ `DL-SCH` **Enhanced SP/AP SRS spatial relation indication (Rel-16)** (LCID eLCID.)
- ❌ `DL-SCH` **Duplication RLC Activation/Deactivation (Rel-16)** (LCID eLCID.)
- ❌ `DL-SCH` **Positioning measurement gap Activation/Deactivation (Rel-17)** (LCID eLCID.)
- ❌ `UL-SCH` **Enhanced BSR (IAB, Rel-16)** (LCID eLCID.)
- ❌ `UL-SCH` **Pre-emptive BSR (Rel-17)** (LCID eLCID.)
- ❌ `UL-SCH` **Sidelink BSR / Truncated Sidelink BSR** (LCID eLCID.)
- ❌ `UL-SCH` **SCell beam failure recovery MAC CE (Short/Long)** (LCID eLCID.)
- ❌ `UL-SCH` **Enhanced beam failure recovery MAC CE (Rel-17)** (LCID eLCID.)
- ❌ `UL-SCH` **Desired guard symbol (IAB, Rel-17)** (LCID eLCID.)

## IE-level coverage

Walks the fields (RRC structs) or protocol IEs (NGAP, F1AP, E1AP, XnAP, NRPPa message containers) and checks whether production code mentions them. For the non-RRC protocols an IE counts only when the file that mentions it also names the message (a `weak` match, name found only elsewhere in the protocol, is counted but marked in the JSON). Common names can still give false positives, so treat 'referenced' as an upper bound and the unreferenced lists as reliable.

### RRC (NR) (TS 38.331)

4342 IEs, 1527 referenced (35%).

| Struct | Fields | Referenced | Unreferenced | Referenced % |
|---|---:|---:|---:|---:|
| `bwp_ul_ded_s` | 882 | 336 | 546 | 38% |
| `ue_nr_cap_s` | 765 | 170 | 595 | 22% |
| `serving_cell_cfg_s` | 461 | 127 | 334 | 28% |
| `cell_group_cfg_s` | 260 | 63 | 197 | 24% |
| `bwp_dl_ded_s` | 247 | 74 | 173 | 30% |
| `sp_cell_cfg_s` | 243 | 79 | 164 | 33% |
| `pusch_cfg_s` | 161 | 49 | 112 | 30% |
| `pdsch_cfg_s` | 127 | 42 | 85 | 33% |
| `serving_cell_cfg_common_s` | 125 | 66 | 59 | 53% |
| `serving_cell_cfg_common_sib_s` | 114 | 68 | 46 | 60% |
| `radio_bearer_cfg_s` | 103 | 41 | 62 | 40% |
| `sib1_s` | 100 | 59 | 41 | 59% |
| `pucch_cfg_s` | 87 | 34 | 53 | 39% |
| `rrc_recfg_ies_s` | 79 | 46 | 33 | 58% |
| `phys_cell_group_cfg_s` | 71 | 3 | 68 | 4% |
| `mac_cell_group_cfg_s` | 65 | 27 | 38 | 42% |
| `meas_cfg_s` | 57 | 37 | 20 | 65% |
| `sib4_s` | 54 | 31 | 23 | 57% |
| `sib2_s` | 53 | 27 | 26 | 51% |
| `rrc_setup_ies_s` | 45 | 26 | 19 | 58% |
| `sib5_s` | 34 | 15 | 19 | 44% |
| `pdcch_cfg_s` | 34 | 9 | 25 | 26% |
| `rrc_release_ies_s` | 33 | 13 | 20 | 39% |
| `csi_meas_cfg_s` | 29 | 19 | 10 | 66% |
| `pdcp_cfg_s` | 27 | 13 | 14 | 48% |
| `sib3_s` | 16 | 6 | 10 | 38% |
| `srs_cfg_s` | 14 | 5 | 9 | 36% |
| `rrc_recfg_v1530_ies_s` | 12 | 12 | 0 | 100% |
| `mib_s` | 8 | 7 | 1 | 88% |
| `sib8_s` | 8 | 6 | 2 | 75% |
| `sib9_s` | 8 | 0 | 8 | 0% |
| `sib7_s` | 7 | 6 | 1 | 86% |
| `sdap_cfg_s` | 6 | 6 | 0 | 100% |
| `sib6_s` | 4 | 3 | 1 | 75% |
| `rrc_reest_ies_s` | 3 | 2 | 1 | 67% |

<details><summary>Unreferenced fields of <code>sib1_s</code> (41)</summary>

- `sib1.use_full_resume_id_present`
- `sib1.cell_sel_info.q_rx_lev_min_offset`
- `sib1.cell_sel_info.q_rx_lev_min_sul`
- `sib1.cell_sel_info.q_qual_min_offset`
- `sib1.cell_access_related_info.cell_reserved_for_other_use_present`
- `sib1.cell_access_related_info.plmn_id_info_list.ranac`
- `sib1.cell_access_related_info.plmn_id_info_list.iab_support_r16_present`
- `sib1.cell_access_related_info.plmn_id_info_list.gnb_id_len_r17`
- `sib1.cell_access_related_info.plmn_id_info_list.mobile_iab_support_r18_present`
- `sib1.cell_access_related_info.cell_reserved_for_future_use_r16_present`
- `sib1.cell_access_related_info.npn_id_info_list_r16`
- `sib1.cell_access_related_info.snpn_access_info_list_r17`
- `sib1.si_sched_info.si_request_cfg`
- `sib1.si_sched_info.si_request_cfg.rach_occasions_si`
- `sib1.si_sched_info.si_request_cfg.si_request_period`
- `sib1.si_sched_info.si_request_cfg.si_request_res`
- `sib1.si_sched_info.si_request_cfg_sul`
- `sib1.si_sched_info.si_request_cfg_sul.rach_occasions_si`
- `sib1.si_sched_info.si_request_cfg_sul.si_request_period`
- `sib1.si_sched_info.si_request_cfg_sul.si_request_res`
- `sib1.si_sched_info.sys_info_area_id`
- `sib1.serving_cell_cfg_common.dl_cfg_common.pei_cfg_r17`
- `sib1.serving_cell_cfg_common.dl_cfg_common.init_dl_bwp_red_cap_r17`
- `sib1.serving_cell_cfg_common.dl_cfg_common.freq_info_dl_v1800`
- `sib1.serving_cell_cfg_common.supplementary_ul`
- `sib1.serving_cell_cfg_common.ch_access_mode_r16`
- `sib1.serving_cell_cfg_common.discovery_burst_win_len_r16`
- `sib1.serving_cell_cfg_common.high_speed_cfg_r16`
- `sib1.serving_cell_cfg_common.ch_access_mode2_r17_present`
- `sib1.serving_cell_cfg_common.discovery_burst_win_len_v1700`
- `sib1.serving_cell_cfg_common.high_speed_cfg_fr2_r17`
- `sib1.serving_cell_cfg_common.ul_cfg_common_v1700`
- `sib1.serving_cell_cfg_common.enhanced_meas_ngso_r17_present`
- `sib1.serving_cell_cfg_common.ra_ch_access_r17_present`
- `sib1.serving_cell_cfg_common.dl_cfg_common_v1760`
- `sib1.serving_cell_cfg_common.ul_cfg_common_v1760`
- `sib1.uac_barr_info.uac_barr_per_plmn_list`
- `sib1.uac_barr_info.uac_barr_per_plmn_list.plmn_id_idx`
- `sib1.uac_barr_info.uac_barr_per_plmn_list.uac_ac_barr_list_type`
- `sib1.uac_barr_info.uac_access_category1_sel_assist_info`
- `sib1.late_non_crit_ext`

</details>

<details><summary>Unreferenced fields of <code>mib_s</code> (1)</summary>

- `mib.sys_frame_num`

</details>

### NGAP (TS 38.413)

2502 IEs, 1139 referenced (46%).

Messages in use whose top-level IEs are never referenced (89 messages, largest first):

| Message | IEs | Unreferenced IEs |
|---|---:|---|
| `init_context_setup_request` | 55 | `trace_activation`, `mob_restrict_list`, `emergency_fallback_ind`, `cn_assisted_ran_tuning`, `srvcc_operation_possible`, `iab_authorized`, `enhanced_coverage_restrict`, `extended_connected_time`, +28 more |
| `ho_request` | 49 | `trace_activation`, `mob_restrict_list`, `cn_assisted_ran_tuning`, `srvcc_operation_possible`, `iab_authorized`, `enhanced_coverage_restrict`, `ue_diff_info`, `nr_v2x_services_authorized`, +23 more |
| `ue_context_mod_request` | 39 | `emergency_fallback_ind`, `new_amf_ue_ngap_id`, `cn_assisted_ran_tuning`, `srvcc_operation_possible`, `iab_authorized`, `nr_v2x_services_authorized`, `ltev2x_services_authorized`, `nr_ue_sidelink_aggr_max_bitrate`, +21 more |
| `path_switch_request_ack` | 41 | `cn_assisted_ran_tuning`, `srvcc_operation_possible`, `enhanced_coverage_restrict`, `extended_connected_time`, `ue_diff_info`, `nr_v2x_services_authorized`, `ltev2x_services_authorized`, `nr_ue_sidelink_aggr_max_bitrate`, +20 more |
| `init_ue_msg` | 22 | `sel_plmn_id`, `iab_node_ind`, `ce_mode_b_support_ind`, `ltem_ind`, `edt_session`, `authenticated_ind`, `npn_access_info`, `red_cap_ind`, +4 more |
| `dl_nas_transport` | 23 | `mob_restrict_list`, `srvcc_operation_possible`, `enhanced_coverage_restrict`, `extended_connected_time`, `ue_diff_info`, `ce_mode_brestricted`, `end_ind`, `ue_radio_cap_id`, +3 more |
| `pdu_session_res_modify_resp_transfer_ext` | 12 | `add_ngu_up_tnl_info`, `redundant_dl_ngu_up_tnl_info`, `redundant_ul_ngu_up_tnl_info`, `add_redundant_dl_qos_flow_per_tnl_info`, `add_redundant_ngu_up_tnl_info`, `mbs_support_ind`, `mbs_session_setupor_modify_resp_list`, `mbs_session_failedto_setupor_modify_list`, +3 more |
| `pdu_session_res_modify_request_transfer` | 14 | `ul_ngu_up_tnl_modify_list`, `network_instance`, `add_ul_ngu_up_tnl_info`, `common_network_instance`, `add_redundant_ul_ngu_up_tnl_info`, `redundant_common_network_instance`, `redundant_ul_ngu_up_tnl_info`, `mbs_session_setupor_modify_request_list`, +2 more |
| `pdu_session_res_setup_resp_transfer_ext` | 11 | `redundant_dl_qos_flow_per_tnl_info`, `add_redundant_dl_qos_flow_per_tnl_info`, `used_r_sn_info`, `mbs_support_ind`, `mbs_session_setup_resp_list`, `mbs_session_failedto_setup_list`, `qos_flow_tsc_list`, `ul_tl_container`, +2 more |
| `pdu_session_res_setup_request_transfer` | 16 | `add_ul_ngu_up_tnl_info`, `network_instance`, `common_network_instance`, `redundant_ul_ngu_up_tnl_info`, `add_redundant_ul_ngu_up_tnl_info`, `redundant_common_network_instance`, `redundant_pdu_session_info`, `mbs_session_setup_request_list`, +1 more |
| `conn_establishment_ind` | 16 | `end_ind`, `ue_diff_info`, `dl_cp_security_info`, `nb_iot_ue_prio`, `enhanced_coverage_restrict`, `ce_mode_brestricted`, `ue_radio_cap_id`, `extended_old_amf` |
| `ho_request_ack_transfer_ext` | 10 | `add_dl_up_tnl_info_for_ho_list`, `add_ul_forwarding_up_tnl_info`, `data_forwarding_resp_erab_list`, `redundant_dl_ngu_up_tnl_info`, `used_r_sn_info`, `mbs_support_ind`, `pdu_setbased_handling_ind`, `ecn_markingor_congestion_info_report_status` |
| `paging` | 16 | `nb_iot_paging_e_drx_info`, `nb_iot_paging_drx`, `enhanced_coverage_restrict`, `wus_assist_info`, `eutra_paginge_drx_info`, `ce_mode_brestricted`, `paging_cause`, `pe_ip_sassist_info` |
| `path_switch_request_transfer_ext` | 9 | `redundant_dl_ngu_up_tnl_info`, `redundant_dl_ngu_tnl_info_reused`, `add_redundant_dl_qos_flow_per_tnl_info`, `used_r_sn_info`, `mbs_support_ind`, `pdu_setbased_handling_ind`, `ecn_markingor_congestion_info_report_status` |
| `core_network_assist_info_for_inactive_ext` | 9 | `eutra_paginge_drx_info`, `mico_all_plmn`, `paging_cause_ind_for_voice_service`, `pe_ip_sassist_info`, `hashed_ue_id_idx_value`, `cn_mt_communication_handling` |
| `broadcast_session_setup_request` | 5 | `mbs_session_id`, `mbs_service_area`, `mbs_session_setup_request_transfer`, `associated_session_id` |
| `cell_traffic_trace` | 7 | `ngran_trace_id`, `trace_collection_entity_ip_address`, `privacy_ind`, `trace_collection_entity_uri` |
| `ng_setup_resp` | 9 | `ue_retention_info`, `iab_supported`, `extended_amf_name`, `mobile_iab_supported` |
| `qos_flow_add_or_modify_request_item_ext` | 5 | `tsc_traffic_characteristics`, `redundant_qos_flow_ind`, `dl_tl_container`, `ecn_markingor_congestion_info_report_request` |
| `qos_flow_add_or_modify_resp_item_ext` | 5 | `current_qos_para_set_idx`, `tsc_traffic_characteristics_feedback`, `ul_tl_container`, `an_packet_delay_budget_ul` |
| `ue_context_resume_request` | 9 | `pdu_session_res_resume_list_res_req`, `pdu_session_res_failed_to_resume_list_res_req`, `suspend_request_ind`, `paging_assis_datafor_c_ecapab_ue` |
| `ue_context_resume_resp` | 8 | `pdu_session_res_resume_list_res_res`, `pdu_session_res_failed_to_resume_list_res_res`, `suspend_resp_ind`, `extended_connected_time` |
| `distribution_release_request` | 4 | `mbs_session_id`, `mbs_area_session_id`, `mbs_distribution_release_request_transfer` |
| `distribution_setup_fail` | 5 | `mbs_session_id`, `mbs_area_session_id`, `mbs_distribution_setup_unsuccessful_transfer` |
| `distribution_setup_resp` | 4 | `mbs_session_id`, `mbs_area_session_id`, `mbs_distribution_setup_resp_transfer` |
| `ho_cmd_transfer_ext` | 5 | `add_dl_forwarding_up_tnl_info`, `add_ul_forwarding_up_tnl_info`, `data_forwarding_resp_erab_list` |
| `ho_request_ack` | 9 | `npn_access_info`, `red_cap_ind`, `e_red_cap_ind` |
| `ng_setup_request` | 7 | `ue_retention_info`, `nb_iot_default_paging_drx`, `extended_ran_node_name` |
| `pdu_session_res_modify_ind_transfer_ext` | 6 | `redundant_dl_qos_flow_per_tnl_info`, `add_redundant_dl_qos_flow_per_tnl_info`, `ecn_markingor_congestion_info_report_status` |
| `pws_restart_ind` | 4 | `cell_id_list_for_restart`, `tai_list_for_restart`, `emergency_area_id_list_for_restart` |
| `ran_cfg_upd` | 7 | `ngran_tnl_assoc_to_rem_list`, `nb_iot_default_paging_drx`, `extended_ran_node_name` |
| `target_ngran_node_to_source_ngran_node_transparent_container_ext` | 4 | `daps_resp_info_list`, `mbs_active_session_info_targetto_source_list`, `ngap_ie_support_info_resp_list` |
| `ul_nas_transport` | 7 | `w_agf_id_info`, `tngf_id_info`, `twif_id_info` |
| `user_location_info_nr_ext` | 4 | `pscell_info`, `n_id`, `mobile_iab_mt_user_location_info` |
| `broadcast_session_mod_fail` | 4 | `mbs_session_id`, `mbs_session_mod_fail_transfer` |
| `broadcast_session_mod_resp` | 3 | `mbs_session_id`, `mbs_session_mod_resp_transfer` |
| `broadcast_session_release_resp` | 3 | `mbs_session_id`, `mbs_session_release_resp_transfer` |
| `broadcast_session_setup_fail` | 4 | `mbs_session_id`, `mbs_session_setup_fail_transfer` |
| `broadcast_session_setup_resp` | 3 | `mbs_session_id`, `mbs_session_setup_resp_transfer` |
| `broadcast_session_transport_fail` | 4 | `mbs_session_id`, `broadcast_transport_fail_transfer` |

### F1AP (TS 38.473)

2817 IEs, 1251 referenced (44%).

Messages in use whose top-level IEs are never referenced (118 messages, largest first):

| Message | IEs | Unreferenced IEs |
|---|---:|---|
| `ue_context_mod_request` | 95 | `add_rrm_prio_idx`, `lower_layer_presence_status_change`, `bh_chs_to_be_setup_mod_list`, `bh_chs_to_be_modified_list`, `bh_chs_to_be_released_list`, `nr_v2x_services_authorized`, `ltev2x_services_authorized`, `nr_ue_sidelink_aggr_max_bitrate`, +55 more |
| `ue_context_setup_request` | 64 | `trace_activation`, `add_rrm_prio_idx`, `bh_chs_to_be_setup_list`, `cfg_bap_address`, `nr_v2x_services_authorized`, `ltev2x_services_authorized`, `nr_ue_sidelink_aggr_max_bitrate`, `lte_ue_sidelink_aggr_max_bitrate`, +31 more |
| `ue_context_mod_resp` | 43 | `bh_chs_setup_mod_list`, `bh_chs_modified_list`, `bh_chs_failed_to_be_setup_mod_list`, `bh_chs_failed_to_be_modified_list`, `sl_drbs_setup_mod_list`, `sl_drbs_modified_list`, `sl_drbs_failed_to_be_setup_mod_list`, `sl_drbs_failed_to_be_modified_list`, +16 more |
| `served_cell_info_ext` | 18 | `cell_direction`, `bplmn_id_info_list`, `cell_type`, `cfg_tac_ind`, `aggressor_gnb_set_id`, `victim_gnb_set_id`, `iab_info_iab_du`, `ssb_positions_in_burst`, +8 more |
| `ue_context_setup_resp` | 30 | `bh_chs_setup_list`, `bh_chs_failed_to_be_setup_list`, `sl_drbs_setup_list`, `sl_drbs_failed_to_be_setup_list`, `scg_activation_status`, `uu_rlc_ch_setup_list`, `uu_rlc_ch_failed_to_be_setup_list`, `pc5_rlc_ch_setup_list`, +7 more |
| `ue_context_mod_required` | 19 | `drbs_required_to_be_modified_list`, `srbs_required_to_be_released_list`, `drbs_required_to_be_released_list`, `bh_chs_required_to_be_released_list`, `sl_drbs_required_to_be_modified_list`, `sl_drbs_required_to_be_released_list`, `target_cells_to_cancel`, `uu_rlc_ch_required_to_be_modified_list`, +6 more |
| `cu_to_du_rrc_info_ext` | 18 | `ue_assist_info`, `ue_assist_info_eutra`, `mu_si_m_gap_cfg`, `sdt_mac_phy_cg_cfg`, `mb_si_nterest_ind`, `need_for_gaps_info_nr`, `need_for_gap_ncsg_info_nr`, `need_for_gap_ncsg_info_eutra`, +5 more |
| `gnb_cu_cfg_upd` | 17 | `protected_eutra_res_list_present`, `gnb_cu_tnl_assoc_to_add_list`, `gnb_cu_tnl_assoc_to_rem_list`, `gnb_cu_tnl_assoc_to_upd_list`, `neighbour_cell_info_list`, `transport_layer_address_info`, `ul_bh_non_up_traffic_map`, `bap_address`, +4 more |
| `paging` | 17 | `ran_ue_paging_drx`, `cn_ue_paging_drx`, `nr_paginge_drx_infofor_rrc_inactive`, `paging_cause`, `pe_ip_s_assist_info`, `ue_paging_cap`, `extended_ue_id_idx_value`, `hashed_ue_id_idx_value`, +2 more |
| `drbs_to_be_modified_item_ext` | 11 | `ul_pdcp_sn_len`, `bearer_type_change`, `dupl_activation`, `dc_based_dupl_cfg`, `dc_based_dupl_activation`, `add_pdcp_dupl_tnl_list`, `rlc_dupl_info`, `tx_stop_ind`, +1 more |
| `broadcast_context_setup_request` | 9 | `gnb_cu_mbs_f1ap_id`, `mbs_session_id`, `mbs_service_area`, `mbs_cu_to_du_rrc_info`, `broadcast_m_rbs_to_be_setup_list`, `supported_ue_type_list`, `associated_session_id`, `ran_sharing_assist_info` |
| `gnb_du_cfg_upd` | 14 | `cells_status_list`, `ded_si_delivery_needed_ue_list`, `gnb_du_tnl_assoc_to_rem_list`, `transport_layer_address_info`, `coverage_mod_notif`, `extended_gnb_du_name`, `rrc_terminating_iab_donor_related_info`, `mobile_iab_mt_user_location_info` |
| `bap_map_cfg` | 8 | `bh_routing_info_added_list`, `bh_routing_info_remd_list`, `traffic_map_info`, `buffer_size_thresh`, `bap_hdr_rewriting_added_list`, `re_routing_enable_ind`, `bap_hdr_rewriting_remd_list` |
| `broadcast_context_mod_resp` | 8 | `gnb_cu_mbs_f1ap_id`, `gnb_du_mbs_f1ap_id`, `broadcast_m_rbs_setup_mod_list`, `broadcast_m_rbs_failed_to_be_setup_mod_list`, `broadcast_m_rbs_modified_list`, `broadcast_m_rbs_failed_to_be_modified_list`, `broadcast_area_scope` |
| `dl_rrc_msg_transfer` | 16 | `ue_context_not_retrievable`, `redirected_rrc_msg`, `plmn_assist_info_for_net_shar`, `add_rrm_prio_idx`, `srb_map_info`, `plmn_idx_nr_assist_info_for_net_shar`, `area_specific_semi_persistent_srs_pos_info` |
| `multicast_context_mod_resp` | 8 | `gnb_cu_mbs_f1ap_id`, `gnb_du_mbs_f1ap_id`, `multicast_m_rbs_setup_mod_list`, `multicast_m_rbs_failed_to_be_setup_mod_list`, `multicast_m_rbs_modified_list`, `multicast_m_rbs_failed_to_be_modified_list`, `multicast_du2_cu_rrc_info` |
| `drbs_to_be_setup_item_ext` | 7 | `dc_based_dupl_cfg`, `dc_based_dupl_activation`, `ul_pdcp_sn_len`, `add_pdcp_dupl_tnl_list`, `rlc_dupl_info`, `sdt_rlc_bearer_cfg` |
| `drbs_to_be_setup_mod_item_ext` | 7 | `dc_based_dupl_cfg`, `dc_based_dupl_activation`, `ul_pdcp_sn_len`, `add_pdcp_dupl_tnl_list`, `rlc_dupl_info`, `cg_sd_tind_setup` |
| `multicast_context_setup_request` | 7 | `gnb_cu_mbs_f1ap_id`, `mbs_session_id`, `mbs_service_area`, `multicast_m_rbs_to_be_setup_list`, `multicast_cu2_du_rrc_info`, `mbs_multicast_session_reception_state` |
| `multicast_distribution_setup_resp` | 7 | `gnb_cu_mbs_f1ap_id`, `gnb_du_mbs_f1ap_id`, `mbs_multicast_f1_u_context_descriptor`, `multicast_f1_u_context_setup_list`, `multicast_f1_u_context_failed_to_be_setup_list`, `multicast_f1_u_context_ref_cu` |
| `pos_meas_result_item_ext` | 7 | `srs_restype`, `lo_s_n_lo_si_nformation`, `mobile_trp_location_info`, `aggr_pos_srs_res_id_list`, `measured_freq_hops`, `meas_based_on_aggr_res` |
| `broadcast_context_setup_resp` | 6 | `gnb_cu_mbs_f1ap_id`, `gnb_du_mbs_f1ap_id`, `broadcast_m_rbs_setup_list`, `broadcast_m_rbs_failed_to_be_setup_list`, `broadcast_area_scope` |
| `cells_to_be_activ_list_item_ext` | 7 | `gnb_cu_sys_info`, `iab_info_iab_donor_cu`, `available_sn_pn_id_list`, `mbs_broadcast_neighbour_cell_list`, `ss_bs_within_the_cell_tobe_activ_list` |
| `f1_setup_request` | 10 | `transport_layer_address_info`, `bap_address`, `extended_gnb_du_name`, `rrc_terminating_iab_donor_gnb_id`, `mobile_iab_mt_user_location_info` |
| `f1_setup_resp` | 9 | `transport_layer_address_info`, `ul_bh_non_up_traffic_map`, `bap_address`, `extended_gnb_cu_name`, `ncgi_to_be_upd_list` |
| `gnb_cu_cfg_upd_ack` | 8 | `gnb_cu_tnl_assoc_setup_list`, `gnb_cu_tnl_assoc_failed_to_setup_list`, `ded_si_delivery_needed_ue_list`, `transport_layer_address_info`, `cells_with_ss_bs_activ_list` |
| `multicast_context_setup_resp` | 6 | `gnb_cu_mbs_f1ap_id`, `gnb_du_mbs_f1ap_id`, `multicast_m_rbs_setup_list`, `multicast_m_rbs_failed_to_be_setup_list`, `multicast_du2_cu_rrc_info` |
| `res_status_request` | 7 | `gnb_cu_meas_id`, `gnb_du_meas_id`, `regist_request`, `cell_to_report_list`, `report_periodicity` |
| `res_status_upd` | 6 | `gnb_cu_meas_id`, `gnb_du_meas_id`, `hardware_load_ind`, `tnl_capacity_ind`, `cell_meas_result_list` |
| `ue_context_mod_confirm` | 12 | `drbs_modified_conf_list`, `sl_drbs_modified_conf_list`, `uu_rlc_ch_modified_list`, `pc5_rlc_ch_modified_list`, `ue_multicast_m_rbs_confirmed_to_be_modified_list` |
| `ue_context_release_cmd` | 13 | `target_cells_to_cancel`, `pos_context_rev_ind`, `cg_sdt_kept_ind`, `ltm_cells_to_be_released_list`, `dl_lbt_fail_info_request` |
| `access_and_mob_ind` | 5 | `ra_report_list`, `rlf_report_info_list`, `successful_ho_report_info_list`, `successful_pscell_change_report_info_list` |
| `cell_traffic_trace` | 6 | `trace_id`, `trace_collection_entity_ip_address`, `privacy_ind`, `trace_collection_entity_uri` |
| `drbs_modified_item_ext` | 5 | `add_pdcp_dupl_tnl_list`, `current_qos_para_set_idx`, `tsc_traffic_characteristics_feedback`, `ecn_markingor_congestion_info_report_status` |
| `gnb_du_cfg_upd_ack` | 8 | `transport_layer_address_info`, `ul_bh_non_up_traffic_map`, `bap_address`, `cells_for_son_list` |
| `gnb_du_res_cfg` | 5 | `activ_cells_to_be_upd_list`, `child_nodes_list`, `neighbour_node_cells_list`, `serving_cells_list` |
| `iab_du_cell_res_cfg_fdd_info_ext` | 6 | `ul_freq_info`, `ul_nr_carrier_list`, `dl_freq_info`, `dl_nr_carrier_list` |
| `iab_tnl_address_request` | 5 | `ia_bv4_addresses_requested`, `iab_ip_v6_request_type`, `iab_tnl_addresses_to_rem_list`, `iab_tnl_addresses_exception` |
| `pdc_meas_initiation_request` | 6 | `ran_ue_pdc_meas_id`, `pdc_report_type`, `pdc_meas_periodicity`, `pdc_meas_quantities` |
| `qos_flow_level_qos_params_ext` | 5 | `ul_pdu_session_aggr_max_bit_rate`, `qos_monitoring_request`, `pdcp_terminating_node_dl_tnl_addr_info`, `pdu_set_qos_params` |

### E1AP (TS 38.463)

1164 IEs, 455 referenced (39%).

Messages in use whose top-level IEs are never referenced (54 messages, largest first):

| Message | IEs | Unreferenced IEs |
|---|---:|---|
| `bearer_context_setup_request` | 23 | `trace_activation`, `npn_context_info`, `management_based_mdt_plmn_list`, `cho_initiation`, `add_ho_info`, `mdt_polluted_meas_ind`, `ue_slice_max_bit_rate_list`, `scg_activation_status`, +2 more |
| `bearer_context_mod_request` | 21 | `mdt_polluted_meas_ind`, `ue_slice_max_bit_rate_list`, `scg_activation_status`, `sdt_continue_rohc`, `management_based_mdt_plmn_mod_list`, `inactivity_info_request`, `mt_sdt_info_request`, `sdt_data_size_thres` |
| `pdu_session_res_to_modify_item_ext` | 9 | `common_network_instance`, `redundant_n_g_ul_up_tnl_info`, `redundant_common_network_instance`, `data_forwardingto_e_utran_info_list`, `security_ind_modify`, `secondary_pdu_session_data_forwarding_info`, `user_plane_fail_ind`, `special_trigger_purpose` |
| `drb_to_modify_item_ng_ran_ext` | 8 | `old_qos_flow_map_ul_endmarkerexpected`, `drb_qos`, `early_forwarding_count_req`, `early_forwarding_count_info`, `daps_request_info`, `early_data_forwarding_ind`, `sd_tind_mod` |
| `gnb_cu_cp_cfg_upd` | 7 | `gnb_cu_cp_tnl_a_to_add_list`, `gnb_cu_cp_tnl_a_to_rem_list`, `gnb_cu_cp_tnl_a_to_upd_list`, `transport_layer_address_info`, `extended_gnb_cu_cp_name` |
| `qos_flow_level_qos_params_ext` | 6 | `qos_monitoring_request`, `mcg_offered_gbr_qos_flow_info`, `qos_monitoring_report_freq`, `qos_monitoring_disabled`, `pdu_set_qos_params` |
| `res_status_request` | 6 | `gnb_cu_cp_meas_id`, `gnb_cu_up_meas_id`, `regist_request`, `report_characteristics`, `report_periodicity` |
| `cell_traffic_trace` | 6 | `trace_id`, `trace_collection_entity_ip_address`, `privacy_ind`, `ur_iaddress` |
| `dl_data_notif` | 6 | `ppi`, `pdu_session_to_notify_list`, `mt_sdt_info`, `sdt_data_size_thres_crossed` |
| `gnb_cu_up_cfg_upd` | 9 | `gnb_cu_up_tnl_a_to_rem_list`, `transport_layer_address_info`, `extended_gnb_cu_up_name`, `gnb_cu_up_mbs_support_info` |
| `pdu_session_res_to_setup_mod_item_ext` | 5 | `common_network_instance`, `redundant_n_g_ul_up_tnl_info`, `redundant_common_network_instance`, `special_trigger_purpose` |
| `res_status_upd` | 5 | `gnb_cu_cp_meas_id`, `gnb_cu_up_meas_id`, `tnl_available_capacity_ind`, `hw_capacity_ind` |
| `bc_bearer_context_mod_confirm` | 4 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id`, `bc_bearer_context_to_modify_confirm` |
| `bc_bearer_context_mod_resp` | 4 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id`, `bc_bearer_context_to_modify_resp` |
| `bc_bearer_context_setup_resp` | 4 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id`, `bc_bearer_context_to_setup_resp` |
| `gnb_cu_cp_cfg_upd_ack` | 5 | `gnb_cu_cp_tnl_a_setup_list`, `gnb_cu_cp_tnl_a_failed_to_setup_list`, `transport_layer_address_info` |
| `gnb_cu_up_e1_setup_request` | 9 | `transport_layer_address_info`, `extended_gnb_cu_up_name`, `gnb_cu_up_mbs_support_info` |
| `mc_bearer_context_mod_confirm` | 4 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id`, `mc_bearer_context_to_modify_confirm` |
| `mc_bearer_context_mod_fail` | 5 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id`, `mbs_multicast_f1_u_context_descriptor` |
| `mc_bearer_context_mod_resp` | 4 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id`, `mc_bearer_context_to_modify_resp` |
| `mc_bearer_context_setup_resp` | 4 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id`, `mc_bearer_context_to_setup_resp` |
| `bc_bearer_context_mod_fail` | 4 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id` |
| `bc_bearer_context_release_cmd` | 3 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id` |
| `bc_bearer_context_release_complete` | 3 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id` |
| `bc_bearer_context_release_request` | 3 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id` |
| `bc_bearer_context_setup_fail` | 4 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id` |
| `error_ind` | 7 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id` |
| `gnb_cu_cp_e1_setup_request` | 4 | `transport_layer_address_info`, `extended_gnb_cu_cp_name` |
| `gnb_cu_cp_e1_setup_resp` | 9 | `transport_layer_address_info`, `extended_gnb_cu_up_name` |
| `gnb_cu_up_e1_setup_resp` | 5 | `transport_layer_address_info`, `extended_gnb_cu_cp_name` |
| `mc_bearer_context_release_cmd` | 3 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id` |
| `mc_bearer_context_release_complete` | 3 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id` |
| `mc_bearer_context_release_request` | 3 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id` |
| `mc_bearer_context_setup_fail` | 4 | `gnb_cu_cp_mbs_e1ap_id`, `gnb_cu_up_mbs_e1ap_id` |
| `res_status_fail` | 5 | `gnb_cu_cp_meas_id`, `gnb_cu_up_meas_id` |
| `res_status_resp` | 4 | `gnb_cu_cp_meas_id`, `gnb_cu_up_meas_id` |
| `bearer_context_mod_confirm` | 4 | `sys_bearer_context_mod_confirm` |
| `bearer_context_mod_resp` | 5 | `ue_inactivity_info` |
| `bearer_context_release_complete` | 4 | `retainability_meass_info` |
| `bearer_context_release_request` | 4 | `drb_status_list` |

### XnAP (TS 38.423)

2591 IEs, 557 referenced (21%).

Messages in use whose top-level IEs are never referenced (47 messages, largest first):

| Message | IEs | Unreferenced IEs |
|---|---:|---|
| `sn_ode_addition_request` | 42 | `m_ng_ran_node_ue_xnap_id`, `s_ng_ra_nnode_security_key`, `s_ng_ran_node_ue_ambr`, `sel_plmn`, `mob_restrict_list`, `idx_to_rat_frequ_sel_prio`, `pdu_session_to_be_added_add_req`, `mn_to_sn_container`, +31 more |
| `sn_ode_mod_request` | 35 | `m_ng_ran_node_ue_xnap_id`, `s_ng_ran_node_ue_xnap_id`, `pdcp_change_ind`, `sel_plmn`, `mob_restrict_list`, `scg_cfg_query`, `ue_context_info_sn_mod_request`, `mn_to_sn_container`, +25 more |
| `ho_request` | 33 | `trace_activation`, `masked_imeisv`, `ue_context_ref_at_sn_ho_request`, `nr_v2x_services_authorized`, `ltev2x_services_authorized`, `pc5_qos_params`, `mob_info`, `ue_history_info_from_the_ue`, +18 more |
| `sn_ode_mod_required` | 23 | `m_ng_ran_node_ue_xnap_id`, `s_ng_ran_node_ue_xnap_id`, `pdcp_change_ind`, `pdu_session_to_be_modified_sn_mod_required`, `pdu_session_to_be_released_sn_mod_required`, `sn_to_mn_container`, `spare_drb_ids`, `required_nof_drb_ids`, +14 more |
| `retrieve_ue_context_resp` | 26 | `trace_activation`, `masked_imeisv`, `crit_diagnostics`, `nr_v2x_services_authorized`, `ltev2x_services_authorized`, `pc5_qos_params`, `ue_history_info_from_the_ue`, `mdt_plmn_list`, +12 more |
| `ran_paging` | 17 | `ue_ran_paging_id`, `paging_drx`, `ran_paging_area`, `paging_prio`, `assist_data_for_ran_paging`, `ue_radio_cap_for_paging`, `extended_ue_id_idx_value`, `eutra_paginge_drx_info`, +8 more |
| `ngran_node_cfg_upd` | 14 | `tnl_a_to_add_list`, `tnl_a_to_rem_list`, `tnl_a_to_upd_list`, `amf_region_info_to_add`, `amf_region_info_to_delete`, `interface_instance_ind`, `tnl_cfg_info`, `coverage_mod_list`, +3 more |
| `sn_ode_change_required` | 11 | `m_ng_ran_node_ue_xnap_id`, `s_ng_ran_node_ue_xnap_id`, `target_s_ng_ran_node_id`, `pdu_session_sn_change_required_list`, `sn_to_mn_container`, `scg_ue_history_info`, `sn_mob_info`, `source_pscell_id`, +2 more |
| `xn_setup_resp` | 14 | `list_of_served_cells_e_utra`, `crit_diagnostics`, `interface_instance_ind`, `tnl_cfg_info`, `partial_list_ind_nr`, `cell_and_capacity_assist_info_nr`, `partial_list_ind_eutra`, `cell_and_capacity_assist_info_eutra`, +2 more |
| `xn_setup_request` | 13 | `list_of_served_cells_e_utra`, `interface_instance_ind`, `tnl_cfg_info`, `partial_list_ind_nr`, `cell_and_capacity_assist_info_nr`, `partial_list_ind_eutra`, `cell_and_capacity_assist_info_eutra`, `local_ng_ran_node_id`, +1 more |
| `ngran_node_cfg_upd_ack` | 9 | `tnl_a_setup_list`, `tnl_a_failed_to_setup_list`, `crit_diagnostics`, `interface_instance_ind`, `tnl_cfg_info`, `local_ng_ran_node_id`, `neighbour_ng_ran_node_list`, `local_ng_ran_node_id_removal` |
| `ho_request_ack` | 13 | `ue_context_kept_ind`, `crit_diagnostics`, `drbs_transferred_to_mn`, `daps_resp_info_list`, `mbs_session_info_resp_list`, `rrc_cfg_ind`, `pdu_setbased_handling_ind` |
| `xn_u_address_ind` | 9 | `xn_u_address_infoper_pdu_session_list`, `cho_mrdc_ind`, `cho_mrdc_early_data_forwarding`, `cp_c_data_forwarding_ind`, `mbs_data_forwarding_ind`, `mbs_session_info_resp_list`, `pdu_setbased_handling_ind` |
| `sn_ode_release_request` | 7 | `m_ng_ran_node_ue_xnap_id`, `s_ng_ran_node_ue_xnap_id`, `pdu_session_to_be_released_rel_req`, `ue_context_kept_ind`, `mn_to_sn_container`, `drbs_transferred_to_mn` |
| `sn_ode_release_required` | 7 | `m_ng_ran_node_ue_xnap_id`, `s_ng_ran_node_ue_xnap_id`, `pdu_session_to_be_released_list_rel_rqd`, `sn_to_mn_container`, `scg_ue_history_info`, `pdu_sessions_list_to_be_released_up_error` |
| `mob_change_fail` | 6 | `ng_ran_node1_cell_id`, `ng_ran_node2_cell_id`, `mob_params_mod_range`, `crit_diagnostics`, `ng_ran_node2_ssb_offsets_mod_range` |
| `mob_change_request` | 6 | `ng_ran_node1_cell_id`, `ng_ran_node2_cell_id`, `ng_ran_node1_mob_params`, `ng_ran_node2_proposed_mob_params`, `ssb_offsets_list` |
| `pdu_session_res_mod_info_sn_terminated_ext` | 6 | `pdu_session_common_network_instance`, `default_drb_allowed`, `non_gbr_res_offered`, `redundant_ul_ng_u_tnl_at_up_f`, `redundant_common_network_instance` |
| `sn_ode_mod_refuse` | 5 | `m_ng_ran_node_ue_xnap_id`, `s_ng_ran_node_ue_xnap_id`, `mn_to_sn_container`, `crit_diagnostics` |
| `cell_activation_fail` | 4 | `activation_id_for_cell_activation`, `crit_diagnostics`, `interface_instance_ind` |
| `cp_c_cancel` | 4 | `m_ng_ran_node_ue_xnap_id`, `s_ng_ran_node_ue_xnap_id`, `target_s_ng_ran_node_id` |
| `data_collection_fail` | 4 | `ngran_node1_meas_id`, `ngran_node2_meas_id`, `crit_diagnostics` |
| `iab_transport_migration_management_reject` | 4 | `f1_terminating_iab_donor_ue_xnap_id`, `non_f1_terminating_iab_donor_ue_xnap_id`, `crit_diagnostics` |
| `partial_ue_context_transfer_ack` | 5 | `sdt_data_forwarding_drb_list`, `crit_diagnostics`, `srs_cfg` |
| `res_status_fail` | 4 | `ngran_node1_meas_id`, `ngran_node2_meas_id`, `crit_diagnostics` |
| `retrieve_ue_context_fail` | 5 | `oldto_new_ng_ran_node_resume_container`, `crit_diagnostics`, `semipersistent_positioning_info` |
| `sn_ode_addition_request_reject` | 5 | `m_ng_ran_node_ue_xnap_id`, `s_ng_ran_node_ue_xnap_id`, `crit_diagnostics` |
| `sn_ode_change_refuse` | 4 | `m_ng_ran_node_ue_xnap_id`, `s_ng_ran_node_ue_xnap_id`, `crit_diagnostics` |
| `sn_ode_mod_request_reject` | 4 | `m_ng_ran_node_ue_xnap_id`, `s_ng_ran_node_ue_xnap_id`, `crit_diagnostics` |
| `sn_ode_release_reject` | 4 | `m_ng_ran_node_ue_xnap_id`, `s_ng_ran_node_ue_xnap_id`, `crit_diagnostics` |
| `xn_setup_fail` | 5 | `crit_diagnostics`, `interface_instance_ind`, `msg_oversize_notif` |
| `error_ind` | 5 | `crit_diagnostics`, `interface_instance_ind` |
| `ngran_node_cfg_upd_fail` | 4 | `crit_diagnostics`, `interface_instance_ind` |
| `partial_ue_context_transfer` | 4 | `sdt_partial_ue_context_info`, `pos_partial_ue_context_info` |
| `pdu_sessions_to_be_modified_sn_mod_request_item_ext` | 3 | `pdu_session_expected_ue_activity_behaviour`, `user_plane_fail_ind` |
| `reset_request` | 3 | `reset_request_type_info`, `interface_instance_ind` |
| `retrieve_ue_context_confirm` | 4 | `ue_context_kept_ind`, `sdt_termination_request` |
| `retrieve_ue_context_request` | 7 | `sdt_support_request`, `srs_positioning_cfg_or_activation_request` |
| `sn_status_transfer` | 5 | `cho_cfg`, `mob_info` |
| `xn_removal_fail` | 3 | `crit_diagnostics`, `interface_instance_ind` |

### NRPPa (TS 38.455)

636 IEs, 364 referenced (57%).

Messages in use whose top-level IEs are never referenced (24 messages, largest first):

| Message | IEs | Unreferenced IEs |
|---|---:|---|
| `positioning_info_resp` | 8 | `crit_diagnostics`, `ue_tx_teg_assoc_list`, `new_nr_cgi`, `pos_validity_area_cell_list`, `srs_precfg_list`, `remote_ue_ind` |
| `e_c_id_meas_initiation_resp` | 7 | `crit_diagnostics`, `cell_portion_id`, `other_rat_meas_result`, `wlan_meas_result` |
| `positioning_info_upd` | 6 | `ue_tx_teg_assoc_list`, `srs_tx_status`, `new_cell_id`, `remote_ue_status` |
| `requested_srs_tx_characteristics_ext` | 5 | `bw_aggregation_request_ind`, `pos_validity_area_cell_list`, `validity_area_specific_srs_info`, `validity_area_specific_srs_info_extended` |
| `positioning_info_request` | 7 | `time_win_info_srs_list`, `requested_srs_precfg_characteristics_list`, `remote_ue_ind_request` |
| `e_c_id_meas_initiation_request` | 7 | `other_rat_meas_quantities`, `wlan_meas_quantities` |
| `e_c_id_meas_result_ext` | 3 | `mobile_access_point_location`, `measured_results_associated_info_list` |
| `e_c_id_meas_initiation_fail` | 3 | `crit_diagnostics` |
| `e_c_id_meas_report` | 4 | `cell_portion_id` |
| `error_ind` | 2 | `crit_diagnostics` |
| `meas_fail` | 3 | `crit_diagnostics` |
| `meas_precfg_refuse` | 2 | `crit_diagnostics` |
| `meas_report` | 3 | `trp_meas_report_list` |
| `meas_request` | 16 | `time_win_info_meas_list` |
| `meas_resp` | 4 | `crit_diagnostics` |
| `meas_upd` | 6 | `trp_meas_upd_list` |
| `otdoa_info_fail` | 2 | `crit_diagnostics` |
| `positioning_activation_fail` | 2 | `crit_diagnostics` |
| `positioning_activation_resp` | 3 | `crit_diagnostics` |
| `positioning_info_fail` | 2 | `crit_diagnostics` |
| `prs_cfg_fail` | 2 | `crit_diagnostics` |
| `semipersistent_srs_ext` | 3 | `pos_srs_res_set_aggregation_list` |
| `trp_info_fail` | 2 | `crit_diagnostics` |
| `trp_info_resp` | 2 | `crit_diagnostics` |

