# spec_coverage

Answers one question for a 5G RAN source tree such as [OCUDU](https://gitlab.com/ocudu/ocudu): **which parts of the 3GPP
spec does the code actually touch?** It is the "what features am I missing" half of ORAN's public diagnostics.

Python 3.10+, standard library only. No build step.

```sh
cd tools/spec_coverage
python3 -m spec_coverage scan /path/to/ocudu \
    --json out/coverage.json --report out/coverage.md
```

Useful options: `--only rrc --only ngap` to restrict protocols, `--no-ie` for a small JSON without field-level data,
`--field-depth N` for how deep RRC structs are walked, `--fail-under PCT` as a CI gate on core RRC/NGAP/F1AP message
coverage, `--seed ''` to skip the cross-check.

## What is measured

| Area | Spec | Item list comes from | "Used" evidence |
|---|---|---|---|
| RRC messages and SIBs | TS 38.331 | choice members of the generated `rrc_nr` ASN.1 headers | the struct type, `set_<name>` or `types::<name>` in hand-written code that includes the RRC ASN.1 |
| NGAP/F1AP/E1AP/XnAP/NRPPa IEs | TS 38.413 / 38.473 / ... | every `*_ies_container` struct (one per message or `*_transfer` blob), nested items walked to depth 3 | the IE name in a production file that also names the message. A name found only elsewhere in the protocol counts but is marked `weak` in the JSON note |
| RRC IEs (fields) | TS 38.331 | data members of selected structs (SIB1, MIB, cell group config, ...), walked to `--field-depth` | the field name in code that includes the RRC ASN.1 |
| NGAP, F1AP, E1AP, XnAP, NRPPa | TS 38.413 / 38.473 / 38.463 / 38.423 / 38.455 | initiating, successful and unsuccessful outcome members | same as RRC messages |
| MAC control elements | TS 38.321 | `catalog/mac.json` (hand-curated LCID tables) | qualified enumerators such as `lcid_dl_sch_t::TA_CMD` or name patterns in MAC/scheduler code |
| NAS 5GMM/5GSM | TS 24.501 | `catalog/nas.json` | identifiers with an explicit `nas_`/`5gmm_`/`5gsm_` marker. A gNB forwards NAS opaquely, so these default to `out_of_scope` |

Statuses: `implemented`, `test_only`, `packed_unused` (codec exists, nothing uses it), `missing` (not even a definition),
`out_of_scope`.

## Diffing two scans

```sh
python3 -m spec_coverage diff old.json new.json --report diff.md [--json diff.json] [--fail-on-regression]
```

Lists items whose status improved or regressed, items added or removed by a spec/codec update, and per-area count changes.
`--fail-on-regression` exits 1 if anything got worse, which is useful as a CI gate between two commits.

## Limits you should know about

- IE status says an IE name is referenced, not whether OCUDU fills it (encodes) or reads it (decodes). Check the call site.

- It is a **name-based text heuristic**. It finds where to look; it cannot tell whether a code path is reachable, correct
  or interoperable. Only bench tests prove that.
- The ASN.1 codec is taken as the spec's list, so a feature the codec lacks entirely (a newer release) shows nowhere.
  `missing` therefore only occurs for catalogs (MAC, NAS). Extend `catalog/*.json` to widen it.
- Field-name matches can be false positives for common names. Read "implemented" IE counts as an upper bound and the
  "unreferenced" lists as reliable.
- `catalog/mac.json` has the Rel-15 table plus RedCap entries; Rel-16/17 eLCID control elements still need adding.

## Seed cross-check

`catalog/seed_ocudu_phone_attach.json` records the findings of the manual source read behind
`phone-attach-and-data-vs-ocudu.md`. Every scan re-checks them and prints agree / disagree, so the hand-written spec
cannot silently go stale. Add your own findings in the same format (`seed_status`: implemented | missing | partial | unknown,
`scan_ids`: ids from the JSON).

## Output

`coverage.json` has `source` (commit scanned), `summary`, `items[]` (id, protocol, spec, name, kind, status, group,
symbol, src_files, test_files, examples, note) and `seed_cross_check[]`. Item ids are stable
(`rrc.sib.sib9`, `ngap.init.ho_cancel`, `rrc.ie.sib1.uac_barr_info`, `mac.dl.ta_cmd`), so two JSON files can be diffed to
track progress over time.

## Tests

```sh
cd tools/spec_coverage && python3 -m unittest discover -s tests -v
```
