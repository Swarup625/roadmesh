# RoadMesh Architecture

Pipeline: Roadside Camera → YOLO + ROI → 3-of-4 Temporal Verifier → 31-Byte Binary Semantic Packet (`CRC-16/CCITT`) → Cooperative LoRaMesh Simulator (`IN 865–867 MHz`) → Relevance & Freshness Filter → Physics-Based Speed Advisory (`d_stop = v·t_r + v² / 2μg`) → Dark 5-Tab Dashboard.
