"""homelab.toml loading, defaults and validation."""

import ipaddress
import re
import tomllib
from dataclasses import dataclass, field

from .bands import BANDS, SUPPORTED_BW_MHZ
from .devices import DEVICES

HEX32 = re.compile(r"^[0-9a-fA-F]{32}$")


@dataclass
class Sim:
    imsi: str
    key: str
    opc: str
    apn: str = "internet"
    iccid: str = ""


@dataclass
class Config:
    country: str = ""
    authorised: bool = False
    plmn: str = "00101"
    tac: int = 7
    band: int = 3
    dl_arfcn: int | None = None
    bandwidth_mhz: int = 20
    pci: int = 1
    tx_gain: float = 70
    rx_gain: float = 40
    clock: str = "internal"  # internal | external | gpsdo
    device: str = "b210"  # b210 | limesdr | bladerf | soapy
    soapy_driver: str = ""  # SoapySDR driver key, defaults to the preset of the device
    soapy_args: str = ""  # extra SoapySDR device arguments, e.g. serial=1234
    ue_subnet: str = "10.45.0.0/16"
    uplink_iface: str = ""  # empty = auto-detect
    gnb_binary: str = "gnb"
    open5gs_dir: str = "/etc/open5gs"
    sims: list[Sim] = field(default_factory=list)

    @property
    def mcc(self) -> str:
        return self.plmn[:3]

    @property
    def mnc(self) -> str:
        return self.plmn[3:]


def load(path: str) -> Config:
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    site, net, radio, core = (raw.get(k, {}) for k in ("site", "network", "radio", "core"))
    cfg = Config(
        country=site.get("country", ""),
        authorised=bool(site.get("authorised", False)),
        plmn=str(net.get("plmn", "00101")),
        tac=int(net.get("tac", 7)),
        band=int(radio.get("band", 3)),
        dl_arfcn=radio.get("dl_arfcn"),
        bandwidth_mhz=int(radio.get("bandwidth_mhz", 20)),
        pci=int(radio.get("pci", 1)),
        tx_gain=float(radio.get("tx_gain", 70)),
        rx_gain=float(radio.get("rx_gain", 40)),
        clock=radio.get("clock", "internal"),
        device=str(radio.get("device", "b210")),
        soapy_driver=str(radio.get("soapy_driver", "")),
        soapy_args=str(radio.get("soapy_args", "")),
        ue_subnet=core.get("ue_subnet", "10.45.0.0/16"),
        uplink_iface=core.get("uplink_iface", ""),
        gnb_binary=raw.get("gnb_binary", "gnb"),
        open5gs_dir=core.get("open5gs_dir", "/etc/open5gs"),
        sims=[Sim(**{**{"apn": "internet"}, **s}) for s in raw.get("sim", [])],
    )
    return cfg


def validate(cfg: Config) -> list[str]:
    """Return a list of human readable problems (empty = fine). Hard errors only."""
    errs = []
    if not re.fullmatch(r"\d{5,6}", cfg.plmn):
        errs.append(f"plmn '{cfg.plmn}' must be 5 or 6 digits (MCC+MNC).")
    if not 1 <= cfg.tac <= 0xFFFFFF:
        errs.append("tac must be between 1 and 16777215.")
    if cfg.band not in BANDS:
        errs.append(f"band n{cfg.band} is not in the supported list: {', '.join('n%d' % b for b in BANDS)}.")
    elif cfg.dl_arfcn is None and BANDS[cfg.band].default_arfcn is None:
        errs.append(f"band n{cfg.band} has no default ARFCN, set radio.dl_arfcn.")
    if cfg.bandwidth_mhz not in SUPPORTED_BW_MHZ:
        errs.append(f"bandwidth_mhz must be one of {SUPPORTED_BW_MHZ}.")
    if cfg.clock not in ("internal", "external", "gpsdo"):
        errs.append("radio.clock must be internal, external or gpsdo.")
    try:
        ipaddress.ip_network(cfg.ue_subnet, strict=True)
    except ValueError:
        errs.append(f"core.ue_subnet '{cfg.ue_subnet}' must be a network such as 10.45.0.0/16.")

    if cfg.device not in DEVICES:
        errs.append(f"radio.device '{cfg.device}' must be one of {', '.join(DEVICES)}.")
    if cfg.device == "soapy" and not cfg.soapy_driver:
        errs.append("radio.device = \"soapy\" needs radio.soapy_driver (see `SoapySDRUtil --find`).")
    if cfg.soapy_driver and not re.fullmatch(r"\w+", cfg.soapy_driver):
        errs.append("radio.soapy_driver must be a single driver name such as lime or bladerf.")
    if not 0 <= cfg.pci <= 1007:
        errs.append("pci must be 0..1007.")
    for s in cfg.sims:
        if not re.fullmatch(r"\d{15}", s.imsi):
            errs.append(f"SIM {s.imsi}: IMSI must be 15 digits.")
        elif not s.imsi.startswith(cfg.plmn):
            errs.append(f"SIM {s.imsi}: IMSI must start with the PLMN {cfg.plmn}, or the phone will not select this network.")
        if not HEX32.match(s.key):
            errs.append(f"SIM {s.imsi}: key (Ki) must be 32 hex characters.")
        if not HEX32.match(s.opc):
            errs.append(f"SIM {s.imsi}: opc must be 32 hex characters.")
    return errs
