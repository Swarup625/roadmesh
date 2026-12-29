"""Lightweight PRISM-inspired reliability verification for RoadMesh.

NOTE: This module implements a **lightweight temporal consistency and
confidence verifier** inspired by the PRISM research concept. It is NOT the
full PRISM research framework.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class Observation:
    track_id: int
    hazard_type: str
    confidence: float
    timestamp: float
    station_m: float
    severity: str = "HIGH"
    is_in_roi: bool = True
    is_stationary_or_conflicting: bool = True


@dataclass(frozen=True)
class VerificationResult:
    track_id: int
    hazard_type: str
    state: str  # unverified | uncertain | confirmed | expired
    confidence: float
    timestamp: float
    station_m: float
    severity: str
    hits_in_window: int
    window_size: int
    is_duplicate: bool
    precautionary_alert: bool
    reason: str


class ReliabilityVerifier:
    def __init__(
        self,
        window_size: int = 4,
        min_hits: int = 3,
        confirm_confidence: float = 0.55,
        precaution_confidence: float = 0.40,
        expiry_seconds: float = 8.0,
        dedup_station_window_m: float = 15.0,
    ) -> None:
        self.window_size = window_size
        self.min_hits = min_hits
        self.confirm_confidence = confirm_confidence
        self.precaution_confidence = precaution_confidence
        self.expiry_seconds = expiry_seconds
        self.dedup_station_window_m = dedup_station_window_m
        self._history: Dict[int, Deque[Observation]] = {}
        self._last_confirmed: Dict[Tuple[str, int], float] = {}
        self.event_log: List[VerificationResult] = []

    def reset(self) -> None:
        self._history.clear()
        self._last_confirmed.clear()
        self.event_log.clear()

    def process(self, obs: Observation) -> VerificationResult:
        if not obs.is_in_roi or not obs.is_stationary_or_conflicting:
            res = VerificationResult(
                track_id=obs.track_id, hazard_type=obs.hazard_type, state="unverified",
                confidence=obs.confidence, timestamp=obs.timestamp, station_m=obs.station_m,
                severity=obs.severity, hits_in_window=0, window_size=self.window_size,
                is_duplicate=False, precautionary_alert=False,
                reason="Outside ROI or non-conflicting normal motion.",
            )
            self.event_log.append(res)
            return res

        buf = self._history.setdefault(obs.track_id, deque(maxlen=self.window_size))
        while buf and (obs.timestamp - buf[0].timestamp) > self.expiry_seconds:
            buf.popleft()
        buf.append(obs)

        reliable_hits = [o for o in buf if o.confidence >= self.confirm_confidence]
        precaution_hits = [o for o in buf if o.confidence >= self.precaution_confidence]
        avg_conf = sum(o.confidence for o in buf) / len(buf)

        station_bucket = int(round(obs.station_m / max(1.0, self.dedup_station_window_m)))
        dedup_key = (obs.hazard_type, station_bucket)
        last_ts = self._last_confirmed.get(dedup_key)
        is_duplicate = last_ts is not None and (obs.timestamp - last_ts) < self.expiry_seconds

        if len(reliable_hits) >= self.min_hits:
            state = "confirmed"
            precautionary = False
            reason = f"Temporal consistency met ({len(reliable_hits)}/{len(buf)} frames >= {self.confirm_confidence:.2f})."
            if not is_duplicate:
                self._last_confirmed[dedup_key] = obs.timestamp
        elif obs.severity.upper() in ("HIGH", "CRITICAL") and len(precaution_hits) >= max(2, self.min_hits - 1):
            state = "uncertain"
            precautionary = True
            reason = f"Serious hazard with partial evidence ({len(precaution_hits)}/{len(buf)} frames >= {self.precaution_confidence:.2f}); raised as precautionary alert."
        else:
            state = "unverified"
            precautionary = False
            reason = f"Insufficient reliable observations ({len(reliable_hits)}/{self.min_hits} required)."

        res = VerificationResult(
            track_id=obs.track_id, hazard_type=obs.hazard_type, state=state,
            confidence=round(avg_conf, 4), timestamp=obs.timestamp, station_m=obs.station_m,
            severity=obs.severity.upper(), hits_in_window=len(reliable_hits),
            window_size=self.window_size, is_duplicate=is_duplicate,
            precautionary_alert=precautionary, reason=reason,
        )
        self.event_log.append(res)
        return res

    def expire_stale(self, current_time: float) -> List[VerificationResult]:
        expired: List[VerificationResult] = []
        to_remove: List[int] = []
        for tid, buf in self._history.items():
            if not buf:
                to_remove.append(tid)
                continue
            latest = buf[-1]
            if (current_time - latest.timestamp) > self.expiry_seconds:
                res = VerificationResult(
                    track_id=tid, hazard_type=latest.hazard_type, state="expired",
                    confidence=latest.confidence, timestamp=current_time, station_m=latest.station_m,
                    severity=latest.severity, hits_in_window=0, window_size=self.window_size,
                    is_duplicate=False, precautionary_alert=False,
                    reason=f"Observation exceeded expiry TTL of {self.expiry_seconds:.1f}s.",
                )
                expired.append(res)
                self.event_log.append(res)
                to_remove.append(tid)
        for tid in to_remove:
            self._history.pop(tid, None)
        return expired

    def evaluate_sequence(
        self,
        observations: List[Observation],
        ground_truth_hazard: List[bool],
    ) -> Dict[str, Optional[float]]:
        if len(observations) != len(ground_truth_hazard):
            raise ValueError("observations and ground_truth_hazard must have identical length.")

        self.reset()
        metrics: Dict[str, Dict[str, int]] = {
            "raw_yolo": {"tp": 0, "fp": 0, "tn": 0, "fn": 0},
            "confidence_filter": {"tp": 0, "fp": 0, "tn": 0, "fn": 0},
            "temporal_verifier": {"tp": 0, "fp": 0, "tn": 0, "fn": 0},
        }
        first_true_idx: Optional[int] = None
        first_confirmed_idx: Optional[int] = None

        for idx, (obs, gt) in enumerate(zip(observations, ground_truth_hazard)):
            if gt and first_true_idx is None:
                first_true_idx = idx
            ver_res = self.process(obs)
            temp_pred = ver_res.state in ("confirmed", "uncertain")
            if gt and temp_pred and first_confirmed_idx is None:
                first_confirmed_idx = idx

            for name, pred in (
                ("raw_yolo", True),
                ("confidence_filter", obs.confidence >= self.confirm_confidence),
                ("temporal_verifier", temp_pred),
            ):
                if pred and gt:
                    metrics[name]["tp"] += 1
                elif pred and not gt:
                    metrics[name]["fp"] += 1
                elif not pred and not gt:
                    metrics[name]["tn"] += 1
                else:
                    metrics[name]["fn"] += 1

        out: Dict[str, Optional[float]] = {}
        for name, c in metrics.items():
            tp, fp, tn, fn = c["tp"], c["fp"], c["tn"], c["fn"]
            out[f"{name}_precision"] = round(tp / (tp + fp) if (tp + fp) else 0.0, 4)
            out[f"{name}_recall"] = round(tp / (tp + fn) if (tp + fn) else 0.0, 4)
            out[f"{name}_false_alert_rate"] = round(fp / (fp + tn) if (fp + tn) else 0.0, 4)

        out["verification_delay_frames"] = (
            float(first_confirmed_idx - first_true_idx)
            if first_true_idx is not None and first_confirmed_idx is not None
            else None
        )
        return out
