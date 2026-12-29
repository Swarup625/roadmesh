"""Interpretable physics-based stopping-distance and speed advisory model."""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Any, Dict, Optional

GRAVITY_MPS2 = 9.81

VEHICLE_PROFILES: Dict[str, Dict[str, Any]] = {
    "car": {"label": "Passenger Car", "reaction_time_s": 1.5, "friction_multiplier": 1.0, "buffer_m": 8.0},
    "two_wheeler": {"label": "Two-Wheeler", "reaction_time_s": 1.35, "friction_multiplier": 0.82, "buffer_m": 10.0},
    "heavy_truck": {"label": "Heavy Truck", "reaction_time_s": 1.8, "friction_multiplier": 0.68, "buffer_m": 14.0},
}

MODEL_DISCLAIMER = (
    "Experimental simplified stopping-distance model — not validated for real-world driving. "
    "Absence of a warning does NOT confirm the road is safe."
)


@dataclass(frozen=True)
class SpeedAdvisory:
    has_valid_warning: bool
    current_speed_kmh: float
    current_speed_mps: float
    posted_speed_limit_kmh: float
    advisory_speed_kmh: float
    stopping_distance_m: float
    reaction_distance_m: float
    braking_distance_m: float
    hazard_distance_m: Optional[float]
    safety_buffer_m: float
    remaining_margin_m: Optional[float]
    warning_lead_time_s: Optional[float]
    effective_friction_mu: float
    reaction_time_s: float
    vehicle_profile: str
    risk_level: str
    disclaimer: str = MODEL_DISCLAIMER

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_stopping_distance(speed_mps: float, reaction_time_s: float, friction_mu: float, g: float = GRAVITY_MPS2) -> Dict[str, float]:
    v = max(0.0, float(speed_mps))
    t_r = max(0.1, float(reaction_time_s))
    mu = max(0.05, float(friction_mu))
    d_react = v * t_r
    d_brake = (v * v) / (2.0 * mu * g)
    return {"reaction_distance_m": d_react, "braking_distance_m": d_brake, "stopping_distance_m": d_react + d_brake}


def solve_advisory_speed(available_distance_m: float, reaction_time_s: float, friction_mu: float, max_speed_mps: float, g: float = GRAVITY_MPS2) -> float:
    d_avail = max(0.0, float(available_distance_m))
    if d_avail <= 0.0:
        return 0.0
    t_r = max(0.1, float(reaction_time_s))
    mu = max(0.05, float(friction_mu))
    a = 1.0 / (2.0 * mu * g)
    disc = t_r * t_r + 4.0 * a * d_avail
    v_safe = (-t_r + math.sqrt(max(0.0, disc))) / (2.0 * a)
    return max(0.0, min(v_safe, max(0.0, max_speed_mps)))


def evaluate_speed_advisory(
    current_speed_kmh: float,
    hazard_distance_m: Optional[float],
    has_valid_warning: bool,
    road_friction_mu: float = 0.70,
    reaction_time_s: Optional[float] = None,
    safety_buffer_m: Optional[float] = None,
    posted_speed_limit_kmh: float = 60.0,
    vehicle_profile: str = "car",
) -> SpeedAdvisory:
    profile = VEHICLE_PROFILES.get(vehicle_profile, VEHICLE_PROFILES["car"])
    eff_t_r = float(reaction_time_s) if reaction_time_s is not None else float(profile["reaction_time_s"])
    eff_mu = max(0.12, float(road_friction_mu) * float(profile["friction_multiplier"]))
    eff_buffer = float(safety_buffer_m) if safety_buffer_m is not None else float(profile["buffer_m"])

    v_mps = max(0.0, float(current_speed_kmh) / 3.6)
    stop = compute_stopping_distance(v_mps, eff_t_r, eff_mu)
    d_stop = stop["stopping_distance_m"]

    if not has_valid_warning or hazard_distance_m is None:
        return SpeedAdvisory(
            has_valid_warning=False, current_speed_kmh=round(current_speed_kmh, 2),
            current_speed_mps=round(v_mps, 3), posted_speed_limit_kmh=round(posted_speed_limit_kmh, 2),
            advisory_speed_kmh=round(min(current_speed_kmh, posted_speed_limit_kmh), 2),
            stopping_distance_m=round(d_stop, 2), reaction_distance_m=round(stop["reaction_distance_m"], 2),
            braking_distance_m=round(stop["braking_distance_m"], 2), hazard_distance_m=None,
            safety_buffer_m=round(eff_buffer, 2), remaining_margin_m=None, warning_lead_time_s=None,
            effective_friction_mu=round(eff_mu, 3), reaction_time_s=round(eff_t_r, 2),
            vehicle_profile=vehicle_profile, risk_level="No valid warning",
        )

    d_haz = max(0.0, float(hazard_distance_m))
    v_adv_mps = solve_advisory_speed(max(0.0, d_haz - eff_buffer), eff_t_r, eff_mu, posted_speed_limit_kmh / 3.6)
    advisory_kmh = v_adv_mps * 3.6
    margin_m = d_haz - d_stop - eff_buffer
    lead_time_s = d_haz / v_mps if v_mps > 0.1 else None

    if margin_m < 0.0:
        risk_level = "Critical"
    elif margin_m < 20.0 or current_speed_kmh > advisory_kmh + 10.0:
        risk_level = "High risk"
    else:
        risk_level = "Caution"

    return SpeedAdvisory(
        has_valid_warning=True, current_speed_kmh=round(current_speed_kmh, 2),
        current_speed_mps=round(v_mps, 3), posted_speed_limit_kmh=round(posted_speed_limit_kmh, 2),
        advisory_speed_kmh=round(advisory_kmh, 2), stopping_distance_m=round(d_stop, 2),
        reaction_distance_m=round(stop["reaction_distance_m"], 2), braking_distance_m=round(stop["braking_distance_m"], 2),
        hazard_distance_m=round(d_haz, 2), safety_buffer_m=round(eff_buffer, 2),
        remaining_margin_m=round(margin_m, 2),
        warning_lead_time_s=round(lead_time_s, 2) if lead_time_s is not None else None,
        effective_friction_mu=round(eff_mu, 3), reaction_time_s=round(eff_t_r, 2),
        vehicle_profile=vehicle_profile, risk_level=risk_level,
    )
