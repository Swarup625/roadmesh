"""Analytical Semtech SX1262 LoRa Time-on-Air (ToA) calculator (IN 865-867 MHz)."""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Dict, Any


@dataclass(frozen=True)
class LoRaAirtimeEstimate:
    payload_bytes: int
    spreading_factor: int
    bandwidth_hz: int
    coding_rate_denom: int
    preamble_symbols: int
    symbol_duration_ms: float
    preamble_duration_ms: float
    payload_symbols: int
    payload_duration_ms: float
    time_on_air_ms: float
    effective_bitrate_bps: float
    low_data_rate_optimize: bool
    band_note: str = "Analytical estimate for India 865-867 MHz ISM band (not measured RF)"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_lora_time_on_air(
    payload_bytes: int,
    spreading_factor: int = 9,
    bandwidth_hz: int = 125000,
    coding_rate: int = 1,
    preamble_symbols: int = 8,
    explicit_header: bool = True,
    crc_enabled: bool = True,
    low_data_rate_optimize: bool | None = None,
) -> LoRaAirtimeEstimate:
    sf = max(5, min(12, int(spreading_factor)))
    bw = max(7800, int(bandwidth_hz))
    cr = max(1, min(4, int(coding_rate)))
    pl = max(0, int(payload_bytes))

    t_sym_ms = ((2 ** sf) / bw) * 1000.0
    de = 1 if (low_data_rate_optimize if low_data_rate_optimize is not None else t_sym_ms >= 16.0) else 0
    ih = 0 if explicit_header else 1
    crc = 1 if crc_enabled else 0

    t_preamble_ms = (preamble_symbols + 4.25) * t_sym_ms
    numerator = 8 * pl - 4 * sf + 28 + 16 * crc - 20 * ih
    denominator = 4 * (sf - 2 * de)
    payload_symb_nb = 8 + max(math.ceil(numerator / denominator) * (cr + 4), 0)
    t_payload_ms = payload_symb_nb * t_sym_ms
    toa_ms = t_preamble_ms + t_payload_ms
    effective_bps = (pl * 8.0) / (toa_ms / 1000.0) if toa_ms > 0 else 0.0

    return LoRaAirtimeEstimate(
        payload_bytes=pl, spreading_factor=sf, bandwidth_hz=bw, coding_rate_denom=cr + 4,
        preamble_symbols=preamble_symbols, symbol_duration_ms=round(t_sym_ms, 3),
        preamble_duration_ms=round(t_preamble_ms, 3), payload_symbols=int(payload_symb_nb),
        payload_duration_ms=round(t_payload_ms, 3), time_on_air_ms=round(toa_ms, 3),
        effective_bitrate_bps=round(effective_bps, 2), low_data_rate_optimize=bool(de),
    )
