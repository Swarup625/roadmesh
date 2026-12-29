"""Reproducible Monte Carlo benchmark suite for RoadMesh."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.simulation.scenarios import SCENARIOS
from src.simulation.runner import SimulationRunner
from src.semantic.protocol import SemanticHazardEvent, compare_payload_sizes
from src.communication.lora_airtime import compute_lora_time_on_air
from src.communication.simulator import CHANNEL_PRESETS
from src.risk.advisory import evaluate_speed_advisory
from src.reliability.verifier import Observation, ReliabilityVerifier

RESULTS_DIR = ROOT_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
MODES = ["local", "direct", "cooperative"]
CHANNELS = ["clear", "obstructed", "severe"]
SEEDS_PER_CONFIG = 300


def _apply_plot_style() -> None:
    plt.rcParams.update({
        "figure.facecolor": "#fffdf9",
        "axes.facecolor": "#fffdf9",
        "axes.edgecolor": "#cbd5e1",
        "axes.labelcolor": "#1c211e",
        "text.color": "#1c211e",
        "xtick.color": "#334155",
        "ytick.color": "#334155",
        "grid.color": "#e2e8f0",
        "grid.alpha": 0.9,
        "font.size": 9.5,
    })


def run_monte_carlo() -> pd.DataFrame:
    runner = SimulationRunner()
    rows: List[Dict[str, Any]] = []
    for sc_key in SCENARIOS:
        for ch_name in CHANNELS:
            for mode in MODES:
                for seed in range(SEEDS_PER_CONFIG):
                    m = runner.run_trial(sc_key, mode=mode, channel_name=ch_name, seed=seed, include_timeline=False)["metrics"]
                    rows.append({
                        "scenario": sc_key, "channel": ch_name, "mode": mode, "seed": seed,
                        "delivered": int(m["delivered"]), "delivery_route": m["delivery_route"] or "none",
                        "latency_ms": m["latency_ms"] if m["latency_ms"] is not None else np.nan,
                        "transmissions": m["transmissions"], "bytes_transmitted": m["bytes_transmitted"],
                        "duplicates_rejected": m["duplicates_rejected"],
                        "first_warning_distance_m": m["first_warning_distance_m"],
                        "first_warning_time_s": m["first_warning_time_s"],
                        "additional_lead_time_s": m["additional_lead_time_s"],
                        "additional_warning_distance_m": m["additional_warning_distance_m"],
                        "warned_before_local": int(m["warned_before_local"]),
                        "warned_before_stop_threshold": int(m["warned_before_stop_threshold"]),
                        "initial_margin_m": m["initial_margin_m"],
                    })
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS_DIR / "trials_raw.csv", index=False)
    return df


def aggregate_results(df: pd.DataFrame) -> pd.DataFrame:
    agg = df.groupby(["scenario", "channel", "mode"], as_index=False).agg(
        trials=("seed", "count"), pdr=("delivered", "mean"),
        warned_before_local_rate=("warned_before_local", "mean"),
        stop_threshold_success_rate=("warned_before_stop_threshold", "mean"),
        mean_warning_distance_m=("first_warning_distance_m", "mean"),
        mean_additional_lead_time_s=("additional_lead_time_s", "mean"),
        mean_latency_ms=("latency_ms", "mean"),
        p95_latency_ms=("latency_ms", lambda s: float(np.nanpercentile(s, 95)) if s.notna().any() else np.nan),
        mean_transmissions=("transmissions", "mean"),
        mean_bytes_tx=("bytes_transmitted", "mean"),
        mean_margin_m=("initial_margin_m", "mean"),
    )
    agg.to_csv(RESULTS_DIR / "benchmark_aggregated.csv", index=False)
    return agg


def run_semantic_experiment() -> Dict[str, Any]:
    event = SemanticHazardEvent(1, "stationary_vehicle", 1, 1, 240.0, "CRITICAL", 0.94, 1.25, 14.0, "confirmed")
    comp = compare_payload_sizes(event)
    bin_b, json_b, jpeg_b = comp["binary_semantic"]["bytes"], comp["json_semantic"]["bytes"], comp["jpeg_image"]["bytes"]
    comp["airtime_analysis_sf9_bw125"] = {
        "binary_ms": compute_lora_time_on_air(bin_b, 9, 125000).time_on_air_ms,
        "json_ms": compute_lora_time_on_air(json_b, 9, 125000).time_on_air_ms,
        "jpeg_note": f"JPEG ({jpeg_b}B) exceeds single LoRa 255B PHY frame; requires >{int(np.ceil(jpeg_b / 240))} fragmented frames.",
    }
    comp["sf_sweep_binary"] = [compute_lora_time_on_air(bin_b, sf, 125000).to_dict() for sf in (7, 8, 9, 10, 11, 12)]
    return comp


def run_reliability_demo() -> Dict[str, Any]:
    obs_list = [
        Observation(1, "animal_crossing", 0.72, 0.0, 200.0, "HIGH", True, True),
        Observation(1, "animal_crossing", 0.25, 0.25, 200.0, "HIGH", True, True),
        Observation(1, "animal_crossing", 0.20, 0.50, 200.0, "HIGH", True, True),
        Observation(2, "stationary_vehicle", 0.68, 1.0, 240.0, "CRITICAL", True, True),
        Observation(2, "stationary_vehicle", 0.45, 1.25, 240.0, "CRITICAL", True, True),
        Observation(2, "stationary_vehicle", 0.84, 1.50, 240.0, "CRITICAL", True, True),
        Observation(2, "stationary_vehicle", 0.92, 1.75, 240.0, "CRITICAL", True, True),
        Observation(2, "stationary_vehicle", 0.95, 2.00, 240.0, "CRITICAL", True, True),
    ]
    metrics = ReliabilityVerifier(window_size=4, min_hits=3, confirm_confidence=0.55).evaluate_sequence(obs_list, [False, False, False, True, True, True, True, True])
    metrics["label"] = "Synthetic labelled sequence (not empirical real-world accuracy)"
    return metrics


def run_risk_sensitivity() -> List[Dict[str, Any]]:
    rows = []
    for speed in (40, 50, 60, 70, 80, 90):
        for mu_label, mu in (("dry_0.68", 0.68), ("wet_0.38", 0.38)):
            adv = evaluate_speed_advisory(speed, 150.0, True, mu, 1.5, posted_speed_limit_kmh=60.0)
            rows.append({"speed_kmh": speed, "surface": mu_label, "stopping_distance_m": adv.stopping_distance_m, "margin_at_150m": adv.remaining_margin_m, "advisory_speed_kmh": adv.advisory_speed_kmh, "risk_level": adv.risk_level})
    return rows


def generate_plots(df: pd.DataFrame, sem: Dict[str, Any]) -> None:
    _apply_plot_style()
    colors = {"local": "#94a3b8", "direct": "#c85a32", "cooperative": "#1b4332"}
    x = np.arange(len(CHANNELS))

    # Plot 1: Warning Distance
    fig, ax = plt.subplots(figsize=(8.6, 4.9), dpi=160)
    by_ch = df.groupby(["channel", "mode"])["first_warning_distance_m"].mean().unstack().reindex(CHANNELS)[MODES]
    for idx, mode in enumerate(MODES):
        bars = ax.bar(x + (idx - 1) * 0.25, by_ch[mode], width=0.25, label=mode.capitalize(), color=colors[mode])
        for b in bars:
            h = b.get_height()
            ax.text(b.get_x() + b.get_width() / 2, h + 4.5, f"{h:.0f}m", ha="center", va="bottom", fontsize=7.8, color="#334155")
    ax.set_xticks(x); ax.set_xticklabels([c.capitalize() for c in CHANNELS])
    ax.set_ylim(0, float(by_ch.max().max()) * 1.24)
    ax.set_ylabel("Mean First Warning Distance (m)")
    ax.set_title("Experiment 1: Early Warning Distance (Simulation, n=10,800 trials)", pad=14, fontweight="bold", color="#1b4332")
    ax.grid(axis="y", linestyle="--"); ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, ncol=3, loc="upper right", bbox_to_anchor=(1.0, 1.0))
    fig.tight_layout(pad=1.4); fig.savefig(RESULTS_DIR / "warning_distance_comparison.png"); plt.close(fig)

    # Plot 2: PDR Comparison
    fig, ax = plt.subplots(figsize=(8.6, 4.9), dpi=160)
    pdr = df[df["mode"].isin(["direct", "cooperative"])].groupby(["channel", "mode"])["delivered"].mean().unstack().reindex(CHANNELS)[["direct", "cooperative"]] * 100.0
    b1 = ax.bar(x - 0.16, pdr["direct"], width=0.31, label="Direct Only", color=colors["direct"])
    b2 = ax.bar(x + 0.16, pdr["cooperative"], width=0.31, label="Cooperative (1 Relay)", color=colors["cooperative"])
    for b in list(b1) + list(b2):
        h = b.get_height()
        ax.text(b.get_x() + b.get_width() / 2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color="#1c211e")
    ax.set_xticks(x); ax.set_xticklabels([c.capitalize() for c in CHANNELS])
    ax.set_ylim(0, 122)
    ax.set_ylabel("Hazard Alert Delivery Rate (%)")
    ax.set_title("Experiment 2: Delivery Reliability Across Assumed Channels", pad=14, fontweight="bold", color="#1b4332")
    ax.grid(axis="y", linestyle="--"); ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, ncol=2, loc="upper right")
    fig.tight_layout(pad=1.4); fig.savefig(RESULTS_DIR / "pdr_comparison.png"); plt.close(fig)

    # Plot 3: Lead-Time Gain by Scenario (Obstructed)
    fig, ax = plt.subplots(figsize=(8.8, 4.9), dpi=160)
    lead = df[(df["channel"] == "obstructed") & (df["mode"].isin(["direct", "cooperative"]))].groupby(["scenario", "mode"])["additional_lead_time_s"].mean().unstack()[["direct", "cooperative"]]
    xs = np.arange(len(lead.index))
    short_labels = {
        "animal_highway": "Animal\nHighway",
        "blind_curve_truck": "Blind Curve\nTruck",
        "village_pedestrian": "Village\nPedestrian",
        "wet_obstruction": "Wet Road\nObstruction",
    }
    b1 = ax.bar(xs - 0.17, lead["direct"], width=0.33, label="Direct Only", color=colors["direct"])
    b2 = ax.bar(xs + 0.17, lead["cooperative"], width=0.33, label="Cooperative", color=colors["cooperative"])
    for b in list(b1) + list(b2):
        h = b.get_height()
        ax.text(b.get_x() + b.get_width() / 2, h + 0.25, f"+{h:.1f}s", ha="center", va="bottom", fontsize=7.8, color="#334155")
    ax.set_xticks(xs); ax.set_xticklabels([short_labels.get(k, k) for k in lead.index], fontsize=9)
    ax.set_ylim(0, float(lead.max().max()) * 1.26)
    ax.set_ylabel("Additional Lead Time vs Local (s)")
    ax.set_title("Experiment 1b: Lead-Time Gain Over Local (Obstructed Channel)", pad=14, fontweight="bold", color="#1b4332")
    ax.grid(axis="y", linestyle="--"); ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, ncol=2, loc="upper right")
    fig.tight_layout(pad=1.4); fig.savefig(RESULTS_DIR / "lead_time_by_scenario.png"); plt.close(fig)

    # Plot 4: Semantic Payload Efficiency (log scale with wide headroom)
    fig, ax = plt.subplots(figsize=(8.6, 4.9), dpi=160)
    names = ["Binary\nSemantic", "JSON\nEvent", "720p JPEG\n(Synthetic)", "720p Raw\nRGB"]
    vals = [sem["binary_semantic"]["bytes"], sem["json_semantic"]["bytes"], sem["jpeg_image"]["bytes"], sem["raw_rgb_image"]["bytes"]]
    bars = ax.bar(names, vals, color=["#1b4332", "#16325c", "#c85a32", "#94a3b8"], width=0.56)
    ax.set_yscale("log"); ax.set_ylim(8, 35_000_000)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v * 1.65, f"{v:,} B", ha="center", va="bottom", fontsize=9, fontweight="bold", color="#1c211e")
    ax.set_ylabel("Payload Size (Bytes, log scale)")
    ax.set_title("Experiment 3: Semantic Compression Efficiency", pad=14, fontweight="bold", color="#1b4332")
    ax.grid(axis="y", linestyle="--"); ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
    fig.tight_layout(pad=1.4); fig.savefig(RESULTS_DIR / "semantic_efficiency.png"); plt.close(fig)


def main() -> None:
    df = run_monte_carlo()
    agg = aggregate_results(df)
    sem = run_semantic_experiment()
    rel = run_reliability_demo()
    risk = run_risk_sensitivity()
    generate_plots(df, sem)
    by_mode_channel = df.groupby(["channel", "mode"], as_index=False).agg(
        pdr=("delivered", "mean"), warned_before_local_rate=("warned_before_local", "mean"),
        stop_threshold_success_rate=("warned_before_stop_threshold", "mean"),
        mean_warning_distance_m=("first_warning_distance_m", "mean"),
        mean_additional_lead_time_s=("additional_lead_time_s", "mean"),
        mean_latency_ms=("latency_ms", "mean"), mean_transmissions=("transmissions", "mean"),
    ).replace({np.nan: None}).to_dict(orient="records")
    summary = {
        "note": "All wireless and vehicle metrics are deterministic software simulation results, not hardware field measurements.",
        "config": {"scenarios": list(SCENARIOS.keys()), "modes": MODES, "channels": {k: {"direct_pdr": CHANNEL_PRESETS[k].direct_pdr, "relay_hop_pdr": CHANNEL_PRESETS[k].relay_hop_pdr} for k in CHANNELS}, "seeds_per_config": SEEDS_PER_CONFIG, "total_trials": int(len(df))},
        "by_channel_mode": by_mode_channel, "aggregated_rows": agg.replace({np.nan: None}).to_dict(orient="records"),
        "semantic_efficiency": sem, "reliability_synthetic_demo": rel, "risk_sensitivity": risk,
        "plots": ["warning_distance_comparison.png", "pdr_comparison.png", "lead_time_by_scenario.png", "semantic_efficiency.png"],
    }
    (RESULTS_DIR / "benchmark_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"[RoadMesh] Benchmark complete! ({len(df)} trials)")


if __name__ == "__main__":
    main()
