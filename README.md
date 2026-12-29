# RoadMesh

**Reliability-Aware Semantic Cooperative Edge Intelligence for Proactive Speed Management on Rural Roads**

> *See beyond the line of sight. Communicate beyond cellular coverage.*

**Theme:** Safer Speeds on Rural Roads and Highways (Road Safety Hackathon 2027 — CoERS & RBG Labs, IIT Madras)  
**Developer:** Omm Swarup — B.Tech. EIE (NIT Rourkela) · B.S. Data Science (IIT Madras)

## Quick Start (Windows 10/11)

```powershell
cd D:\RoadMesh
pip install -r requirements.txt
# Optional live YOLO + OpenCV:
pip install -r requirements-vision.txt

python -m unittest discover -s tests -v
python experiments\run_benchmarks.py
python main.py
```

Open **http://127.0.0.1:8000** (or double-click `START_WINDOWS.bat`).

## Disclaimers
- Wireless links, vehicle kinematics, and stopping-distance advisories are **software simulations**, not physical RF measurements or validated for real-world driving.
- `CRC-16/CCITT` detects accidental corruption only — not cryptographic authentication.
- The 3-of-4 temporal reliability verifier is *PRISM-inspired*, distinct from the full PRISM framework.
- LoRa Time-on-Air figures are analytical estimates for India's **865–867 MHz ISM band**.
