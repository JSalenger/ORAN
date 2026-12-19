"""Radio device presets: the B210 over UHD, and the experimental SoapySDR devices."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Device:
    name: str
    title: str
    driver: str  # OCUDU ru_sdr.device_driver
    soapy_driver: str  # SoapySDR driver key, empty for UHD
    min_mhz: float
    max_mhz: float
    max_tx_gain: float
    max_rx_gain: float
    note: str


# Gain and frequency limits are the conservative values of the common models. They are hints that catch typos,
# not a datasheet: the SoapySDR driver clamps or rejects what the exact model cannot do.
DEVICES = {
    "b210": Device("b210", "USRP B210", "uhd", "", 70, 6000, 89.8, 76, ""),
    "limesdr": Device("limesdr", "LimeSDR", "soapy", "lime", 100e-3, 3800, 73, 70,
                      "LimeSDR (USB or Mini) covers up to 3.8 GHz, so bands above n77 are out of reach."),
    "bladerf": Device("bladerf", "bladeRF", "soapy", "bladerf", 70, 6000, 60, 60,
                      "The first-generation bladeRF stops at 3.8 GHz and the bladeRF 2.0 micro reaches 6 GHz."),
    "soapy": Device("soapy", "SoapySDR device", "soapy", "", 0, 6000, 100, 100,
                    "Set radio.soapy_driver to the driver name that `SoapySDRUtil --find` prints."),
}

EXPERIMENTAL_WARNING = (
    "SoapySDR support in OCUDU is experimental. It has only been tested with a mock device, never with real "
    "hardware, so expect timing problems (late or underflow messages) and treat the B210 as the supported path.")


def parse_find(output: str) -> list[dict[str, str]]:
    """Parses `SoapySDRUtil --find` into one dictionary per device (driver, label, serial and so on)."""
    devices: list[dict[str, str]] = []
    for line in output.splitlines():
        if re.match(r"\s*Found device \d+", line):
            devices.append({})
        elif devices and (m := re.match(r"\s*(\w+)\s*=\s*(.*?)\s*$", line)):
            devices[-1][m.group(1)] = m.group(2)
    return devices
