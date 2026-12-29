"""Hazard relevance filtering and full-trial simulation runner."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional

from src.semantic.protocol import SemanticHazardEvent, encode_hazard_packet, packet_to_hex
from src.communication.simulator import ChannelProfile, CHANNEL_PRESETS, CooperativeLoRaSimulator
from src.risk.advisory import evaluate_speed_advisory
from .scenarios import get_scenario


@dataclass(frozen=True)
class RelevanceFilterResult:
    accepted: bool
    reason: str


def check_hazard_relevance(event: SemanticHazardEvent, vehicle_road_id: int, vehicle_station_m: float, vehicle_direction: int, current_time_s: float, seen_event_versions: Optional[Dict[int, float]] = None) -> RelevanceFilterResult:
    if current_time_s > event.timestamp + event.ttl_seconds:
        return RelevanceFilterResult(False, "Expired hazard message (exceeded TTL).")
    if event.road_id != vehicle_road_id:
        return RelevanceFilterResult(False, f"Different road ID ({event.road_id} != {vehicle_road_id}).")
    if event.direction != 0 and event.direction != vehicle_direction:
        return RelevanceFilterResult(False, "Opposing travel direction.")
    if vehicle_direction > 0 and event.hazard_station_m < vehicle_station_m:
        return RelevanceFilterResult(False, "Hazard already passed by vehicle.")
    if vehicle_direction < 0 and event.hazard_station_m > vehicle_station_m:
        return RelevanceFilterResult(False, "Hazard already passed by vehicle.")
    if seen_event_versions is not None:
        prev_ts = seen_event_versions.get(event.event_id)
        if prev_ts is not None and event.timestamp <= prev_ts:
            return RelevanceFilterResult(False, "Duplicate or older update for existing event.")
    return RelevanceFilterResult(True, "Relevant active hazard ahead.")


class SimulationRunner:
    def __init__(self, retransmit_interval_s: float = 0.8, max_retransmissions: int = 4) -> None:
        self.retransmit_interval_s = retransmit_interval_s
        self.max_retransmissions = max_retransmissions

    def run_trial(self, scenario_key: str, mode: str = "cooperative", channel_name: str = "obstructed", seed: int = 42, direct_pdr_override: Optional[float] = None, relay_pdr_override: Optional[float] = None, vehicle_speed_kmh: Optional[float] = None, reaction_time_s: Optional[float] = None, vehicle_profile: str = "car", num_helpers: int = 1, dt_s: float = 0.1, include_timeline: bool = True) -> Dict[str, Any]:
        sc = get_scenario(scenario_key)
        base_ch = CHANNEL_PRESETS.get(channel_name, CHANNEL_PRESETS["obstructed"])
        channel = ChannelProfile(
            name=channel_name,
            direct_pdr=base_ch.direct_pdr if direct_pdr_override is None else max(0.0, min(1.0, direct_pdr_override)),
            relay_hop_pdr=base_ch.relay_hop_pdr if relay_pdr_override is None else max(0.0, min(1.0, relay_pdr_override)),
            base_latency_ms=base_ch.base_latency_ms,
            jitter_ms=base_ch.jitter_ms,
        )
        speed_kmh = float(vehicle_speed_kmh) if vehicle_speed_kmh is not None else sc.vehicle_speed_kmh
        v_mps = max(0.5, speed_kmh / 3.6)
        local_detect_dist = sc.local_visibility_m
        local_detect_time = max(0.0, (sc.hazard_station_m - local_detect_dist - sc.vehicle_start_m) / v_mps)
        hazard_reach_time = max(0.0, (sc.hazard_station_m - sc.vehicle_start_m) / v_mps)

        event = SemanticHazardEvent(
            event_id=100 + abs(seed) % 9000, hazard_type=sc.hazard_type, road_id=sc.road_id,
            direction=sc.direction, hazard_station_m=sc.hazard_station_m, severity=sc.severity,
            confidence=sc.confidence, timestamp=sc.hazard_detection_time_s, ttl_seconds=sc.ttl_seconds,
            verification_state="confirmed",
        )
        pkt_bytes = encode_hazard_packet(event)
        pkt_hex = packet_to_hex(pkt_bytes)
        sim = CooperativeLoRaSimulator(seed=seed, retransmit_interval_s=self.retransmit_interval_s, max_retransmissions=self.max_retransmissions, num_helpers=num_helpers)
        tx_res = sim.simulate_event_delivery(event, mode, channel, start_time_s=sc.hazard_detection_time_s, deadline_time_s=hazard_reach_time)

        comm_rx_time = tx_res.first_rx_time_s if tx_res.delivered else None
        if comm_rx_time is not None and comm_rx_time < local_detect_time:
            first_warn_time = comm_rx_time
            first_warn_source = tx_res.delivery_route or "coop"
            warned_before_local = True
        else:
            first_warn_time = local_detect_time
            first_warn_source = "local"
            warned_before_local = False

        first_warn_dist = max(0.0, sc.hazard_station_m - (sc.vehicle_start_m + v_mps * first_warn_time))
        additional_lead_time_s = max(0.0, local_detect_time - first_warn_time)
        additional_dist_m = max(0.0, first_warn_dist - local_detect_dist)

        initial_adv = evaluate_speed_advisory(speed_kmh, first_warn_dist, True, sc.road_friction_mu, reaction_time_s, posted_speed_limit_kmh=sc.posted_speed_limit_kmh, vehicle_profile=vehicle_profile)
        warning_before_stop_threshold = bool(first_warn_dist >= (initial_adv.stopping_distance_m + initial_adv.safety_buffer_m))

        timeline: List[Dict[str, Any]] = []
        if include_timeline:
            t = 0.0
            while t <= hazard_reach_time + 1.5:
                station = min(sc.road_length_m, sc.vehicle_start_m + v_mps * t)
                dist_to_haz = max(0.0, sc.hazard_station_m - station)
                passed = station > sc.hazard_station_m
                has_warn = (not passed) and (t >= first_warn_time)
                adv = evaluate_speed_advisory(speed_kmh, dist_to_haz if has_warn else None, has_warn, sc.road_friction_mu, reaction_time_s, posted_speed_limit_kmh=sc.posted_speed_limit_kmh, vehicle_profile=vehicle_profile)
                timeline.append({
                    "t": round(t, 2), "station_m": round(station, 2),
                    "hazard_distance_m": round(dist_to_haz, 2) if not passed else 0.0,
                    "warning_active": has_warn, "warning_source": first_warn_source if has_warn else "none",
                    "local_visible": (not passed) and (dist_to_haz <= local_detect_dist),
                    "advisory_speed_kmh": adv.advisory_speed_kmh, "stopping_distance_m": adv.stopping_distance_m,
                    "remaining_margin_m": adv.remaining_margin_m, "risk_level": adv.risk_level,
                })
                t += dt_s

        return {
            "scenario": sc.to_dict(), "mode": mode, "channel": asdict(channel), "seed": seed,
            "vehicle_profile": vehicle_profile, "vehicle_speed_kmh": round(speed_kmh, 2),
            "event": event.to_json_dict(),
            "packet": {"size_bytes": len(pkt_bytes), "hex": pkt_hex, "airtime_ms_per_tx": tx_res.airtime_ms_per_tx},
            "metrics": {
                "delivered": tx_res.delivered, "delivery_route": tx_res.delivery_route, "latency_ms": tx_res.latency_ms,
                "transmissions": tx_res.transmissions, "bytes_transmitted": tx_res.bytes_transmitted,
                "duplicates_rejected": tx_res.duplicates_rejected, "packets_expired": tx_res.packets_expired,
                "first_warning_time_s": round(first_warn_time, 3), "first_warning_distance_m": round(first_warn_dist, 2),
                "first_warning_source": first_warn_source, "local_detection_time_s": round(local_detect_time, 3),
                "local_detection_distance_m": round(local_detect_dist, 2),
                "additional_lead_time_s": round(additional_lead_time_s, 3),
                "additional_warning_distance_m": round(additional_dist_m, 2),
                "warned_before_local": warned_before_local,
                "warned_before_stop_threshold": warning_before_stop_threshold,
                "initial_stopping_distance_m": initial_adv.stopping_distance_m,
                "initial_advisory_speed_kmh": initial_adv.advisory_speed_kmh,
                "initial_margin_m": initial_adv.remaining_margin_m,
                "initial_risk_level": initial_adv.risk_level,
            },
            "logs": [l.to_dict() for l in tx_res.logs],
            "timeline": timeline,
        }
