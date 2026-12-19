"""NR band table, NR-ARFCN maths and regulatory hints (FR1 only)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Band:
    name: str
    dl_low_mhz: float
    dl_high_mhz: float
    duplex: str  # "FDD" or "TDD"
    scs_khz: int  # default sub-carrier spacing for this tool
    default_arfcn: int | None = None


BANDS = {
    1: Band("n1", 2110, 2170, "FDD", 15),
    3: Band("n3", 1805, 1880, "FDD", 15, 368500),
    7: Band("n7", 2620, 2690, "FDD", 15),
    8: Band("n8", 925, 960, "FDD", 15),
    20: Band("n20", 791, 821, "FDD", 15),
    28: Band("n28", 758, 803, "FDD", 15),
    38: Band("n38", 2570, 2620, "TDD", 30),
    40: Band("n40", 2300, 2400, "TDD", 30),
    41: Band("n41", 2496, 2690, "TDD", 30),
    48: Band("n48", 3550, 3700, "TDD", 30),
    77: Band("n77", 3300, 4200, "TDD", 30),
    78: Band("n78", 3300, 3800, "TDD", 30, 632628),
}

# Bandwidths (MHz) that the first-use path supports; the B210 streams 20 MHz comfortably.
SUPPORTED_BW_MHZ = (5, 10, 15, 20)

# Sample rate (MHz) per channel bandwidth. 23.04 MS/s is what OCUDU's B200/B210 examples use for 20 MHz.
SRATE_MHZ = {5: 7.68, 10: 15.36, 15: 23.04, 20: 23.04}


# Transmission bandwidth in PRBs, TS 38.101-1 table 5.3.2-1, FR1.
NRB = {
    15: {5: 25, 10: 52, 15: 79, 20: 106},
    30: {5: 11, 10: 24, 15: 38, 20: 51},
}


def nof_prb(bandwidth_mhz: int, scs_khz: int) -> int:
    return NRB[scs_khz][bandwidth_mhz]


def arfcn_to_mhz(arfcn: int) -> float:
    """NR-ARFCN to frequency in MHz (TS 38.104 table 5.4.2.1-1), up to 24.25 GHz."""
    if arfcn < 0:
        raise ValueError("ARFCN must be >= 0")
    if arfcn < 600000:
        return 0.005 * arfcn
    if arfcn < 2016667:
        return 3000 + 0.015 * (arfcn - 600000)
    raise ValueError("ARFCN above FR1 is not supported")


def mhz_to_arfcn(mhz: float) -> int:
    if mhz < 3000:
        return round(mhz / 0.005)
    return 600000 + round((mhz - 3000) / 0.015)


# Regulatory starting points. These are hints only, never legal advice: the tool always asks the
# user to confirm they hold authorisation, and it never reports a band as "legal".
REGIMES = {
    "US": {
        "name": "United States (FCC)",
        "hints": {
            48: "CBRS: needs a CBSD registered with a SAS, or an experimental licence (FCC Part 5).",
        },
        "default": "Other bands need a licence or an FCC experimental licence. Unlicensed use is not allowed.",
    },
    "DE": {
        "name": "Germany (BNetzA)",
        "hints": {
            78: "3.7-3.8 GHz local/campus spectrum needs an assignment from BNetzA.",
        },
        "default": "Other bands are held by operators. Apply to BNetzA for an assignment.",
    },
    "GB": {
        "name": "United Kingdom (Ofcom)",
        "hints": {
            77: "Shared Access licences cover some 3.8-4.2 GHz spectrum; an Ofcom licence is required.",
        },
        "default": "Other bands are held by operators. Apply to Ofcom (Shared Access or Innovation and Trial licence).",
    },
}

GENERIC_REGIME = {
    "name": "your country",
    "hints": {},
    "default": "Transmitting cellular signals needs a licence from your national regulator almost everywhere.",
}


def regime_for(country: str) -> dict:
    return REGIMES.get(country.upper(), GENERIC_REGIME)
