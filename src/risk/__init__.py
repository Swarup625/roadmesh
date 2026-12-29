"""Physics-based dynamic speed advisory module."""
from .advisory import (
    VEHICLE_PROFILES,
    SpeedAdvisory,
    compute_stopping_distance,
    solve_advisory_speed,
    evaluate_speed_advisory,
)

__all__ = [
    "VEHICLE_PROFILES",
    "SpeedAdvisory",
    "compute_stopping_distance",
    "solve_advisory_speed",
    "evaluate_speed_advisory",
]
