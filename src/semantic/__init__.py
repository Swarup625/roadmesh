"""Semantic binary communication protocol for RoadMesh."""
from .protocol import (
    HAZARD_TYPE_TO_CODE,
    CODE_TO_HAZARD_TYPE,
    SEVERITY_TO_CODE,
    CODE_TO_SEVERITY,
    SemanticHazardEvent,
    PACKET_FORMAT,
    PACKET_SIZE_BYTES,
    crc16_ccitt,
    encode_hazard_packet,
    decode_hazard_packet,
    compare_payload_sizes,
)

__all__ = [
    "HAZARD_TYPE_TO_CODE",
    "CODE_TO_HAZARD_TYPE",
    "SEVERITY_TO_CODE",
    "CODE_TO_SEVERITY",
    "SemanticHazardEvent",
    "PACKET_FORMAT",
    "PACKET_SIZE_BYTES",
    "crc16_ccitt",
    "encode_hazard_packet",
    "decode_hazard_packet",
    "compare_payload_sizes",
]
