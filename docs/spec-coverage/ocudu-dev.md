# 5G spec coverage report

Scanned: `HEAD` @ `d2d42df4aa` (2026-12-18) - sdap: make sure end marker without QFI is propagated to all DRBs  
Files read: 4492 production, 1183 test.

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
| RRC (NR) (TS 38.331) - ie | 4122 | 1303 | 110 | 2709 | 0 | 0 | 32% |
| RRC (NR) (TS 38.331) - message | 40 | 28 | 0 | 12 | 0 | 0 | 70% |
| RRC (NR) (TS 38.331) - sib | 25 | 9 | 0 | 16 | 0 | 0 | 36% |
| NGAP (TS 38.413) - message | 131 | 60 | 5 | 66 | 0 | 0 | 46% |
| F1AP (TS 38.473) - message | 158 | 58 | 1 | 99 | 0 | 0 | 37% |
| E1AP (TS 38.463) - message | 72 | 22 | 0 | 50 | 0 | 0 | 31% |
| XnAP (TS 38.423) - message | 89 | 17 | 1 | 71 | 0 | 0 | 19% |
| NRPPa (TS 38.455) - message | 39 | 16 | 2 | 21 | 0 | 0 | 41% |
| MAC control elements (TS 38.321) - mac_ce | 48 | 18 | 5 | 1 | 24 | 0 | 38% |
| NAS 5GMM/5GSM (TS 24.501) - nas_message | 44 | 0 | 0 | 0 | 0 | 44 | - |

## Cross-check against the hand-written gap spec

43 agree, 0 disagree, 1 inconclusive, 3 not scannable.

| Need | Recorded | Scanner | Verdict |
|---|---|---|---|
| MIB fields | implemented | implemented | agree |
| SIB1 message (BCCH-DL-SCH SIB1) | implemented | implemented | agree |
| SIB1 uac-BarringInfo (access control) | missing | packed_unused | agree |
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
| SIB10 (HRNN) | missing | packed_unused | agree |
| SIB11 (logged MDT) | missing | packed_unused | agree |
| SIB12 (sidelink) | missing | packed_unused | agree |
| SIB13 (V2X) | missing | packed_unused | agree |
| SIB14 (V2X) | missing | packed_unused | agree |
| SIB15 (disaster roaming) | missing | packed_unused | agree |
| SIB16 (slice reselection) | implemented | implemented | agree |
| SIB17 (TRS) | missing | packed_unused | agree |
| SIB18 (GIN for SNPN) | missing | packed_unused | agree |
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
- 📦 `SIB` **sib10_v1610**
- 📦 `SIB` **sib11_v1610**
- 📦 `SIB` **sib12_v1610**
- 📦 `SIB` **sib13_v1610**
- 📦 `SIB` **sib14_v1610**
- 📦 `SIB` **sib15_v1700**
- 📦 `SIB` **sib17_v1700**
- 📦 `SIB` **sib18_v1700**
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
- 📦 `initiating message` **pdu_session_res_notify**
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
- 📦 `initiating message` **bearer_context_mod_required**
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
- 📦 `successful outcome` **bearer_context_mod_confirm**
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
- ❌ `UL-SCH` **Multiple Entry PHR (4 octet Ci)** (LCID 54.)
- ❌ `UL-SCH` **Multiple Entry PHR (1 octet Ci)** (LCID 56.)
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

## IE-level coverage (RRC fields)

Walks the fields of selected RRC structs and checks whether any production code that includes the RRC ASN.1 mentions the field name. Common names can give false positives, so treat 'implemented' as an upper bound and the unreferenced list as reliable.

| Struct | Fields | Referenced | Unreferenced | Referenced % |
|---|---:|---:|---:|---:|
| `bwp_ul_ded_s` | 882 | 336 | 546 | 38% |
| `ue_nr_cap_s` | 758 | 168 | 590 | 22% |
| `serving_cell_cfg_s` | 441 | 127 | 314 | 29% |
| `cell_group_cfg_s` | 260 | 63 | 197 | 24% |
| `bwp_dl_ded_s` | 247 | 74 | 173 | 30% |
| `sp_cell_cfg_s` | 243 | 79 | 164 | 33% |
| `pusch_cfg_s` | 161 | 49 | 112 | 30% |
| `pdsch_cfg_s` | 127 | 42 | 85 | 33% |
| `serving_cell_cfg_common_s` | 121 | 66 | 55 | 55% |
| `serving_cell_cfg_common_sib_s` | 114 | 68 | 46 | 60% |
| `pucch_cfg_s` | 87 | 34 | 53 | 39% |
| `sib1_s` | 84 | 46 | 38 | 55% |
| `phys_cell_group_cfg_s` | 71 | 3 | 68 | 4% |
| `mac_cell_group_cfg_s` | 65 | 27 | 38 | 42% |
| `radio_bearer_cfg_s` | 59 | 25 | 34 | 42% |
| `rrc_recfg_ies_s` | 58 | 31 | 27 | 53% |
| `meas_cfg_s` | 50 | 30 | 20 | 60% |
| `sib2_s` | 49 | 25 | 24 | 51% |
| `pdcch_cfg_s` | 34 | 9 | 25 | 26% |
| `rrc_setup_ies_s` | 31 | 18 | 13 | 58% |
| `csi_meas_cfg_s` | 29 | 19 | 10 | 66% |
| `rrc_release_ies_s` | 27 | 9 | 18 | 33% |
| `pdcp_cfg_s` | 27 | 13 | 14 | 48% |
| `srs_cfg_s` | 14 | 5 | 9 | 36% |
| `rrc_recfg_v1530_ies_s` | 12 | 12 | 0 | 100% |
| `sib5_s` | 10 | 2 | 8 | 20% |
| `sib3_s` | 9 | 2 | 7 | 22% |
| `mib_s` | 8 | 7 | 1 | 88% |
| `sib4_s` | 8 | 1 | 7 | 12% |
| `sib8_s` | 8 | 6 | 2 | 75% |
| `sib9_s` | 8 | 0 | 8 | 0% |
| `sib7_s` | 7 | 6 | 1 | 86% |
| `sdap_cfg_s` | 6 | 6 | 0 | 100% |
| `sib6_s` | 4 | 3 | 1 | 75% |
| `rrc_reest_ies_s` | 3 | 2 | 1 | 67% |

<details><summary>Unreferenced fields of <code>sib1_s</code> (38)</summary>

- `sib1.use_full_resume_id_present`
- `sib1.cell_sel_info.q_rx_lev_min_offset`
- `sib1.cell_sel_info.q_rx_lev_min_sul`
- `sib1.cell_sel_info.q_qual_min_offset`
- `sib1.cell_access_related_info.cell_reserved_for_other_use_present`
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
- `sib1.uac_barr_info`
- `sib1.uac_barr_info.uac_barr_for_common`
- `sib1.uac_barr_info.uac_barr_per_plmn_list`
- `sib1.uac_barr_info.uac_barr_info_set_list`
- `sib1.uac_barr_info.uac_access_category1_sel_assist_info`
- `sib1.late_non_crit_ext`

</details>

<details><summary>Unreferenced fields of <code>mib_s</code> (1)</summary>

- `mib.sys_frame_num`

</details>

