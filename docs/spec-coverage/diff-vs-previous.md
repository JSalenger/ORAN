# 5G spec coverage diff

From `HEAD` @ `d2d42df4aa` (2026-12-18) to `claude/project-thread-gjqc2b` @ `d9877af84f` (2026-12-18).

11 improved, 0 regressed, 0 otherwise changed, 14052 added, 0 removed.

| Area | implemented (old to new) | test_only (old to new) | packed_unused (old to new) | missing (old to new) |
|---|---:|---:|---:|---:|
| e1ap/ie | 0 to 420 | 0 to 35 | 0 to 709 | 0 |
| e1ap/message | 22 to 23 | 0 to 1 | 50 to 48 | 0 |
| f1ap/ie | 0 to 1196 | 0 to 55 | 0 to 1566 | 0 |
| f1ap/message | 58 | 1 | 99 | 0 |
| mac/mac_ce | 18 to 20 | 5 | 1 | 24 to 22 |
| nas/nas_message | 0 | 0 | 0 | 0 |
| ngap/ie | 0 to 1041 | 0 to 98 | 0 to 1363 | 0 |
| ngap/message | 60 | 5 to 6 | 66 to 65 | 0 |
| nrppa/ie | 0 to 333 | 0 to 31 | 0 to 272 | 0 |
| nrppa/message | 16 | 2 | 21 | 0 |
| rrc/ie | 0 to 1417 | 0 to 110 | 0 to 2815 | 0 |
| rrc/message | 28 | 0 | 12 | 0 |
| rrc/sib | 9 to 15 | 0 | 16 to 10 | 0 |
| xnap/ie | 0 to 500 | 0 to 57 | 0 to 2034 | 0 |
| xnap/message | 17 | 1 | 71 | 0 |

## Improved (11)

- `e1ap.init.bearer_context_mod_required`: packed_unused -> implemented
- `e1ap.successful.bearer_context_mod_confirm`: packed_unused -> test_only
- `mac.ul.me_phr_1`: missing -> implemented
- `mac.ul.me_phr_4`: missing -> implemented
- `ngap.init.pdu_session_res_notify`: packed_unused -> test_only
- `rrc.sib.sib10_v1610`: packed_unused -> implemented
- `rrc.sib.sib11_v1610`: packed_unused -> implemented
- `rrc.sib.sib12_v1610`: packed_unused -> implemented
- `rrc.sib.sib15_v1700`: packed_unused -> implemented
- `rrc.sib.sib17_v1700`: packed_unused -> implemented
- `rrc.sib.sib18_v1700`: packed_unused -> implemented

## Added items (14052)

- `e1ap.ie.alt_qos_para_set_item_ext.max_data_burst_volume` (implemented)
- `e1ap.ie.bc_bearer_context_mod_confirm.bc_bearer_context_to_modify_confirm` (packed_unused)
- `e1ap.ie.bc_bearer_context_mod_confirm.crit_diagnostics` (implemented)
- `e1ap.ie.bc_bearer_context_mod_confirm.crit_diagnostics.ies_crit_diagnostics` (packed_unused)
- `e1ap.ie.bc_bearer_context_mod_confirm.crit_diagnostics.ies_crit_diagnostics.ie_crit` (packed_unused)
- `e1ap.ie.bc_bearer_context_mod_confirm.crit_diagnostics.ies_crit_diagnostics.ie_id` (packed_unused)
- `e1ap.ie.bc_bearer_context_mod_confirm.crit_diagnostics.ies_crit_diagnostics.type_of_error` (packed_unused)
- `e1ap.ie.bc_bearer_context_mod_confirm.crit_diagnostics.proc_code` (test_only)
- `e1ap.ie.bc_bearer_context_mod_confirm.crit_diagnostics.proc_crit` (packed_unused)
- `e1ap.ie.bc_bearer_context_mod_confirm.crit_diagnostics.transaction_id` (implemented)
- `e1ap.ie.bc_bearer_context_mod_confirm.crit_diagnostics.trigger_msg` (packed_unused)
- `e1ap.ie.bc_bearer_context_mod_confirm.gnb_cu_cp_mbs_e1ap_id` (packed_unused)
- `e1ap.ie.bc_bearer_context_mod_confirm.gnb_cu_up_mbs_e1ap_id` (packed_unused)
- `e1ap.ie.bc_bearer_context_mod_fail.cause` (implemented)
- `e1ap.ie.bc_bearer_context_mod_fail.crit_diagnostics` (implemented)
- `e1ap.ie.bc_bearer_context_mod_fail.crit_diagnostics.ies_crit_diagnostics` (packed_unused)
- `e1ap.ie.bc_bearer_context_mod_fail.crit_diagnostics.ies_crit_diagnostics.ie_crit` (packed_unused)
- `e1ap.ie.bc_bearer_context_mod_fail.crit_diagnostics.ies_crit_diagnostics.ie_id` (packed_unused)
- `e1ap.ie.bc_bearer_context_mod_fail.crit_diagnostics.ies_crit_diagnostics.type_of_error` (packed_unused)
- `e1ap.ie.bc_bearer_context_mod_fail.crit_diagnostics.proc_code` (test_only)
- `e1ap.ie.bc_bearer_context_mod_fail.crit_diagnostics.proc_crit` (packed_unused)
- `e1ap.ie.bc_bearer_context_mod_fail.crit_diagnostics.transaction_id` (implemented)
- `e1ap.ie.bc_bearer_context_mod_fail.crit_diagnostics.trigger_msg` (packed_unused)
- `e1ap.ie.bc_bearer_context_mod_fail.gnb_cu_cp_mbs_e1ap_id` (packed_unused)
- `e1ap.ie.bc_bearer_context_mod_fail.gnb_cu_up_mbs_e1ap_id` (packed_unused)
- ... 14027 more

