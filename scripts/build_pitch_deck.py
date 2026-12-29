"""Generates the 10-slide RoadMesh Pitch Deck (.pptx) matching the exact
layout, typography scale, card drop-shadows, colors, top bar, footer, and
Slide-1 PanIIT Odisha Summit 2027 header strip of the reference deck.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
ASSETS = ROOT / "docs" / "deck_assets"
ASSETS.mkdir(parents=True, exist_ok=True)
OUT_PPTX = ROOT / "docs" / "RoadMesh_Pitch_Deck_2027.pptx"

# Exact palette from reference deck
NAVY = RGBColor(0x18, 0x30, 0x52)
ORANGE = RGBColor(0xC2, 0x59, 0x1A)
TEAL_BRAND = RGBColor(0x4F, 0xB6, 0xD6)
SLATE = RGBColor(0x4A, 0x55, 0x68)
MUTED = RGBColor(0x52, 0x60, 0x71)
BODY = RGBColor(0x1E, 0x29, 0x3B)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
CARD_COOL_BG = RGBColor(0xF8, 0xFA, 0xFC)
CARD_COOL_BORDER = RGBColor(0xD0, 0xD7, 0xE2)
CARD_WARM_BG = RGBColor(0xFF, 0xF7, 0xEC)
CARD_WARM_BORDER = RGBColor(0xEB, 0xB2, 0x71)
ROW_ALT = RGBColor(0xF2, 0xF4, 0xF8)

# Clean geometric sans closest to reference deck installed on Windows
FONT_FAMILY = "Calibri"
TOTAL_SLIDES = 10


def add_soft_shadow(shape, blur_pt: float = 5.0, dist_pt: float = 2.5, alpha_pct: int = 18) -> None:
    """Attach a crisp subtle drop shadow matching the reference deck cards."""
    spPr = shape._element.spPr
    effectLst = OxmlElement("a:effectLst")
    outerShdw = OxmlElement("a:outerShdw")
    outerShdw.set("blurRad", str(int(blur_pt * 12700)))
    outerShdw.set("dist", str(int(dist_pt * 12700)))
    outerShdw.set("dir", "5400000")  # 90 deg downward
    outerShdw.set("algn", "t")
    outerShdw.set("rotWithShape", "0")
    srgbClr = OxmlElement("a:srgbClr")
    srgbClr.set("val", "183052")
    alpha = OxmlElement("a:alpha")
    alpha.set("val", str(alpha_pct * 1000))
    srgbClr.append(alpha)
    outerShdw.append(srgbClr)
    effectLst.append(outerShdw)
    for old in spPr.findall("{http://schemas.openxmlformats.org/drawingml/2006/main}effectLst"):
        spPr.remove(old)
    spPr.append(effectLst)


def load_summary() -> dict:
    return json.loads((RESULTS / "benchmark_summary.json").read_text(encoding="utf-8"))


def generate_light_plots(summary: dict) -> Tuple[Path, Path]:
    plt.rcParams.update({
        "figure.facecolor": "#FFFFFF",
        "axes.facecolor": "#FFFFFF",
        "axes.edgecolor": "#CBD5E1",
        "axes.labelcolor": "#183052",
        "text.color": "#1E293B",
        "xtick.color": "#334155",
        "ytick.color": "#334155",
        "grid.color": "#E2E8F0",
        "font.size": 10,
    })

    by_cm = {(r["channel"], r["mode"]): r for r in summary["by_channel_mode"]}
    channels = ["clear", "obstructed", "severe"]
    x = np.arange(len(channels))
    direct_vals = [by_cm[(c, "direct")]["pdr"] * 100 for c in channels]
    coop_vals = [by_cm[(c, "cooperative")]["pdr"] * 100 for c in channels]

    fig, ax = plt.subplots(figsize=(5.65, 3.35), dpi=180)
    w = 0.34
    b1 = ax.bar(x - w / 2, direct_vals, width=w, label="Baseline (Direct Only)", color="#94A3B8")
    b2 = ax.bar(x + w / 2, coop_vals, width=w, label="RoadMesh (Cooperative)", color="#183052")
    for bar in b1:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 2.0, f"{h:.1f}%", ha="center", fontsize=8.5, color="#334155", fontweight="bold")
    for bar in b2:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 2.0, f"{h:.1f}%", ha="center", fontsize=8.5, color="#C2591A", fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(["Clear\n(92%/90%)", "Obstructed\n(35%/88%)", "Severe\n(10%/70%)"], fontsize=9)
    ax.set_ylim(0, 115)
    ax.set_ylabel("Alert Delivery Rate (%)")
    ax.set_title("Simulated Delivery Rate vs. Direct Baseline (n=10,800)", fontsize=10.5, fontweight="bold", color="#183052", pad=26)
    ax.grid(axis="y", linestyle="--", alpha=0.8)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, ncol=2, loc="lower center", bbox_to_anchor=(0.5, 1.01), fontsize=8.5)
    fig.tight_layout()
    p1 = ASSETS / "pdr_light_ref.png"
    fig.savefig(p1)
    plt.close(fig)

    sem = summary["semantic_efficiency"]
    labels = ["Binary\nSemantic", "JSON\nEvent", "720p JPEG\n(Synthetic)", "720p Raw\nRGB"]
    vals = [sem["binary_semantic"]["bytes"], sem["json_semantic"]["bytes"], sem["jpeg_image"]["bytes"], sem["raw_rgb_image"]["bytes"]]
    fig, ax = plt.subplots(figsize=(5.65, 3.25), dpi=180)
    bars = ax.bar(labels, vals, color=["#183052", "#4FB6D6", "#C2591A", "#94A3B8"], width=0.56)
    ax.set_yscale("log")
    ax.set_ylim(8, 25_000_000)
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, v * 1.55, f"{v:,} B", ha="center", fontsize=8.5, fontweight="bold", color="#183052")
    ax.set_ylabel("Payload Size (Bytes, log scale)")
    ax.set_title("Semantic Compression Efficiency", fontsize=10.5, fontweight="bold", color="#183052", pad=10)
    ax.grid(axis="y", linestyle="--", alpha=0.8)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    p2 = ASSETS / "semantic_light_ref.png"
    fig.savefig(p2)
    plt.close(fig)
    return p1, p2


def add_top_bar_and_footer(slide, slide_num: int, total: int = TOTAL_SLIDES, include_top_bar: bool = True) -> None:
    if include_top_bar:
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.115))
        bar.fill.solid()
        bar.fill.fore_color.rgb = NAVY
        bar.line.fill.background()
        add_soft_shadow(bar, blur_pt=4.0, dist_pt=2.0, alpha_pct=22)

    ft_left = slide.shapes.add_textbox(Inches(0.6), Inches(7.03), Inches(9.2), Inches(0.32))
    p = ft_left.text_frame.paragraphs[0]
    p.text = "Omm Swarup  |  Road Safety Hackathon 2027 (CoERS & RBG Labs, IIT Madras)"
    p.font.name = FONT_FAMILY
    p.font.size = Pt(11.5)
    p.font.color.rgb = MUTED

    ft_right = slide.shapes.add_textbox(Inches(11.4), Inches(7.03), Inches(1.33), Inches(0.32))
    pr = ft_right.text_frame.paragraphs[0]
    pr.text = f"{slide_num} / {total}"
    pr.alignment = PP_ALIGN.RIGHT
    pr.font.name = FONT_FAMILY
    pr.font.size = Pt(11.5)
    pr.font.bold = True
    pr.font.color.rgb = NAVY


def add_header(slide, kicker: str, title: str) -> None:
    kb = slide.shapes.add_textbox(Inches(0.6), Inches(0.27), Inches(11.5), Inches(0.30))
    kp = kb.text_frame.paragraphs[0]
    kp.text = kicker.upper()
    kp.font.name = FONT_FAMILY
    kp.font.size = Pt(13.0)
    kp.font.bold = True
    kp.font.color.rgb = ORANGE

    tb = slide.shapes.add_textbox(Inches(0.6), Inches(0.56), Inches(12.1), Inches(0.68))
    tp = tb.text_frame.paragraphs[0]
    tp.text = title
    tp.font.name = FONT_FAMILY
    tp.font.size = Pt(34)
    tp.font.bold = True
    tp.font.color.rgb = NAVY


def add_card(slide, left: float, top: float, width: float, height: float, heading: str, bullets: List[str], warm: bool = False, font_pt: float = 16.5) -> None:
    card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    card.adjustments[0] = 0.045
    card.fill.solid()
    card.fill.fore_color.rgb = CARD_WARM_BG if warm else CARD_COOL_BG
    card.line.color.rgb = CARD_WARM_BORDER if warm else CARD_COOL_BORDER
    card.line.width = Pt(1.3)
    add_soft_shadow(card, blur_pt=6.0, dist_pt=2.5, alpha_pct=16)

    tb = slide.shapes.add_textbox(Inches(left + 0.30), Inches(top + 0.25), Inches(width - 0.60), Inches(height - 0.40))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_top = tf.margin_right = tf.margin_bottom = 0

    hp = tf.paragraphs[0]
    hp.text = heading
    hp.font.name = FONT_FAMILY
    hp.font.size = Pt(19.0)
    hp.font.bold = True
    hp.font.color.rgb = ORANGE if warm else NAVY
    hp.space_after = Pt(10)

    for b in bullets:
        p = tf.add_paragraph()
        p.text = f"• {b}"
        p.font.name = FONT_FAMILY
        p.font.size = Pt(font_pt)
        p.font.color.rgb = BODY
        p.space_after = Pt(10)
        p.line_spacing = 1.24


def add_styled_table(slide, left: float, top: float, width: float, height: float, headers: List[str], rows: List[List[str]], col_widths: List[float], font_pt: float = 12.5) -> None:
    tbl_shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(left), Inches(top), Inches(width), Inches(height))
    tbl = tbl_shape.table
    for i, cw in enumerate(col_widths):
        tbl.columns[i].width = Inches(cw)

    for c, h in enumerate(headers):
        cell = tbl.cell(0, c)
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.text = h
        p.font.name = FONT_FAMILY
        p.font.size = Pt(font_pt + 1)
        p.font.bold = True
        p.font.color.rgb = WHITE

    for r_idx, row in enumerate(rows):
        bg = WHITE if r_idx % 2 == 0 else ROW_ALT
        for c, val in enumerate(row):
            cell = tbl.cell(r_idx + 1, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.text = val
            p.font.name = FONT_FAMILY
            p.font.size = Pt(font_pt)
            p.font.bold = (c == 0)
            p.font.color.rgb = NAVY if c == 0 else BODY


def add_slide1_logo_strip(slide) -> None:
    """Crisp branded header strip mirroring the attached PanIIT Odisha Summit 2027 Slide 1."""
    # IIT ALUMNI square mark (left)
    iit_box = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.60), Inches(0.32), Inches(0.92), Inches(0.92))
    iit_box.fill.solid()
    iit_box.fill.fore_color.rgb = WHITE
    iit_box.line.color.rgb = NAVY
    iit_box.line.width = Pt(2.0)
    tf = iit_box.text_frame
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p1 = tf.paragraphs[0]
    p1.alignment = PP_ALIGN.CENTER
    p1.text = "iit"
    p1.font.name = FONT_FAMILY
    p1.font.size = Pt(28)
    p1.font.bold = True
    p1.font.color.rgb = RGBColor(0xB9, 0x1C, 0x1C)
    p2 = tf.add_paragraph()
    p2.alignment = PP_ALIGN.CENTER
    p2.text = "ALUMNI"
    p2.font.name = FONT_FAMILY
    p2.font.size = Pt(10.5)
    p2.font.bold = True
    p2.font.color.rgb = NAVY

    cap = slide.shapes.add_textbox(Inches(0.55), Inches(1.25), Inches(1.05), Inches(0.24))
    cp = cap.text_frame.paragraphs[0]
    cp.alignment = PP_ALIGN.CENTER
    cp.text = "PanIIT Alumni India"
    cp.font.name = FONT_FAMILY
    cp.font.size = Pt(7.5)
    cp.font.bold = True
    cp.font.color.rgb = NAVY

    # Decorative wheel emblem circle
    wheel = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(1.68), Inches(0.34), Inches(0.92), Inches(0.92))
    wheel.fill.solid()
    wheel.fill.fore_color.rgb = CARD_WARM_BG
    wheel.line.color.rgb = TEAL_BRAND
    wheel.line.width = Pt(2.5)
    wtf = wheel.text_frame
    wtf.vertical_anchor = MSO_ANCHOR.MIDDLE
    wp = wtf.paragraphs[0]
    wp.alignment = PP_ALIGN.CENTER
    wp.text = "❋"
    wp.font.size = Pt(34)
    wp.font.color.rgb = ORANGE

    # PanIIT ODISHA SUMMIT 2027 wordmark
    wm = slide.shapes.add_textbox(Inches(2.74), Inches(0.26), Inches(2.15), Inches(1.05))
    wtf2 = wm.text_frame
    wtf2.margin_left = wtf2.margin_top = 0
    for txt, sz in (("PanIIT", 20), ("ODISHA", 26), ("SUMMIT", 25)):
        pr = wtf2.paragraphs[0] if txt == "PanIIT" else wtf2.add_paragraph()
        pr.text = txt
        pr.font.name = FONT_FAMILY
        pr.font.size = Pt(sz)
        pr.font.bold = True
        pr.font.color.rgb = TEAL_BRAND
        pr.line_spacing = 0.88

    yr = slide.shapes.add_textbox(Inches(4.36), Inches(0.46), Inches(0.85), Inches(0.85))
    ytf = yr.text_frame
    ytf.margin_left = ytf.margin_top = 0
    y1 = ytf.paragraphs[0]
    y1.text = "20"
    y1.font.name = FONT_FAMILY
    y1.font.size = Pt(24)
    y1.font.bold = True
    y1.font.color.rgb = ORANGE
    y2 = ytf.add_paragraph()
    y2.text = "27"
    y2.font.name = FONT_FAMILY
    y2.font.size = Pt(24)
    y2.font.bold = True
    y2.font.color.rgb = ORANGE
    y2.line_spacing = 0.85

    # Right side: Hosted by CoERS · RBG Labs · IIT Madras
    hb = slide.shapes.add_textbox(Inches(6.85), Inches(0.66), Inches(1.35), Inches(0.32))
    hp = hb.text_frame.paragraphs[0]
    hp.alignment = PP_ALIGN.RIGHT
    hp.text = "Hosted by"
    hp.font.name = FONT_FAMILY
    hp.font.size = Pt(12.5)
    hp.font.color.rgb = MUTED

    coers = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(8.36), Inches(0.36), Inches(4.36), Inches(0.86))
    coers.adjustments[0] = 0.14
    coers.fill.solid()
    coers.fill.fore_color.rgb = CARD_COOL_BG
    coers.line.color.rgb = NAVY
    coers.line.width = Pt(1.5)
    ctf = coers.text_frame
    ctf.vertical_anchor = MSO_ANCHOR.MIDDLE
    cp1 = ctf.paragraphs[0]
    cp1.alignment = PP_ALIGN.CENTER
    cp1.text = "CoERS  ·  RBG LABS"
    cp1.font.name = FONT_FAMILY
    cp1.font.size = Pt(20)
    cp1.font.bold = True
    cp1.font.color.rgb = NAVY
    cp2 = ctf.add_paragraph()
    cp2.alignment = PP_ALIGN.CENTER
    cp2.text = "CENTRE OF EXCELLENCE FOR ROAD SAFETY · IIT MADRAS"
    cp2.font.name = FONT_FAMILY
    cp2.font.size = Pt(8.5)
    cp2.font.bold = True
    cp2.font.color.rgb = ORANGE


def build_deck() -> Path:
    summary = load_summary()
    pdr_plot, sem_plot = generate_light_plots(summary)

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ---------------- SLIDE 1: TITLE (exact reference layout) ----------------
    s1 = prs.slides.add_slide(blank)
    add_slide1_logo_strip(s1)

    k1 = s1.shapes.add_textbox(Inches(0.6), Inches(1.62), Inches(12.0), Inches(0.34))
    kp = k1.text_frame.paragraphs[0]
    kp.text = "THEME 1  •  SAFER SPEEDS ON RURAL ROADS  •  ROAD SAFETY HACKATHON 2027"
    kp.font.name = FONT_FAMILY
    kp.font.size = Pt(14.5)
    kp.font.bold = True
    kp.font.color.rgb = ORANGE

    t1 = s1.shapes.add_textbox(Inches(0.6), Inches(1.98), Inches(12.2), Inches(0.80))
    tp = t1.text_frame.paragraphs[0]
    tp.text = "RoadMesh Cooperative Safety System"
    tp.font.name = FONT_FAMILY
    tp.font.size = Pt(40)
    tp.font.bold = True
    tp.font.color.rgb = NAVY

    sub = s1.shapes.add_textbox(Inches(0.6), Inches(2.70), Inches(12.0), Inches(0.45))
    sp = sub.text_frame.paragraphs[0]
    sp.text = "See beyond the line of sight. Communicate beyond cellular coverage."
    sp.font.name = FONT_FAMILY
    sp.font.size = Pt(17.5)
    sp.font.color.rgb = SLATE

    hero_img = ROOT / "datasets" / "test_rural_highway_truck.jpg"
    if hero_img.exists():
        pic_frame = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.6), Inches(3.25), Inches(6.95), Inches(3.55))
        pic_frame.adjustments[0] = 0.02
        pic_frame.fill.solid()
        pic_frame.fill.fore_color.rgb = WHITE
        pic_frame.line.color.rgb = CARD_COOL_BORDER
        add_soft_shadow(pic_frame)
        s1.shapes.add_picture(str(hero_img), Inches(0.68), Inches(3.33), width=Inches(6.79), height=Inches(3.39))

    add_styled_table(
        s1, 7.82, 3.25, 4.91, 3.10,
        ["Name", "Role", "Institution"],
        [
            ["Omm Swarup", "Research, Edge AI\n& Full Prototype", "NIT Rourkela (B.Tech EIE)\nIIT Madras (BS-DS)"],
            ["Prototype", "3D Sim + YOLOv8\n+ 10,800 Trials", "Windows 10/11 · Offline\n14/14 Tests Passing"],
            ["Radio Model", "Raw LoRa D2D\n(SX1262 Analytical)", "IN 865–867 MHz ISM\n31B Semantic Packet"],
        ],
        [1.48, 1.68, 1.75],
        font_pt=12.0,
    )
    add_top_bar_and_footer(s1, 1, include_top_bar=False)

    # ---------------- SLIDE 2: PROBLEM & TARGET USERS ----------------
    s2 = prs.slides.add_slide(blank)
    add_header(s2, "Problem Understanding & Industry Relevance", "The Problem & Target Users")
    add_card(
        s2, 0.6, 1.35, 5.88, 5.32,
        "Who Uses It & Pain Points Today",
        [
            "Rural highway commuters, two-wheeler riders, pedestrians, and heavy-truck drivers face sudden hidden hazards.",
            "Blind curves, stalled breakdowns, livestock crossings, and wet debris leave too little braking distance.",
            "Conventional vehicle sensors only see inside local line-of-sight (~42–52 m in our modeled scenarios).",
            "Poor or zero cellular coverage on rural and ghat stretches breaks cloud-dependent warning apps.",
        ],
        warm=False,
    )
    add_card(
        s2, 6.85, 1.35, 5.88, 5.32,
        "Operational Scale & Safety Stakes",
        [
            "Most entries target post-crash SOS rather than proactive pre-curve warning lead time.",
            "At 72 km/h on dry asphalt (μ=0.68, t_r=1.5 s), stopping distance is ~60 m — exceeding a 48 m blind-curve sightline.",
            "On wet low-friction roads (μ=0.38), stopping distance grows sharply, raising crash severity.",
            "Goal: deliver early, reliable, offline hazard warnings BEFORE the hazard becomes locally visible.",
        ],
        warm=True,
    )
    add_top_bar_and_footer(s2, 2)

    # ---------------- SLIDE 3: COOPERATIVE SOLUTION ----------------
    s3 = prs.slides.add_slide(blank)
    add_header(s3, "Innovation & Originality", "Solution Architecture & Key Innovations")
    add_card(
        s3, 0.6, 1.35, 5.88, 5.32,
        "Cooperative LoRaMesh Architecture",
        [
            "Novel, open-source cooperative protocol inspired by our LoRaMesh testbed (github.com/Swarup625/LoRaMesh).",
            "Mode A — Local Only: no wireless link; vehicle warns only inside sightline (48 m).",
            "Mode B — Direct LoRa: Source broadcasts 31B alerts directly (vulnerable to curve obstruction).",
            "Mode C — Cooperative: curve-apex Helper Relay forwards alerts; relevance filter drops stale/dup packets.",
        ],
        warm=False,
    )
    add_card(
        s3, 6.85, 1.35, 5.88, 5.32,
        "Key Technical Innovations",
        [
            "Task-oriented semantic communication sends 31-byte binary hazard state instead of raw video.",
            "Lightweight PRISM-inspired 3-of-4 temporal verifier filters noisy frames before wireless broadcast.",
            "Physics-based speed advisory solves d_stop = v·t_r + v² / 2μg across car, two-wheeler, and truck profiles.",
            "Phase 1 roadside amber LED warning board solves the in-vehicle OBU adoption gap on Day 1.",
        ],
        warm=True,
    )
    add_top_bar_and_footer(s3, 3)

    # ---------------- SLIDE 4: TECHNICAL ARCHITECTURE ----------------
    s4 = prs.slides.add_slide(blank)
    add_header(s4, "Technical Method", "End-to-End Pipeline & Raw LoRa Design")
    add_card(
        s4, 0.6, 1.35, 5.88, 5.32,
        "Six-Stage Modular Pipeline",
        [
            "01 Roadside Vision: YOLOv8 + OpenCV detects road hazards inside a configured ROI (CPU or GPU).",
            "02 Reliability Gate: 3-of-4 sliding window confirms persistent hazards and flags serious uncertain ones.",
            "03 Semantic Encoder: packs hazard type, station, severity, TTL, hop, and CRC-16 into 31 bytes.",
            "04–06 Relay, Filter & Advisory: forwards over LoRaMesh, validates freshness, and computes safe speed.",
        ],
        warm=False,
    )
    add_card(
        s4, 6.85, 1.35, 5.88, 5.32,
        "Raw LoRa vs. LoRaWAN Duty Cycle",
        [
            "RoadMesh uses direct peer-to-peer LoRa (SX1262), NOT LoRaWAN — removing gateway/server overhead.",
            "Event-driven transmission fires only on verified state changes, never continuous video or 1 Hz JSON.",
            "Short rural curve hops (150–500 m) use SF7–SF8 (71.9–133.6 ms analytical ToA in IN 865–867 MHz).",
            "At 1% duty cycle, a 31B packet still supports 500 alerts/hr (SF7) or 145 alerts/hr (SF9).",
        ],
        warm=True,
    )
    add_top_bar_and_footer(s4, 4)

    # ---------------- SLIDE 5: SEMANTIC COMMS & RELIABILITY ----------------
    s5 = prs.slides.add_slide(blank)
    add_header(s5, "Technical Method", "Semantic Compression & Airtime Efficiency")
    s5.shapes.add_picture(str(sem_plot), Inches(0.55), Inches(1.42), width=Inches(5.95))
    add_card(
        s5, 0.6, 4.92, 5.90, 1.72,
        "Integrity vs. Authentication",
        [
            "CRC-16/CCITT checks accidental corruption only — NOT cryptographic authentication.",
        ],
        warm=True, font_pt=14.5,
    )
    add_styled_table(
        s5, 6.85, 1.48, 5.88, 2.55,
        ["IN865 LoRa SF", "31B ToA", "1% Quiet", "Max/hr"],
        [
            ["SF7 (short hop)", "71.9 ms", "7.1 s", "500"],
            ["SF8 (medium hop)", "133.6 ms", "13.2 s", "269"],
            ["SF9 (sim default)", "246.8 ms", "24.4 s", "145"],
            ["SF12 (extreme)", "1,810.4 ms", "179.2 s", "19"],
        ],
        [2.10, 1.30, 1.28, 1.20],
        font_pt=12.0,
    )
    add_card(
        s5, 6.85, 4.30, 5.88, 2.34,
        "Payload Comparison (Measured)",
        [
            "31B binary is 87.3% smaller than 245B JSON (7.9×).",
            "99.82% smaller than synthetic 720p JPEG (17,284 B) and 99.9989% vs raw RGB.",
        ],
        warm=False, font_pt=14.5,
    )
    add_top_bar_and_footer(s5, 5)

    # ---------------- SLIDE 6: WORKING PROTOTYPE ----------------
    s6 = prs.slides.add_slide(blank)
    add_header(s6, "Working Prototype", "3D Digital Twin & Live YOLOv8 Dashboard")
    if hero_img.exists():
        pf = s6.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.6), Inches(1.42), Inches(5.80), Inches(3.85))
        pf.adjustments[0] = 0.025
        pf.fill.solid()
        pf.fill.fore_color.rgb = WHITE
        pf.line.color.rgb = CARD_COOL_BORDER
        add_soft_shadow(pf)
        s6.shapes.add_picture(str(hero_img), Inches(0.68), Inches(1.50), width=Inches(5.64), height=Inches(3.69))
    add_card(
        s6, 0.6, 5.42, 5.80, 1.24,
        "Verified Sample YOLO Detections",
        ["Truck 95% · Cow 92%/90% · Person 90% · Car 90% & Moto 89% (In ROI)."],
        warm=True, font_pt=13.5,
    )
    add_card(
        s6, 6.72, 1.42, 6.00, 5.24,
        "Interactive 5-Tab Web App (Offline)",
        [
            "Live 3D U-Curve Simulation: drag-to-orbit ghat curve, moving pedestrian/cow, wet rain, VMS board & audio.",
            "AI Perception Lab: Auto-Run cycles 4 rural road images with live YOLOv8 boxes & 31B hex packets.",
            "Comms Monitor: live animated topology, packet logs, compression table & IN865 ToA calculator.",
            "Evaluation Lab: reproducible n = 10,800 trial KPIs, tables & click-to-enlarge comparison plots.",
        ],
        warm=False, font_pt=15.0,
    )
    add_top_bar_and_footer(s6, 6)

    # ---------------- SLIDE 7: EXPERIMENTAL RESULTS (exact Slide 6 layout!) ----------------
    s7 = prs.slides.add_slide(blank)
    add_header(s7, "Technical Feasibility & Performance", "Simulation Results vs. Baselines")
    s7.shapes.add_picture(str(pdr_plot), Inches(0.55), Inches(1.42), width=Inches(5.95))
    add_card(
        s7, 0.6, 4.92, 5.90, 1.72,
        "Reproducibility Guarantee",
        [
            "All metrics reproduced end-to-end via python experiments\\run_benchmarks.py (10,800 trials).",
        ],
        warm=True, font_pt=15.0,
    )
    by_cm = {(r["channel"], r["mode"]): r for r in summary["by_channel_mode"]}
    add_styled_table(
        s7, 6.85, 1.42, 5.88, 5.22,
        ["Metric (Simulation)", "Baseline", "RoadMesh", "Verified Gain"],
        [
            ["Severe Delivery\n(10% / 70%)", f"{by_cm[('severe','direct')]['pdr']*100:.1f}%", f"{by_cm[('severe','cooperative')]['pdr']*100:.1f}%", "+60.7 pp\nreliability"],
            ["Obstructed Deliv.\n(35% / 88%)", f"{by_cm[('obstructed','direct')]['pdr']*100:.1f}%", f"{by_cm[('obstructed','cooperative')]['pdr']*100:.1f}%", "+14.0 pp\nreliability"],
            ["Warning Distance\n(Obstructed)", f"{by_cm[('obstructed','local')]['mean_warning_distance_m']:.1f} m", f"{by_cm[('obstructed','cooperative')]['mean_warning_distance_m']:.1f} m", "+162.8 m\nearlier"],
            ["Lead-Time Gain\n(vs Local)", "0.00 s", f"+{by_cm[('obstructed','cooperative')]['mean_additional_lead_time_s']:.2f} s", "Proactive\nmargin"],
            ["Semantic Packet\n(vs JSON / JPEG)", "245 B /\n17.3 KB", "31 B binary\n(246.8 ms)", "87.3% /\n99.82% cut"],
        ],
        [1.82, 1.18, 1.48, 1.40],
        font_pt=12.0,
    )
    add_top_bar_and_footer(s7, 7)

    # ---------------- SLIDE 8: ROAD SAFETY IMPACT ----------------
    s8 = prs.slides.add_slide(blank)
    add_header(s8, "Road Safety Impact", "Physics-Based Speed Advisory & Safety Scope")
    add_card(
        s8, 0.6, 1.35, 5.88, 5.32,
        "Interpretable Stopping-Distance Model",
        [
            "Physics equation: d_stop = v × t_reaction + v² / (2 × μ × g).",
            "Solves the quadratic equation for theoretical advisory speed inside (hazard_distance − buffer).",
            "Tailored vehicle profiles adjust parameters for Passenger Cars, Two-Wheelers, and Heavy Trucks.",
            "Classifies modeled risk as: No valid warning, Caution, High risk, or Critical.",
        ],
        warm=False,
    )
    add_card(
        s8, 6.85, 1.35, 5.88, 5.32,
        "Expected Impact & Honest Limits",
        [
            "7–9 s of modeled lead time supports smooth deceleration instead of emergency panic braking.",
            "Directly protects vulnerable two-wheelers on wet ghat bends and rural pedestrian/cattle crossings.",
            "Advisory-only prototype: never claims auto-braking or real-world driving certification.",
            "Explicitly states that absence of a warning does NOT confirm the road is safe.",
        ],
        warm=True,
    )
    add_top_bar_and_footer(s8, 8)

    # ---------------- SLIDE 9: FEASIBILITY, SCALABILITY & COST ----------------
    s9 = prs.slides.add_slide(blank)
    add_header(s9, "Commercial & Adoption", "Low-Cost Hardware Pilot & 3-Phase Rollout")
    add_styled_table(
        s9, 0.6, 1.42, 5.95, 3.45,
        ["Component", "Target Hardware", "Role"],
        [
            ["Source Node", "Raspberry Pi 5 + Cam", "YOLOv8 + 31B TX"],
            ["Relay Node", "ESP32 + Solar Panel", "Apex forwarder"],
            ["Sub-GHz Radio", "EBYTE E22 SX1262", "IN865 D2D link"],
            ["Position / IMU", "NEO-6M + MPU6050", "Location & health"],
            ["Roadside Sign", "Amber LED VMS Board", "Phase-1 alert"],
        ],
        [1.70, 2.35, 1.90],
        font_pt=12.0,
    )
    add_card(
        s9, 0.6, 5.05, 5.95, 1.60,
        "Zero Cloud Lock-In",
        ["No recurring 4G/5G SIM bills or cloud GPU rentals required at blind curves."],
        warm=True, font_pt=14.5,
    )
    add_card(
        s9, 6.85, 1.42, 5.88, 5.23,
        "3-Phase Rural Corridor Rollout",
        [
            "Phase 1 — Black-Spot Pilot: Source + Apex Relay + Solar Amber LED Sign (no in-car OBU needed).",
            "Phase 2 — Corridor Scaling: chain relays across ghat hairpins, village crossings & wildlife zones.",
            "Phase 3 — Vehicle Integration: low-cost ESP32 OLED/buzzer OBUs or companion mobile alerts.",
            "Incremental deployment lets PWDs / NHAI prioritize highest-risk curves first.",
        ],
        warm=False, font_pt=15.0,
    )
    add_top_bar_and_footer(s9, 9)

    # ---------------- SLIDE 10: SECURITY, LIMITATIONS & DECLARATIONS ----------------
    s10 = prs.slides.add_slide(blank)
    add_header(s10, "Security, Privacy & Responsible AI", "Data Protection, Limitations & Declarations")
    add_card(
        s10, 0.6, 1.35, 5.88, 5.32,
        "Security, Limitations & Future Work",
        [
            "Wireless PDRs, latencies & kinematics are software simulations — NOT physical RF measurements.",
            "CRC-16 checks accidental corruption only; production requires Ed25519/HMAC signing + nonces.",
            "Uncalibrated monocular cameras cannot measure exact metre range; field calibration required.",
            "WPC IN865 airtime compliance & closed-track trials required before public-road use.",
        ],
        warm=False,
    )
    add_card(
        s10, 6.85, 1.35, 5.88, 5.32,
        "Third-Party Components & Live Links",
        [
            "Built on Python 3.11 (PSF), FastAPI/Uvicorn (MIT/BSD), NumPy, Pandas, Matplotlib (BSD).",
            "Vision: Ultralytics YOLOv8 (AGPL) & OpenCV (Apache-2.0) running fully locally offline.",
            "3-of-4 reliability verifier is PRISM-inspired and distinct from the full PRISM framework.",
            "GitHub: github.com/Swarup625/roadmesh  |  Demo: swarup625.github.io/roadmesh",
        ],
        warm=True,
    )
    add_top_bar_and_footer(s10, 10)

    prs.save(OUT_PPTX)
    return OUT_PPTX


if __name__ == "__main__":
    p = build_deck()
    print(f"[RoadMesh] Saved exact-style 10-slide PPTX: {p} ({p.stat().st_size:,} bytes)")
