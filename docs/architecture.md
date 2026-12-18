# Architecture

```
            NG-C (NGAP)        NG-U (GTP-U)
 5G Core <-------------- CU-CP     CU-UP ---------> UPF
                           |  E1AP   |
                           +---------+
                     F1-C  |         |  F1-U
                           +----DU---+
                                |  O-RAN 7.2x fronthaul (eCPRI)
                                RU
```

| Component | Protocols | Planned library |
|-----------|-----------|-----------------|
| CU-CP | RRC, PDCP-C, NGAP, F1AP, E1AP | `lib/rrc`, `lib/ngap`, `lib/f1ap`, `lib/e1ap` |
| CU-UP | SDAP, PDCP-U, GTP-U | `lib/sdap`, `lib/pdcp`, `lib/gtpu` |
| DU | RLC, MAC, scheduler, High-PHY, F1AP | `lib/rlc`, `lib/mac`, `lib/phy` |
| Fronthaul | O-RAN WG4 CUS-plane | `lib/ofh` |

This page will grow as components land.
