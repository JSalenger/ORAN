"""Programming programmable SIM cards (sysmocom) with pySim and adding the same subscriber to Open5GS."""

import re

from .config import Sim

# Card types that pySim-prog.py knows for the sysmocom cards.
CARD_TYPES = ("sysmoUSIM-SJS1", "sysmoISIM-SJA2", "sysmoISIM-SJA5")
PYSIM_NAMES = ("pySim-prog.py", "pySim-prog")
ADM_ENV = "SIM_ADM1"


def find_pysim(host) -> str | None:
    for name in PYSIM_NAMES:
        if host.which(name):
            return name
    return None


def build_pysim_command(tool: str, sim: Sim, plmn: str, reader: int, card_type: str, adm: str,
                        mask_adm: bool = False) -> list[str]:
    """The pySim-prog.py command line that writes this subscriber to the card in the given PC/SC reader."""
    cmd = [tool, "-p", str(reader), "-t", card_type, "-x", plmn[:3], "-y", plmn[3:], "-i", sim.imsi,
           "-k", sim.key, "-o", sim.opc, "-a", "********" if mask_adm else adm]
    if sim.iccid:
        cmd += ["-s", sim.iccid]
    return cmd


def check_adm(adm: str | None) -> str | None:
    """Returns a plain-language problem with the ADM1 PIN, or None when it looks usable."""
    if not adm:
        return (f"the ADM1 PIN of the card is needed. Export it as {ADM_ENV} (it is printed on the card pack), "
                "for example: export SIM_ADM1=12345678. It is deliberately not read from homelab.toml.")
    if not re.fullmatch(r"\d{8}", adm):
        return f"{ADM_ENV} must be the 8 digit ADM1 PIN of the card."
    return None
