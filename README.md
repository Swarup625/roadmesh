# RoadMesh: Semantic Edge Road Intelligence

> **See beyond the line of sight. Communicate beyond cellular coverage.**

**RoadMesh** is a reliability-aware, semantic cooperative edge intelligence prototype developed for the **Road Safety Hackathon 2027** (CoERS & RBG Labs, IIT Madras, in collaboration with PanIIT Odisha Summit 2027) under **Theme 1: Safer Speeds on Rural Roads and Highways**.

Instead of streaming heavy video to a cloud server that fails on cellular dead zones, a roadside edge node verifies hazards locally, compresses only the task-relevant safety state into a **31-byte binary packet**, and cooperatively relays it around blind curves over sub-GHz peer-to-peer LoRa (`IN 865–867 MHz`) so approaching vehicles receive early, physics-based speed advisories before entering line of sight.

- **Live Browser Demo (GitHub Pages):** https://swarup625.github.io/roadmesh/
- **Source Repository:** https://github.com/Swarup625/roadmesh
- **Pitch Deck:** [`docs/RoadMesh_Pitch_Deck_2027.pptx`](docs/RoadMesh_Pitch_Deck_2027.pptx)
- **Developer:** Omm Swarup — B.Tech. EIE, NIT Rourkela · B.S. Data Science and Applications, IIT Madras

---

## 1. Problem & Motivation

Rural roads, village approaches, and ghat highways frequently suffer from hidden hazards beyond a driver's line of sight:

- **Blind curves** with stalled or broken-down heavy vehicles.
- **Unexpected pedestrian and livestock crossings.**
- **Road obstructions** on wet, low-friction surfaces.
- **Nighttime, fog, and monsoon visibility loss** with poor or zero cellular coverage.

At **72 km/h** (`20 m/s`) with a `1.5 s` driver reaction time:
- On **dry asphalt** (`μ = 0.68`), modeled stopping distance is **~60 m** — already exceeding a typical **48 m** blind-curve sightline.
- On **wet asphalt** (`μ = 0.38`), modeled stopping distance climbs to **~84 m** — nearly double the available sightline.

Most road safety concepts focus on **post-crash SOS**. RoadMesh focuses on **proactive pre-curve warning lead time** and smooth speed reduction.

---

## 2. System Architecture

RoadMesh is organized as a **6-stage modular pipeline** where every component is independently testable and designed so physical sensors/radios can replace the simulated layer later:

```text
Roadside Camera / Rural Road Dataset / Synthetic Scenario
                         │
                         ▼
   [01] AI-Based Hazard Perception (YOLOv8 + OpenCV, ROI)
                         │
                         ▼
   [02] Reliability Gate (PRISM-inspired 3-of-4 verifier)
                         │
                         ▼
   [03] Semantic Hazard Encoder (31-byte binary + CRC-16)
                         │
                         ▼
   [04] Cooperative LoRaMesh Simulator (IN 865–867 MHz)
              ├── Direct Link:  Source ───────────────► Receiver
              └── Relay Link:   Source ─► Helper Relay ─► Receiver
                         │
                         ▼
   [05] Relevance & Freshness Filter (Road Twin + TTL)
                         │
                         ▼
   [06] Physics-Based Speed Advisory (d_stop = v·t_r + v²/2μg)
                         │
                         ▼
       Visual / Audible Warnings & 5-Tab Live Dashboard
```

---

## 3. Module Breakdown

### Module 1 — AI-Based Hazard Perception (`src/perception/detector.py`)
- Uses **Ultralytics YOLOv8 (`yolov8n.pt`)** + **OpenCV** with automatic CUDA GPU / CPU selection.
- Supports local image uploads, webcam/video inference, preloaded rural road datasets (`datasets/`), and a clearly labelled synthetic fallback when vision dependencies are not installed.
- Applies a configurable **road Region of Interest (ROI)** filter and tracks object IDs across frames.
- **Honesty note:** Uncalibrated monocular cameras cannot measure exact metre range; distances in the simulation are explicitly simulated.

### Module 2 — Reliability-Aware Verification (`src/reliability/verifier.py`)
- Lightweight **PRISM-inspired** sliding-window temporal verifier requiring **3 reliable observations in the last 4 frames** before confirming a hazard.
- Outputs explicit states: `unverified`, `uncertain` (precautionary alert for potentially serious hazards), `confirmed`, and `expired`.
- Prevents duplicate alert storms using `(hazard_type, station_bucket)` suppression.
- Clearly distinguished from the full [PRISM](https://github.com/Swarup625/PRISM) research framework (`arXiv:2611.18127`).

### Module 3 — Semantic Binary Protocol (`src/semantic/protocol.py`)
Encodes hazard state into a fixed **31-byte big-endian `struct` (`!BIBHbfBBHdHBBH`)** instead of sending raw images, JPEG frames, or verbose JSON:

| Offset | Field | Format | Bytes | Purpose |
|---:|---|---|---:|---|
| 0 | `version` | `uint8` | 1 | Protocol version (`1`) |
| 1 | `event_id` | `uint32` | 4 | Unique hazard event identifier |
| 5 | `hazard_type` | `uint8` | 1 | Encoded class (truck, pedestrian, animal, obstruction, etc.) |
| 6 | `road_id` | `uint16` | 2 | Corridor / road segment ID |
| 8 | `direction` | `int8` | 1 | Travel direction (`+1` / `-1` / `0`) |
| 9 | `hazard_station_m` | `float32` | 4 | Along-road hazard station in metres |
| 13 | `severity` | `uint8` | 1 | `LOW` / `CAUTION` / `HIGH` / `CRITICAL` |
| 14 | `verification_state` | `uint8` | 1 | `unverified` / `uncertain` / `confirmed` / `expired` |
| 15 | `confidence` | `uint16` | 2 | Scaled confidence (`0–10000`) |
| 17 | `timestamp` | `float64` | 8 | Event timestamp (seconds) |
| 25 | `ttl_seconds` | `uint16` | 2 | Time-to-live in milliseconds (`0–65535 ms`) |
| 27 | `hop_count` | `uint8` | 1 | Relay hop counter |
| 28 | `flags` | `uint8` | 1 | Bit flags |
| 29 | `crc16` | `uint16` | 2 | **CRC-16/CCITT** checksum |
| | **Total** | | **31** | **Fixed wire size** |

> **Integrity vs. Authentication:** `CRC-16/CCITT` detects **accidental transmission corruption only**. It is **not** cryptographic authentication. Field deployments require signed messages (e.g., `Ed25519` or `HMAC-SHA256`) plus monotonic nonces for replay protection.

### Module 4 — Cooperative LoRaMesh Simulator & ToA Model (`src/communication/`)
- **`simulator.py`**: Discrete-event simulator inspired by [LoRaMesh](https://github.com/Swarup625/LoRaMesh) modeling three nodes (**Source Node**, **Curve-Apex Helper Relay**, **Receiving Vehicle**) across three operating modes:
  - **Mode A — Local Only:** No wireless link; warns only inside local visibility (`~42–52 m`).
  - **Mode B — Direct LoRa:** Source broadcasts 31-byte packets directly (vulnerable to curve obstruction).
  - **Mode C — Cooperative:** Direct link plus Helper Relay forwarding when the direct link drops.
- **`lora_airtime.py`**: Analytical Semtech SX1262 **Time-on-Air (ToA)** calculator for **India's `865–867 MHz` ISM band** (`BW = 125 kHz`, `CR = 4/5`).
- **Why raw peer-to-peer LoRa instead of LoRaWAN?**
  - No gateway or cloud network-server dependency on rural blind curves.
  - Event-driven alerts fire only on verified hazard state changes — never continuous video or 1 Hz JSON.
  - At a conservative **1% duty cycle**, a 31-byte packet still supports **500 alerts/hr (SF7)** or **145 alerts/hr (SF9)**.

### Module 5 — Hazard Relevance & Road Digital Twin (`src/simulation/`)
- Maintains vehicle position, road geometry, direction, speed, friction, visibility, and active hazards.
- Drops alerts that are **expired (TTL)**, from **another road**, for **opposing traffic**, **already passed**, or **duplicates**.
- Supports **4 rural scenarios**:
  1. `blind_curve_truck` — Stationary truck beyond a blind curve.
  2. `village_pedestrian` — Pedestrian crossing a village road.
  3. `animal_highway` — Cattle crossing a rural highway.
  4. `wet_obstruction` — Road obstruction on a wet, low-friction surface.

### Module 6 — Physics-Based Speed Advisory (`src/risk/advisory.py`)
Interpretable stopping-distance equation:

$$d_{\text{stop}} = v \cdot t_{\text{reaction}} + \frac{v^2}{2 \mu g}$$

- Solves the quadratic equation for **theoretical advisory speed** within `hazard_distance - safety_buffer`.
- Includes separate profiles for **Passenger Car**, **Two-Wheeler**, and **Heavy Truck**.
- Outputs risk states: `No valid warning`, `Caution`, `High risk`, and `Critical`.
- **Safety disclaimer:** Experimental, simplified advisory model only. Absence of a warning does **not** confirm the road is safe. Never use for real-world driving decisions.

---

## 4. Interactive 5-Tab Web Dashboard

Built with **FastAPI** + vanilla **HTML/CSS/JavaScript** (warm ivory & deep forest editorial theme, Light/Dark mode toggle, collapsible sidebar):

1. **Live Simulation** — Interactive **3D U-curve ghat corridor** (drag to orbit), animated approaching vehicle, moving pedestrian/cow hazards, wet rain effect, roadside solar VMS board, live sightline & wireless arcs, 6 single-row KPI cards, and audible alert toggle.
2. **AI Perception Lab** — Auto-runs live **YOLOv8** across 4 rural road dataset images (or your own uploaded image), showing bounding boxes, confidence, ROI status, 4-frame PRISM-inspired verifier window, and live **31-byte hex payload**.
3. **Comms Monitor** — Animated HiDPI cooperative topology, live packet event log, semantic payload comparison table, and interactive **IN865 LoRa ToA calculator**.
4. **Evaluation Lab** — Reproducible `n = 10,800` trial KPIs, aggregated comparison table, and click-to-enlarge benchmark plots.
5. **Architecture** — Inline SVG system block diagrams, full 31-byte packet structure strip, safety disclaimers, and hardware deployment roadmap.

> The public [GitHub Pages demo](https://swarup625.github.io/roadmesh/) runs 100% client-side using precomputed real YOLOv8 detections, dataset images, and benchmark JSON via `gh_pages/static/pages_shim.js`.

---

## 5. Experimental Evaluation (`n = 10,800` Deterministic Trials)

Generated by `experiments/run_benchmarks.py` across **4 scenarios × 3 communication modes × 3 channel conditions × 300 deterministic random seeds** (`10,800` total trials). All wireless channels are **configured simulation assumptions**, not physical RF measurements.

### Cooperative vs. Direct vs. Local Warning Performance

| Channel (Direct / Relay PDR) | Mode | Alert Delivery Rate | Avg. First Warning Dist. | Lead-Time Gain vs. Local | Avg. Latency | Avg. TX / Trial |
|---|---|---:|---:|---:|---:|---:|
| **Clear** (92% / 90%) | Direct | 100.0% | 217.1 m | +9.05 s | 410 ms | — |
| **Clear** (92% / 90%) | **Cooperative** | **100.0%** | **217.5 m** | **+9.07 s** | **389 ms** | — |
| **Obstructed** (35% / 88%) | Direct | 86.0% | 178.7 m | +7.01 s | 1,307 ms | 2.55 tx |
| **Obstructed** (35% / 88%) | **Cooperative** | **100.0%** | **209.5 m** | **+8.65 s** | **811 ms** | **2.22 tx** |
| **Severe** (10% / 70%) | Direct | 36.7% | 99.1 m | +2.78 s | 1,864 ms | 4.19 tx |
| **Severe** (10% / 70%) | **Cooperative** | **97.3%** | **193.1 m** | **+7.78 s** | **1,469 ms** | **3.17 tx** |
| *Baseline* | *Local Only* | — | *46.8 m* | *0.00 s* | — | — |

### Semantic Compression Efficiency (Programmatically Computed)

| Representation | Payload Size | Reduction vs. Raw / Baseline | Compression Ratio |
|---|---:|---:|---:|
| **Binary Semantic Packet** | **31 B** | — | **1.0×** |
| JSON Hazard Event | 245 B | 87.3% smaller | 7.9× |
| Synthetic 720p JPEG | 17,284 B | 99.82% smaller | 557.5× |
| Raw 720p RGB Image | 2,764,800 B | 99.9989% smaller | 89,187× |

### Analytical IN865 LoRa Time-on-Air (`BW = 125 kHz`, `CR = 4/5`, `31 B`)

| Spreading Factor | 31 B ToA | 1% Duty-Cycle Quiet | Max Alerts / Hour |
|---|---:|---:|---:|
| **SF7** (short hop) | 71.9 ms | 7.1 s | 500 |
| **SF8** (medium hop) | 133.6 ms | 13.2 s | 269 |
| **SF9** (sim default) | 246.8 ms | 24.4 s | 145 |
| **SF10** | 452.6 ms | — | — |
| **SF11** | 905.2 ms | — | — |
| **SF12** (extreme) | 1,810.4 ms | 179.2 s | 19 |

*At SF9, the 31 B binary packet (`246.8 ms`) is **4.9× faster on air** than the equivalent 245 B JSON message (`1,209.3 ms`).*

### Sample Local YOLOv8 Detections (`datasets/`, CPU)

| Image | Detected Classes (Confidence) | ROI Status |
|---|---|---|
| `test_rural_highway_truck.jpg` | `truck` (95%), `car` (76%) | In ROI |
| `02_animal_highway.jpg` | `cow` (92%), `cow` (90%) | In ROI |
| `03_village_pedestrian.jpg` | `person` (90%) | In ROI |
| `04_wet_road_hazard.jpg` | `car` (90%), `motorcycle` (89%) | In ROI |

### Exported Evaluation Artifacts (`results/`)
- `trials_raw.csv` — All 10,800 individual trial records.
- `benchmark_aggregated.csv` — Grouped metrics by scenario, mode, and channel.
- `benchmark_summary.json` — Machine-readable summary powering the dashboard.
- `pdr_comparison.png`, `warning_distance_comparison.png`, `lead_time_by_scenario.png`, `semantic_efficiency.png`.

---

## 6. Quickstart (Windows 10/11)

### Option A — One-Click Launch
Double-click `START_WINDOWS.bat` in the project root to start the local FastAPI server and open `http://127.0.0.1:8000`.

### Option B — Manual Setup
```powershell
git clone https://github.com/Swarup625/roadmesh.git
cd roadmesh

# 1. Core dependencies (offline simulator, API, dashboard, benchmarks)
pip install -r requirements.txt

# 2. Optional: live local YOLOv8 + OpenCV perception
pip install -r requirements-vision.txt

# 3. Launch the web dashboard
python main.py
```

Open **http://127.0.0.1:8000** in your browser.

### Run Unit & Integration Tests
Uses Python's built-in `unittest` (no `pytest` required):
```powershell
python -m unittest discover -s tests -v
```
All **14/14** unit & integration tests pass offline.

### Reproduce the 10,800-Trial Benchmark
```powershell
python experiments/run_benchmarks.py
```

### Rebuild the Pitch Deck
```powershell
python scripts/build_pitch_deck.py
```

---

## 7. Repository Structure

```text
RoadMesh/
├── README.md
├── START_WINDOWS.bat              # Windows launcher
├── main.py                        # FastAPI server entrypoint
├── requirements.txt               # Core runtime dependencies
├── requirements-vision.txt        # Optional YOLOv8 + OpenCV deps
├── config/
│   └── config.yaml                # Default scenario, LoRa & risk config
├── src/
│   ├── perception/detector.py     # YOLOv8 + OpenCV + ROI + fallback
│   ├── reliability/verifier.py    # 3-of-4 PRISM-inspired verifier
│   ├── semantic/protocol.py       # 31-byte binary encoder + CRC-16
│   ├── communication/
│   │   ├── simulator.py           # Discrete-event LoRaMesh simulator
│   │   └── lora_airtime.py        # Analytical IN865 SX1262 ToA model
│   ├── simulation/
│   │   ├── scenarios.py           # 4 rural hazard scenarios
│   │   └── runner.py              # Corridor digital twin + trial runner
│   ├── risk/advisory.py           # Stopping-distance advisory solver
│   └── api/app.py                 # FastAPI REST endpoints
├── frontend/                      # 5-tab dashboard (HTML/CSS/JS)
├── gh_pages/                      # Static client-side GitHub Pages build
├── datasets/                      # 4 rural road sample test images
├── experiments/run_benchmarks.py  # 10,800-trial Monte Carlo harness
├── results/                       # CSVs, summary JSON & benchmark plots
├── scripts/build_pitch_deck.py    # PPTX generator script
├── tests/test_roadmesh.py         # 14 unit & integration tests
└── docs/
    ├── architecture.md
    ├── proposal.md
    ├── demo_script.md
    ├── hardware_roadmap.md
    └── RoadMesh_Pitch_Deck_2027.pptx
```

---

## 8. Future Hardware Deployment Roadmap

| Component | Target Hardware | Role |
|---|---|---|
| **Source Node** | Raspberry Pi 5 + USB Camera | Edge YOLOv8 inference + 31-byte TX |
| **Relay Node** | ESP32 + Solar Panel | Curve-apex mesh forwarder |
| **Sub-GHz Radio** | EBYTE E22 SX1262 | Peer-to-peer `IN 865–867 MHz` link |
| **Position / IMU** | NEO-6M GPS + MPU6050 | Node location & tilt/health telemetry |
| **Roadside Sign** | Solar Amber LED VMS Board | Phase-1 universal driver alert |

### 3-Phase Rollout
1. **Phase 1 — Black-Spot Pilot:** Source + Apex Relay + Solar Amber LED Sign (warns every approaching driver immediately — **zero in-car OBU required**).
2. **Phase 2 — Corridor Scaling:** Chain relays across ghat hairpins, village crossings, and wildlife zones with **no 4G/5G SIM bills or cloud GPUs**.
3. **Phase 3 — Vehicle Integration:** Low-cost ESP32 OLED/buzzer OBUs or companion mobile alerts.

Pilot KPIs: **warning lead time**, **packet delivery ratio**, **false-alert rate**, and **measured pre-curve speed reduction**.

---

## 9. Security, Privacy & Limitations

- **Simulation vs. Physical RF:** All wireless PDRs, latencies, and vehicle kinematics are software simulations, not hardware-measured RF trials.
- **Integrity vs. Authentication:** `CRC-16/CCITT` catches accidental corruption only. Field deployment requires cryptographic signing (`Ed25519` / `HMAC-SHA256`) and replay protection.
- **Distance Calibration:** Uncalibrated monocular cameras do not yield exact metre ranges; field calibration is required before road deployment.
- **Privacy by Design:** Edge-only inference discards raw video locally — no faces, license plates, or video streams are transmitted.
- **Regulatory & Safety Compliance:** WPC `IN 865–867 MHz` duty-cycle/power compliance, closed-track validation, and human-factors testing are mandatory prior to any public-road trial.
- **Advisory Only:** Do **not** use this unvalidated prototype for real-world driving decisions.

---

## 10. Prior Research Context & Licenses

- **Cooperative mesh inspiration:** [Swarup625/LoRaMesh](https://github.com/Swarup625/LoRaMesh) (novel open-source LoRaMesh IoT testbed).
- **Reliability verification inspiration:** [Swarup625/PRISM](https://github.com/Swarup625/PRISM) (`arXiv:2611.18127`). RoadMesh uses a lightweight 3-of-4 temporal verifier distinct from the full PRISM framework.
- **Third-party stack:** Python 3.11 (PSF), FastAPI / Uvicorn (MIT / BSD), NumPy / Pandas / Matplotlib (BSD), Ultralytics YOLOv8 (AGPL-3.0), OpenCV (Apache-2.0).

---

*Built for the **Road Safety Hackathon 2027** — CoERS & RBG Labs, IIT Madras.*
