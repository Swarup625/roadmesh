"""Rural road scenarios and lightweight digital twin metadata."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Dict, Any


@dataclass(frozen=True)
class RoadScenario:
    key: str
    title: str
    description: str
    hazard_type: str
    severity: str
    road_id: int
    road_length_m: float
    hazard_station_m: float
    source_station_m: float
    helper_station_m: float
    vehicle_start_m: float
    vehicle_speed_kmh: float
    posted_speed_limit_kmh: float
    local_visibility_m: float
    road_friction_mu: float
    surface_label: str
    hazard_detection_time_s: float
    ttl_seconds: float
    confidence: float
    direction: int = 1
    has_blind_curve: bool = False
    curve_start_m: float = 160.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


SCENARIOS: Dict[str, RoadScenario] = {
    "blind_curve_truck": RoadScenario(
        key="blind_curve_truck", title="Stationary Truck Beyond Blind Curve",
        description="Heavy breakdown occupying lane immediately after a hill/curve crest with severely restricted sightline.",
        hazard_type="stationary_vehicle", severity="CRITICAL", road_id=1, road_length_m=320.0,
        hazard_station_m=240.0, source_station_m=248.0, helper_station_m=130.0, vehicle_start_m=0.0,
        vehicle_speed_kmh=72.0, posted_speed_limit_kmh=60.0, local_visibility_m=48.0, road_friction_mu=0.68,
        surface_label="Dry Rural Asphalt", hazard_detection_time_s=0.4, ttl_seconds=14.0, confidence=0.94,
        has_blind_curve=True, curve_start_m=175.0,
    ),
    "village_pedestrian": RoadScenario(
        key="village_pedestrian", title="Pedestrian Crossing Village Road",
        description="Unmarked village crossing obscured by roadside vegetation and parked two-wheelers.",
        hazard_type="pedestrian_crossing", severity="HIGH", road_id=2, road_length_m=280.0,
        hazard_station_m=205.0, source_station_m=210.0, helper_station_m=110.0, vehicle_start_m=0.0,
        vehicle_speed_kmh=55.0, posted_speed_limit_kmh=40.0, local_visibility_m=42.0, road_friction_mu=0.65,
        surface_label="Village Tar Road", hazard_detection_time_s=0.4, ttl_seconds=12.0, confidence=0.89,
    ),
    "animal_highway": RoadScenario(
        key="animal_highway", title="Animal Crossing Rural Highway",
        description="Cattle herd entering unlit rural highway corridor during dusk with low visual contrast.",
        hazard_type="animal_crossing", severity="HIGH", road_id=3, road_length_m=340.0,
        hazard_station_m=255.0, source_station_m=262.0, helper_station_m=135.0, vehicle_start_m=0.0,
        vehicle_speed_kmh=78.0, posted_speed_limit_kmh=65.0, local_visibility_m=52.0, road_friction_mu=0.66,
        surface_label="Rural Highway (Dusk)", hazard_detection_time_s=0.4, ttl_seconds=14.0, confidence=0.91,
    ),
    "wet_obstruction": RoadScenario(
        key="wet_obstruction", title="Obstruction on Wet Low-Friction Road",
        description="Fallen debris on rain-slicked rural ghat stretch where stopping distance increases sharply.",
        hazard_type="road_obstruction", severity="CRITICAL", road_id=4, road_length_m=310.0,
        hazard_station_m=230.0, source_station_m=238.0, helper_station_m=122.0, vehicle_start_m=0.0,
        vehicle_speed_kmh=68.0, posted_speed_limit_kmh=50.0, local_visibility_m=45.0, road_friction_mu=0.38,
        surface_label="Wet Low-Friction Asphalt", hazard_detection_time_s=0.4, ttl_seconds=14.0, confidence=0.93,
        has_blind_curve=True, curve_start_m=165.0,
    ),
}


def get_scenario(key: str) -> RoadScenario:
    if key not in SCENARIOS:
        raise KeyError(f"Unknown scenario '{key}'. Available: {list(SCENARIOS.keys())}")
    return SCENARIOS[key]
