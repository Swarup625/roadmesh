"""Ultralytics YOLO + OpenCV perception pipeline with ROI and synthetic fallback."""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Tuple

from src.reliability.verifier import Observation, ReliabilityVerifier

RELEVANT_COCO_CLASSES: Dict[str, str] = {
    "person": "pedestrian_crossing", "bicycle": "road_obstruction", "car": "stationary_vehicle",
    "motorcycle": "stationary_vehicle", "bus": "stationary_vehicle", "truck": "stationary_vehicle",
    "cow": "animal_crossing", "dog": "animal_crossing", "horse": "animal_crossing",
    "sheep": "animal_crossing", "elephant": "animal_crossing",
}


@dataclass(frozen=True)
class DetectionItem:
    track_id: int
    label: str
    hazard_type: str
    confidence: float
    bbox: Tuple[int, int, int, int]
    in_roi: bool
    is_stationary: bool
    verification_state: str
    reason: str
    simulated_station_m: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PerceptionFrameResult:
    source_mode: str
    model_name: str
    device: str
    frame_index: int
    timestamp_s: float
    detections: List[DetectionItem]
    confirmed_hazards: List[DetectionItem]
    note: str
    image_width: int = 880
    image_height: int = 500

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_mode": self.source_mode, "model_name": self.model_name, "device": self.device,
            "frame_index": self.frame_index, "timestamp_s": round(self.timestamp_s, 3),
            "detections": [d.to_dict() for d in self.detections],
            "confirmed_hazards": [d.to_dict() for d in self.confirmed_hazards],
            "note": self.note,
            "image_width": self.image_width,
            "image_height": self.image_height,
        }


class HazardPerceptionPipeline:
    def __init__(self, model_path: str = "yolov8n.pt", roi_normalized: Tuple[float, float, float, float] = (0.12, 0.35, 0.88, 0.96), conf_threshold: float = 0.35) -> None:
        self.model_path = model_path
        self.roi_normalized = roi_normalized
        self.conf_threshold = conf_threshold
        self.verifier = ReliabilityVerifier(window_size=4, min_hits=3, confirm_confidence=0.55)
        self.cv2_available = importlib.util.find_spec("cv2") is not None
        self.ultralytics_available = importlib.util.find_spec("ultralytics") is not None
        self._model = None
        self.device = self._detect_device()

    @staticmethod
    def _detect_device() -> str:
        try:
            import torch
            if torch.cuda.is_available():
                return f"cuda:{torch.cuda.get_device_name(0)}"
        except Exception:
            pass
        return "cpu"

    def runtime_status(self) -> Dict[str, Any]:
        return {
            "cv2_available": self.cv2_available, "ultralytics_available": self.ultralytics_available,
            "device": self.device, "model_path": self.model_path,
            "mode": "yolo_local" if (self.cv2_available and self.ultralytics_available) else "synthetic_fallback",
            "install_hint": "pip install -r requirements-vision.txt" if not (self.cv2_available and self.ultralytics_available) else None,
        }

    def _in_roi(self, bbox: Tuple[int, int, int, int], width: int, height: int) -> bool:
        cx = ((bbox[0] + bbox[2]) * 0.5) / max(1, width)
        cy = ((bbox[1] + bbox[3]) * 0.5) / max(1, height)
        x1, y1, x2, y2 = self.roi_normalized
        return (x1 <= cx <= x2) and (y1 <= cy <= y2)

    def load_model(self) -> bool:
        if not (self.cv2_available and self.ultralytics_available):
            return False
        if self._model is None:
            from ultralytics import YOLO
            self._model = YOLO(self.model_path)
        return True

    def detect_image_bytes(self, image_bytes: bytes, timestamp_s: float = 0.0) -> PerceptionFrameResult:
        if self.cv2_available and self.ultralytics_available and self.load_model():
            import cv2, numpy as np
            frame = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
            if frame is None:
                raise ValueError("Could not decode uploaded image.")
            h, w = frame.shape[:2]
            results = self._model.predict(frame, conf=self.conf_threshold, verbose=False)
            items: List[DetectionItem] = []
            confirmed: List[DetectionItem] = []
            for r in results:
                for idx, box in enumerate(r.boxes):
                    cls_id = int(box.cls[0].item())
                    label = str(r.names.get(cls_id, "unknown"))
                    if label not in RELEVANT_COCO_CLASSES:
                        continue
                    conf = float(box.conf[0].item())
                    x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                    in_roi = self._in_roi((x1, y1, x2, y2), w, h)
                    haz_type = RELEVANT_COCO_CLASSES[label]
                    ver = self.verifier.process(Observation(idx + 1, haz_type, conf, timestamp_s, 240.0, "HIGH", in_roi, True))
                    item = DetectionItem(idx + 1, label, haz_type, round(conf, 4), (x1, y1, x2, y2), in_roi, True, ver.state, ver.reason, 240.0)
                    items.append(item)
                    if ver.state in ("confirmed", "uncertain"):
                        confirmed.append(item)
            return PerceptionFrameResult("yolo_local", self.model_path, self.device, 0, timestamp_s, items, confirmed, "Real local YOLO inference. Distances are simulated (uncalibrated monocular camera).", image_width=w, image_height=h)
        return self.generate_synthetic_sequence_frame(frame_index=3, timestamp_s=timestamp_s)

    def generate_synthetic_sequence_frame(self, scenario_key: str = "blind_curve_truck", frame_index: int = 0, timestamp_s: float = 0.0) -> PerceptionFrameResult:
        scenario_map = {
            "blind_curve_truck": ("truck", "stationary_vehicle", "CRITICAL", 240.0, (510, 260, 815, 490)),
            "village_pedestrian": ("person", "pedestrian_crossing", "HIGH", 205.0, (610, 310, 685, 515)),
            "animal_highway": ("cow", "animal_crossing", "HIGH", 255.0, (470, 325, 675, 490)),
            "wet_obstruction": ("truck", "road_obstruction", "CRITICAL", 230.0, (440, 340, 740, 505)),
        }
        label, haz_type, severity, station_m, bbox = scenario_map.get(scenario_key, scenario_map["blind_curve_truck"])
        conf_trace = [0.62, 0.44, 0.78, 0.91, 0.94, 0.88]
        conf = conf_trace[frame_index % len(conf_trace)]
        ver = self.verifier.process(Observation(101, haz_type, conf, timestamp_s, station_m, severity, True, True))
        main_item = DetectionItem(101, label, haz_type, conf, bbox, True, True, ver.state, ver.reason, station_m)
        bg_item = DetectionItem(204, "car", "stationary_vehicle", 0.81, (92, 330, 220, 420), False, False, "unverified", "Outside ROI / normal moving traffic (ignored as non-hazard).", 150.0)
        detections = [main_item, bg_item]
        confirmed = [d for d in detections if d.verification_state in ("confirmed", "uncertain")]
        return PerceptionFrameResult("synthetic_fallback", "synthetic-demo (install requirements-vision.txt for live YOLO)", self.device, frame_index, timestamp_s, detections, confirmed, "Clearly labelled synthetic fallback frame — distances are simulated.")
