"""RoadMesh FastAPI application serving REST endpoints and the web dashboard."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.semantic.protocol import (
    PACKET_SIZE_BYTES, SemanticHazardEvent, compare_payload_sizes,
    encode_hazard_packet, decode_hazard_packet, packet_to_hex,
)
from src.communication.lora_airtime import compute_lora_time_on_air
from src.communication.simulator import CHANNEL_PRESETS
from src.simulation.scenarios import SCENARIOS
from src.simulation.runner import SimulationRunner
from src.risk.advisory import VEHICLE_PROFILES, evaluate_speed_advisory
from src.perception.detector import HazardPerceptionPipeline

ROOT_DIR = Path(__file__).resolve().parents[2]
FRONTEND_DIR = ROOT_DIR / "frontend"
RESULTS_DIR = ROOT_DIR / "results"
DATASETS_DIR = ROOT_DIR / "datasets"

app = FastAPI(title="RoadMesh API", description="Reliability-Aware Semantic Cooperative Edge Intelligence", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

sim_runner = SimulationRunner()
perception_pipeline = HazardPerceptionPipeline()


class SimulationRequest(BaseModel):
    scenario: str = "blind_curve_truck"
    mode: str = "cooperative"
    channel: str = "obstructed"
    seed: int = 42
    direct_pdr: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    relay_pdr: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    vehicle_speed_kmh: Optional[float] = Field(default=None, ge=10.0, le=140.0)
    reaction_time_s: Optional[float] = Field(default=None, ge=0.4, le=4.0)
    vehicle_profile: str = "car"
    num_helpers: int = Field(default=1, ge=1, le=3)


class AirtimeRequest(BaseModel):
    payload_bytes: int = Field(default=PACKET_SIZE_BYTES, ge=1, le=255)
    spreading_factor: int = Field(default=9, ge=7, le=12)
    bandwidth_hz: int = 125000
    coding_rate: int = Field(default=1, ge=1, le=4)


class AdvisoryRequest(BaseModel):
    current_speed_kmh: float = Field(default=72.0, ge=0.0, le=160.0)
    hazard_distance_m: Optional[float] = Field(default=120.0, ge=0.0, le=1000.0)
    road_friction_mu: float = Field(default=0.68, ge=0.15, le=1.0)
    reaction_time_s: Optional[float] = Field(default=1.5, ge=0.4, le=4.0)
    posted_speed_limit_kmh: float = Field(default=60.0, ge=20.0, le=120.0)
    vehicle_profile: str = "car"


class PerceptionDemoRequest(BaseModel):
    scenario: str = "blind_curve_truck"
    frame_index: int = Field(default=0, ge=0, le=20)
    reset: bool = False


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {"status": "ok", "project": "RoadMesh", "mode": "simulation", "packet_size_bytes": PACKET_SIZE_BYTES, "perception": perception_pipeline.runtime_status(), "benchmarks_available": (RESULTS_DIR / "benchmark_summary.json").exists()}


@app.get("/api/metadata")
def metadata() -> Dict[str, Any]:
    return {
        "scenarios": [sc.to_dict() for sc in SCENARIOS.values()],
        "channels": {k: {"name": v.name, "direct_pdr": v.direct_pdr, "relay_hop_pdr": v.relay_hop_pdr, "base_latency_ms": v.base_latency_ms} for k, v in CHANNEL_PRESETS.items()},
        "vehicle_profiles": VEHICLE_PROFILES,
        "packet_size_bytes": PACKET_SIZE_BYTES,
        "perception_status": perception_pipeline.runtime_status(),
    }


@app.post("/api/simulate")
def simulate(req: SimulationRequest) -> Dict[str, Any]:
    try:
        return sim_runner.run_trial(
            scenario_key=req.scenario, mode=req.mode, channel_name=req.channel, seed=req.seed,
            direct_pdr_override=req.direct_pdr, relay_pdr_override=req.relay_pdr,
            vehicle_speed_kmh=req.vehicle_speed_kmh, reaction_time_s=req.reaction_time_s,
            vehicle_profile=req.vehicle_profile, num_helpers=req.num_helpers, include_timeline=True,
        )
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/semantic/compare")
def semantic_compare(scenario: str = "blind_curve_truck") -> Dict[str, Any]:
    sc = SCENARIOS.get(scenario, SCENARIOS["blind_curve_truck"])
    event = SemanticHazardEvent(1, sc.hazard_type, sc.road_id, sc.direction, sc.hazard_station_m, sc.severity, sc.confidence, 1.25, sc.ttl_seconds, "confirmed")
    comp = compare_payload_sizes(event)
    raw = encode_hazard_packet(event)
    comp["decoded_event"] = decode_hazard_packet(raw).to_json_dict()
    comp["airtime_sf7_ms"] = compute_lora_time_on_air(len(raw), spreading_factor=7).time_on_air_ms
    comp["airtime_sf9_ms"] = compute_lora_time_on_air(len(raw), spreading_factor=9).time_on_air_ms
    comp["airtime_sf12_ms"] = compute_lora_time_on_air(len(raw), spreading_factor=12).time_on_air_ms
    comp["security_note"] = "CRC-16/CCITT detects accidental transmission corruption only; it is NOT cryptographic authentication."
    return comp


@app.post("/api/lora/airtime")
def lora_airtime(req: AirtimeRequest) -> Dict[str, Any]:
    return compute_lora_time_on_air(req.payload_bytes, req.spreading_factor, req.bandwidth_hz, req.coding_rate).to_dict()


@app.post("/api/advisory")
def speed_advisory(req: AdvisoryRequest) -> Dict[str, Any]:
    return evaluate_speed_advisory(req.current_speed_kmh, req.hazard_distance_m, req.hazard_distance_m is not None, req.road_friction_mu, req.reaction_time_s, posted_speed_limit_kmh=req.posted_speed_limit_kmh, vehicle_profile=req.vehicle_profile).to_dict()


@app.post("/api/perception/step")
def perception_step(req: PerceptionDemoRequest) -> Dict[str, Any]:
    if req.reset or req.frame_index == 0:
        perception_pipeline.verifier.reset()
    res = perception_pipeline.generate_synthetic_sequence_frame(req.scenario, req.frame_index, round(req.frame_index * 0.25, 2))
    payload = res.to_dict()
    if res.confirmed_hazards:
        h = res.confirmed_hazards[0]
        evt = SemanticHazardEvent(900 + req.frame_index, h.hazard_type, 1, 1, h.simulated_station_m, "CRITICAL" if h.hazard_type in ("stationary_vehicle", "road_obstruction") else "HIGH", h.confidence, round(req.frame_index * 0.25, 2), 10.0, h.verification_state)
        pkt = encode_hazard_packet(evt)
        payload["encoded_packet"] = {"size_bytes": len(pkt), "hex": packet_to_hex(pkt)}
    else:
        payload["encoded_packet"] = None
    return payload


@app.post("/api/perception/upload")
async def perception_upload(request: Request) -> Dict[str, Any]:
    data = await request.body()
    if not data:
        raise HTTPException(status_code=400, detail="Empty image payload.")
    try:
        res = perception_pipeline.detect_image_bytes(data, timestamp_s=1.0)
        payload = res.to_dict()
        if res.confirmed_hazards:
            h = max(res.confirmed_hazards, key=lambda x: x.confidence)
            evt = SemanticHazardEvent(
                950, h.hazard_type, 1, 1, h.simulated_station_m,
                "CRITICAL" if h.hazard_type in ("stationary_vehicle", "road_obstruction") else "HIGH",
                h.confidence, 1.0, 10.0, h.verification_state,
            )
            pkt = encode_hazard_packet(evt)
            payload["encoded_packet"] = {"size_bytes": len(pkt), "hex": packet_to_hex(pkt)}
        else:
            payload["encoded_packet"] = None
        return payload
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/perception/dataset")
def perception_dataset_list() -> Dict[str, Any]:
    allowed = {".jpg", ".jpeg", ".png", ".webp"}
    files = sorted([p.name for p in DATASETS_DIR.iterdir() if p.is_file() and p.suffix.lower() in allowed]) if DATASETS_DIR.exists() else []
    return {"images": files, "count": len(files)}


@app.get("/api/perception/dataset/{filename}")
def perception_dataset_image(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    target = DATASETS_DIR / safe_name
    if not target.exists() or target.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise HTTPException(status_code=404, detail="Dataset image not found.")
    return FileResponse(target)


@app.post("/api/perception/dataset/{filename}")
def perception_dataset_infer(filename: str, frame_index: int = 0) -> Dict[str, Any]:
    safe_name = Path(filename).name
    target = DATASETS_DIR / safe_name
    if not target.exists() or target.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise HTTPException(status_code=404, detail="Dataset image not found.")
    data = target.read_bytes()
    res = perception_pipeline.detect_image_bytes(data, timestamp_s=round(frame_index * 0.25, 2))
    payload = res.to_dict()
    payload["dataset_file"] = safe_name
    payload["frame_index"] = frame_index
    payload["image_url"] = f"/api/perception/dataset/{safe_name}"
    if res.confirmed_hazards:
        h = max(res.confirmed_hazards, key=lambda x: x.confidence)
        evt = SemanticHazardEvent(
            950 + (frame_index % 40), h.hazard_type, 1, 1, h.simulated_station_m,
            "CRITICAL" if h.hazard_type in ("stationary_vehicle", "road_obstruction") else "HIGH",
            h.confidence, round(frame_index * 0.25, 2), 10.0, h.verification_state,
        )
        pkt = encode_hazard_packet(evt)
        payload["encoded_packet"] = {"size_bytes": len(pkt), "hex": packet_to_hex(pkt)}
    else:
        payload["encoded_packet"] = None
    return payload


@app.get("/api/benchmarks/summary")
def benchmarks_summary() -> JSONResponse:
    summary_path = RESULTS_DIR / "benchmark_summary.json"
    if not summary_path.exists():
        return JSONResponse(status_code=404, content={"error": "Benchmark summary not generated yet."})
    return JSONResponse(content=json.loads(summary_path.read_text(encoding="utf-8")))


@app.get("/api/results/{filename}")
def get_result_file(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    target = RESULTS_DIR / safe_name
    if target.suffix.lower() not in {".png", ".csv", ".json"} or not target.exists():
        raise HTTPException(status_code=404, detail="Result file not found.")
    return FileResponse(target)


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Dashboard frontend not found.")
    return FileResponse(index_file)
