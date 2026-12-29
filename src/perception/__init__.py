"""AI-based hazard perception module (YOLO + OpenCV + synthetic fallback)."""
from .detector import DetectionItem, PerceptionFrameResult, HazardPerceptionPipeline

__all__ = ["DetectionItem", "PerceptionFrameResult", "HazardPerceptionPipeline"]
