"""Compact binary semantic hazard packet encoder/decoder.

Uses Python ``struct`` with network byte order (big-endian) and a CRC-16/CCITT
checksum for **accidental corruption detection** only.

NOTE: CRC-16 does NOT provide cryptographic authentication, integrity against
malicious tampering, or replay protection. Production deployments require
authenticated encryption / signatures (e.g., Ed25519 or HMAC-SHA256) and
monotonic nonces.
"""

from __future__ import annotations

import json
import struct
import zlib
from dataclasses import dataclass, asdict
from typing import Any, Dict, Optional

PROTOCOL_VERSION = 1

HAZARD_TYPE_TO_CODE: Dict[str, int] = {
    "unknown": 0,
    "stationary_vehicle": 1,
    "pedestrian_crossing": 2,
    "animal_crossing": 3,
    "road_obstruction": 4,
    "wet_surface": 5,
    "blind_curve_vehicle": 6,
    "broken_down_truck": 7,
}
CODE_TO_HAZARD_TYPE: Dict[int, str] = {v: k for k, v in HAZARD_TYPE_TO_CODE.items()}

SEVERITY_TO_CODE: Dict[str, int] = {
    "LOW": 0,
    "CAUTION": 1,
    "HIGH": 2,
    "CRITICAL": 3,
}
CODE_TO_SEVERITY: Dict[int, str] = {v: k for k, v in SEVERITY_TO_CODE.items()}

VERIFICATION_STATE_TO_CODE: Dict[str, int] = {
    "unverified": 0,
    "uncertain": 1,
    "confirmed": 2,
    "expired": 3,
}
CODE_TO_VERIFICATION_STATE: Dict[int, str] = {v: k for k, v in VERIFICATION_STATE_TO_CODE.items()}

PAYLOAD_FORMAT_NO_CRC = "!BIBHbfBBHdHBB"
PACKET_FORMAT = PAYLOAD_FORMAT_NO_CRC + "H"
PAYLOAD_SIZE_NO_CRC = struct.calcsize(PAYLOAD_FORMAT_NO_CRC)
PACKET_SIZE_BYTES = struct.calcsize(PACKET_FORMAT)  # 31 bytes


@dataclass(frozen=True)
class SemanticHazardEvent:
    """Task-oriented semantic representation of a detected road hazard."""

    event_id: int
    hazard_type: str
    road_id: int
    direction: int
    hazard_station_m: float
    severity: str
    confidence: float
    timestamp: float
    ttl_seconds: float
    verification_state: str = "confirmed"
    hop_count: int = 0
    flags: int = 0
    version: int = PROTOCOL_VERSION

    def to_json_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["confidence"] = round(float(self.confidence), 4)
        d["hazard_station_m"] = round(float(self.hazard_station_m), 2)
        d["timestamp"] = round(float(self.timestamp), 3)
        d["ttl_seconds"] = round(float(self.ttl_seconds), 3)
        return d


def crc16_ccitt(data: bytes, init: int = 0xFFFF) -> int:
    crc = init
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def encode_hazard_packet(event: SemanticHazardEvent) -> bytes:
    hazard_code = HAZARD_TYPE_TO_CODE.get(event.hazard_type, 0)
    severity_code = SEVERITY_TO_CODE.get(event.severity.upper(), 2)
    ver_code = VERIFICATION_STATE_TO_CODE.get(event.verification_state.lower(), 2)
    conf_int = int(max(0.0, min(1.0, event.confidence)) * 10000)
    ttl_ms = int(max(0.0, min(65.535, event.ttl_seconds)) * 1000)
    direction = 1 if event.direction > 0 else (-1 if event.direction < 0 else 0)

    body = struct.pack(
        PAYLOAD_FORMAT_NO_CRC,
        int(event.version) & 0xFF,
        int(event.event_id) & 0xFFFFFFFF,
        hazard_code & 0xFF,
        int(event.road_id) & 0xFFFF,
        direction,
        float(event.hazard_station_m),
        severity_code & 0xFF,
        ver_code & 0xFF,
        conf_int & 0xFFFF,
        float(event.timestamp),
        ttl_ms & 0xFFFF,
        int(event.hop_count) & 0xFF,
        int(event.flags) & 0xFF,
    )
    checksum = crc16_ccitt(body)
    return body + struct.pack("!H", checksum)


def decode_hazard_packet(packet: bytes) -> SemanticHazardEvent:
    if not isinstance(packet, (bytes, bytearray)):
        raise ValueError("Packet must be bytes or bytearray.")
    if len(packet) != PACKET_SIZE_BYTES:
        raise ValueError(
            f"Malformed packet length: expected {PACKET_SIZE_BYTES} bytes, got {len(packet)}."
        )

    body = bytes(packet[:PAYLOAD_SIZE_NO_CRC])
    (received_crc,) = struct.unpack("!H", bytes(packet[PAYLOAD_SIZE_NO_CRC:]))
    expected_crc = crc16_ccitt(body)
    if received_crc != expected_crc:
        raise ValueError(
            f"CRC-16 mismatch: expected 0x{expected_crc:04X}, got 0x{received_crc:04X}."
        )

    (
        version,
        event_id,
        hazard_code,
        road_id,
        direction,
        hazard_station_m,
        severity_code,
        ver_code,
        conf_int,
        timestamp,
        ttl_ms,
        hop_count,
        flags,
    ) = struct.unpack(PAYLOAD_FORMAT_NO_CRC, body)

    if version != PROTOCOL_VERSION:
        raise ValueError(f"Unsupported protocol version: {version}.")
    if hazard_code not in CODE_TO_HAZARD_TYPE:
        raise ValueError(f"Invalid hazard code: {hazard_code}.")
    if severity_code not in CODE_TO_SEVERITY:
        raise ValueError(f"Invalid severity code: {severity_code}.")
    if ver_code not in CODE_TO_VERIFICATION_STATE:
        raise ValueError(f"Invalid verification state code: {ver_code}.")
    if conf_int > 10000:
        raise ValueError(f"Invalid encoded confidence value: {conf_int}.")
    if direction not in (-1, 0, 1):
        raise ValueError(f"Invalid travel direction: {direction}.")

    return SemanticHazardEvent(
        version=version,
        event_id=event_id,
        hazard_type=CODE_TO_HAZARD_TYPE[hazard_code],
        road_id=road_id,
        direction=direction,
        hazard_station_m=hazard_station_m,
        severity=CODE_TO_SEVERITY[severity_code],
        verification_state=CODE_TO_VERIFICATION_STATE[ver_code],
        confidence=conf_int / 10000.0,
        timestamp=timestamp,
        ttl_seconds=ttl_ms / 1000.0,
        hop_count=hop_count,
        flags=flags,
    )


def increment_hop_count(packet: bytes) -> bytes:
    event = decode_hazard_packet(packet)
    updated = SemanticHazardEvent(
        version=event.version,
        event_id=event.event_id,
        hazard_type=event.hazard_type,
        road_id=event.road_id,
        direction=event.direction,
        hazard_station_m=event.hazard_station_m,
        severity=event.severity,
        confidence=event.confidence,
        timestamp=event.timestamp,
        ttl_seconds=event.ttl_seconds,
        verification_state=event.verification_state,
        hop_count=min(255, event.hop_count + 1),
        flags=event.flags,
    )
    return encode_hazard_packet(updated)


def packet_to_hex(packet: bytes) -> str:
    return " ".join(f"{b:02X}" for b in packet)


def compare_payload_sizes(
    event: SemanticHazardEvent,
    image_width: int = 1280,
    image_height: int = 720,
    jpeg_bytes: Optional[int] = None,
) -> Dict[str, Any]:
    raw_rgb_bytes = image_width * image_height * 3
    json_payload = json.dumps(event.to_json_dict(), separators=(",", ":")).encode("utf-8")
    json_bytes = len(json_payload)
    binary_packet = encode_hazard_packet(event)
    binary_bytes = len(binary_packet)

    jpeg_source = "provided"
    if jpeg_bytes is None:
        try:
            import io
            from PIL import Image, ImageDraw

            img = Image.new("RGB", (image_width, image_height), (32, 42, 56))
            draw = ImageDraw.Draw(img)
            draw.rectangle([0, int(image_height * 0.55), image_width, image_height], fill=(55, 60, 68))
            draw.rectangle([int(image_width * 0.45), int(image_height * 0.40), int(image_width * 0.62), int(image_height * 0.68)], fill=(180, 95, 40))
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=80)
            jpeg_bytes = len(buf.getvalue())
            jpeg_source = "synthetic_720p_jpeg_q80_measured"
        except Exception:
            jpeg_bytes = len(zlib.compress(b"\x20" * (image_width * image_height // 4)))
            jpeg_source = "synthetic_compressed_fallback"

    def _stats(baseline: int) -> Dict[str, float]:
        reduction = (1.0 - binary_bytes / baseline) * 100.0 if baseline > 0 else 0.0
        ratio = baseline / binary_bytes if binary_bytes > 0 else 0.0
        return {
            "bytes": baseline,
            "reduction_pct": round(reduction, 4),
            "compression_ratio": round(ratio, 2),
        }

    return {
        "image_resolution": f"{image_width}x{image_height}",
        "jpeg_source": jpeg_source,
        "binary_semantic": {"bytes": binary_bytes, "hex": packet_to_hex(binary_packet)},
        "json_semantic": _stats(json_bytes),
        "jpeg_image": _stats(jpeg_bytes),
        "raw_rgb_image": _stats(raw_rgb_bytes),
    }
