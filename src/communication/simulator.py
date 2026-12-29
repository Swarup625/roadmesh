"""Discrete-event cooperative LoRaMesh communication simulator."""

from __future__ import annotations

import random
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional

from src.semantic.protocol import (
    SemanticHazardEvent, encode_hazard_packet, decode_hazard_packet, increment_hop_count, packet_to_hex,
)
from .lora_airtime import compute_lora_time_on_air


@dataclass(frozen=True)
class ChannelProfile:
    name: str
    direct_pdr: float
    relay_hop_pdr: float
    base_latency_ms: float = 130.0
    jitter_ms: float = 45.0


CHANNEL_PRESETS: Dict[str, ChannelProfile] = {
    "clear": ChannelProfile("clear", direct_pdr=0.92, relay_hop_pdr=0.90, base_latency_ms=110.0, jitter_ms=35.0),
    "obstructed": ChannelProfile("obstructed", direct_pdr=0.35, relay_hop_pdr=0.88, base_latency_ms=140.0, jitter_ms=55.0),
    "severe": ChannelProfile("severe", direct_pdr=0.10, relay_hop_pdr=0.70, base_latency_ms=185.0, jitter_ms=80.0),
    "direct_outage": ChannelProfile("direct_outage", direct_pdr=0.00, relay_hop_pdr=0.85, base_latency_ms=145.0, jitter_ms=50.0),
    "relay_failure": ChannelProfile("relay_failure", direct_pdr=0.40, relay_hop_pdr=0.00, base_latency_ms=130.0, jitter_ms=45.0),
}


@dataclass(frozen=True)
class PacketEventLog:
    timestamp_s: float
    event_type: str
    route: str
    packet_bytes: int
    packet_hex: str
    detail: str

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class SimulatedTransmissionResult:
    delivered: bool
    delivery_route: Optional[str]
    first_rx_time_s: Optional[float]
    latency_ms: Optional[float]
    transmissions: int
    bytes_transmitted: int
    direct_attempts: int
    relay_attempts: int
    duplicates_rejected: int
    packets_expired: int
    packet_hex: str
    packet_size_bytes: int
    airtime_ms_per_tx: float
    logs: List[PacketEventLog]


class CooperativeLoRaSimulator:
    def __init__(self, seed: int = 42, retransmit_interval_s: float = 0.8, max_retransmissions: int = 4, num_helpers: int = 1, spreading_factor: int = 9, bandwidth_hz: int = 125000) -> None:
        self.rng = random.Random(seed)
        self.retransmit_interval_s = retransmit_interval_s
        self.max_retransmissions = max_retransmissions
        self.num_helpers = max(1, int(num_helpers))
        self.spreading_factor = spreading_factor
        self.bandwidth_hz = bandwidth_hz

    def _sample_hop_latency_s(self, channel: ChannelProfile, toa_ms: float) -> float:
        jitter = self.rng.uniform(-channel.jitter_ms, channel.jitter_ms)
        return max(toa_ms, channel.base_latency_ms + jitter + toa_ms) / 1000.0

    def simulate_event_delivery(self, event: SemanticHazardEvent, mode: str, channel: ChannelProfile, start_time_s: Optional[float] = None, deadline_time_s: Optional[float] = None) -> SimulatedTransmissionResult:
        t0 = float(event.timestamp if start_time_s is None else start_time_s)
        raw_packet = encode_hazard_packet(event)
        pkt_len = len(raw_packet)
        pkt_hex = packet_to_hex(raw_packet)
        toa_ms = compute_lora_time_on_air(pkt_len, self.spreading_factor, self.bandwidth_hz).time_on_air_ms
        logs: List[PacketEventLog] = []
        mode_norm = mode.lower().strip()

        if mode_norm == "local":
            return SimulatedTransmissionResult(False, None, None, None, 0, 0, 0, 0, 0, 0, pkt_hex, pkt_len, toa_ms, logs)

        logs.append(PacketEventLog(round(t0, 3), "packet_generated", "local", pkt_len, pkt_hex, f"Source encoded event #{event.event_id} ({event.hazard_type}, {pkt_len}B, ToA={toa_ms:.1f}ms)"))
        seen_event_ids = set()
        transmissions = direct_attempts = relay_attempts = duplicates_rejected = packets_expired = 0
        first_rx_time: Optional[float] = None
        delivery_route: Optional[str] = None
        expiry_time = event.timestamp + event.ttl_seconds

        for attempt in range(1 + max(0, self.max_retransmissions)):
            tx_time = t0 + attempt * self.retransmit_interval_s
            if tx_time > expiry_time:
                packets_expired += 1
                logs.append(PacketEventLog(round(tx_time, 3), "expired", "source->receiver", pkt_len, pkt_hex, f"Event #{event.event_id} exceeded TTL ({event.ttl_seconds:.1f}s)."))
                break
            if deadline_time_s is not None and tx_time > deadline_time_s:
                break

            transmissions += 1
            direct_attempts += 1
            logs.append(PacketEventLog(round(tx_time, 3), "direct_tx", "source->receiver", pkt_len, pkt_hex, f"Round {attempt + 1}: Source broadcast ({pkt_len}B)."))
            direct_lat = self._sample_hop_latency_s(channel, toa_ms)
            if self.rng.random() < channel.direct_pdr:
                rx_t = tx_time + direct_lat
                decoded = decode_hazard_packet(raw_packet)
                if decoded.event_id in seen_event_ids:
                    duplicates_rejected += 1
                    logs.append(PacketEventLog(round(rx_t, 3), "duplicate_rejected", "source->receiver", pkt_len, pkt_hex, f"Receiver suppressed duplicate event #{decoded.event_id}."))
                elif rx_t > expiry_time:
                    packets_expired += 1
                else:
                    seen_event_ids.add(decoded.event_id)
                    if first_rx_time is None or rx_t < first_rx_time:
                        first_rx_time = rx_t
                        delivery_route = "direct"
                    logs.append(PacketEventLog(round(rx_t, 3), "receiver_rx", "source->receiver", pkt_len, pkt_hex, f"Receiver decoded event #{decoded.event_id} via DIRECT link ({(rx_t - t0)*1000:.0f} ms)."))
            else:
                logs.append(PacketEventLog(round(tx_time + direct_lat, 3), "direct_loss", "source->receiver", pkt_len, pkt_hex, f"Round {attempt + 1}: Direct packet lost (PDR={channel.direct_pdr:.2f})."))

            if mode_norm == "cooperative":
                for h_idx in range(self.num_helpers):
                    hop1_lat = self._sample_hop_latency_s(channel, toa_ms)
                    if self.rng.random() < channel.relay_hop_pdr:
                        helper_rx_t = tx_time + hop1_lat
                        relayed_pkt = increment_hop_count(raw_packet)
                        relayed_hex = packet_to_hex(relayed_pkt)
                        logs.append(PacketEventLog(round(helper_rx_t, 3), "helper_rx", "source->helper", len(relayed_pkt), relayed_hex, f"Helper #{h_idx + 1} received event #{event.event_id}; preparing forward."))
                        relay_tx_t = helper_rx_t + 0.045
                        transmissions += 1
                        relay_attempts += 1
                        logs.append(PacketEventLog(round(relay_tx_t, 3), "helper_tx", "helper->receiver", len(relayed_pkt), relayed_hex, f"Helper #{h_idx + 1} forwarded event #{event.event_id} (hop=1)."))
                        hop2_lat = self._sample_hop_latency_s(channel, toa_ms)
                        if self.rng.random() < channel.relay_hop_pdr:
                            rx_t = relay_tx_t + hop2_lat
                            decoded = decode_hazard_packet(relayed_pkt)
                            if decoded.event_id in seen_event_ids:
                                duplicates_rejected += 1
                                logs.append(PacketEventLog(round(rx_t, 3), "duplicate_rejected", "helper->receiver", len(relayed_pkt), relayed_hex, f"Receiver suppressed duplicate relayed event #{decoded.event_id}."))
                            elif rx_t > expiry_time:
                                packets_expired += 1
                            else:
                                seen_event_ids.add(decoded.event_id)
                                if first_rx_time is None or rx_t < first_rx_time:
                                    first_rx_time = rx_t
                                    delivery_route = "relay"
                                logs.append(PacketEventLog(round(rx_t, 3), "receiver_rx", "helper->receiver", len(relayed_pkt), relayed_hex, f"Receiver decoded event #{decoded.event_id} via RELAY #{h_idx + 1} ({(rx_t - t0)*1000:.0f} ms)."))
                        else:
                            logs.append(PacketEventLog(round(relay_tx_t + hop2_lat, 3), "helper_loss", "helper->receiver", len(relayed_pkt), relayed_hex, f"Helper #{h_idx + 1} -> Receiver link dropped."))
                    else:
                        logs.append(PacketEventLog(round(tx_time + hop1_lat, 3), "helper_loss", "source->helper", pkt_len, pkt_hex, f"Source -> Helper #{h_idx + 1} link dropped."))

            if first_rx_time is not None:
                break

        logs.sort(key=lambda item: item.timestamp_s)
        latency_ms = round((first_rx_time - t0) * 1000.0, 2) if first_rx_time is not None else None
        return SimulatedTransmissionResult(
            delivered=first_rx_time is not None, delivery_route=delivery_route,
            first_rx_time_s=round(first_rx_time, 4) if first_rx_time is not None else None,
            latency_ms=latency_ms, transmissions=transmissions, bytes_transmitted=transmissions * pkt_len,
            direct_attempts=direct_attempts, relay_attempts=relay_attempts,
            duplicates_rejected=duplicates_rejected, packets_expired=packets_expired,
            packet_hex=pkt_hex, packet_size_bytes=pkt_len, airtime_ms_per_tx=toa_ms, logs=logs,
        )
