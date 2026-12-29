"""Unit and integration tests for RoadMesh (stdlib unittest)."""
from __future__ import annotations

import unittest
from src.semantic.protocol import PACKET_SIZE_BYTES, SemanticHazardEvent, encode_hazard_packet, decode_hazard_packet, increment_hop_count, compare_payload_sizes
from src.reliability.verifier import Observation, ReliabilityVerifier
from src.communication.lora_airtime import compute_lora_time_on_air
from src.communication.simulator import CHANNEL_PRESETS, CooperativeLoRaSimulator
from src.simulation.runner import SimulationRunner, check_hazard_relevance
from src.risk.advisory import compute_stopping_distance, evaluate_speed_advisory


class TestSemanticProtocol(unittest.TestCase):
    def setUp(self) -> None:
        self.event = SemanticHazardEvent(42, "stationary_vehicle", 1, 1, 240.5, "CRITICAL", 0.9425, 1.25, 10.0, "confirmed")

    def test_encode_decode_roundtrip(self) -> None:
        pkt = encode_hazard_packet(self.event)
        self.assertEqual(len(pkt), PACKET_SIZE_BYTES)
        dec = decode_hazard_packet(pkt)
        self.assertEqual(dec.event_id, self.event.event_id)
        self.assertEqual(dec.hazard_type, self.event.hazard_type)
        self.assertAlmostEqual(dec.confidence, self.event.confidence, places=3)

    def test_crc_rejects_corrupted_packet(self) -> None:
        pkt = bytearray(encode_hazard_packet(self.event)); pkt[5] ^= 0xFF
        with self.assertRaises(ValueError): decode_hazard_packet(bytes(pkt))

    def test_rejects_wrong_length(self) -> None:
        with self.assertRaises(ValueError): decode_hazard_packet(b"\x01\x02\x03")

    def test_hop_increment(self) -> None:
        self.assertEqual(decode_hazard_packet(increment_hop_count(encode_hazard_packet(self.event))).hop_count, 1)

    def test_payload_comparison_smaller_than_json(self) -> None:
        comp = compare_payload_sizes(self.event)
        self.assertLess(comp["binary_semantic"]["bytes"], comp["json_semantic"]["bytes"])


class TestReliabilityVerifier(unittest.TestCase):
    def test_three_of_four_confirmation_and_dedup(self) -> None:
        ver = ReliabilityVerifier(window_size=4, min_hits=3, confirm_confidence=0.55)
        self.assertEqual(ver.process(Observation(1, "animal_crossing", 0.75, 0.0, 200.0, "HIGH")).state, "unverified")
        r2 = ver.process(Observation(1, "animal_crossing", 0.80, 0.2, 200.0, "HIGH"))
        self.assertEqual(r2.state, "uncertain"); self.assertTrue(r2.precautionary_alert)
        r3 = ver.process(Observation(1, "animal_crossing", 0.85, 0.4, 200.0, "HIGH"))
        self.assertEqual(r3.state, "confirmed"); self.assertFalse(r3.is_duplicate)
        self.assertTrue(ver.process(Observation(1, "animal_crossing", 0.88, 0.6, 200.0, "HIGH")).is_duplicate)

    def test_expiry(self) -> None:
        ver = ReliabilityVerifier(expiry_seconds=5.0)
        ver.process(Observation(7, "road_obstruction", 0.9, 1.0, 120.0))
        self.assertEqual(len(ver.expire_stale(7.0)), 1)


class TestRiskAdvisory(unittest.TestCase):
    def test_stopping_distance_formula(self) -> None:
        s = compute_stopping_distance(20.0, 1.5, 0.7)
        self.assertAlmostEqual(s["stopping_distance_m"], 20.0 * 1.5 + 400.0 / (2 * 0.7 * 9.81), places=4)

    def test_wet_surface_longer_stopping_distance(self) -> None:
        dry = evaluate_speed_advisory(72.0, 55.0, True, road_friction_mu=0.68)
        wet = evaluate_speed_advisory(72.0, 55.0, True, road_friction_mu=0.38)
        self.assertGreater(wet.stopping_distance_m, dry.stopping_distance_m)
        self.assertLess(wet.advisory_speed_kmh, dry.advisory_speed_kmh)

    def test_no_warning_state(self) -> None:
        self.assertEqual(evaluate_speed_advisory(60.0, None, False).risk_level, "No valid warning")


class TestCommunicationAndSimulation(unittest.TestCase):
    def test_lora_airtime_monotonic_with_sf(self) -> None:
        self.assertLess(compute_lora_time_on_air(31, 7).time_on_air_ms, compute_lora_time_on_air(31, 9).time_on_air_ms)
        self.assertLess(compute_lora_time_on_air(31, 9).time_on_air_ms, compute_lora_time_on_air(31, 12).time_on_air_ms)

    def test_direct_outage_saved_by_cooperative(self) -> None:
        evt = SemanticHazardEvent(10, "stationary_vehicle", 1, 1, 240.0, "CRITICAL", 0.94, 0.4, 12.0)
        self.assertFalse(CooperativeLoRaSimulator(seed=1).simulate_event_delivery(evt, "direct", CHANNEL_PRESETS["direct_outage"]).delivered)
        coop = CooperativeLoRaSimulator(seed=1).simulate_event_delivery(evt, "cooperative", CHANNEL_PRESETS["direct_outage"])
        self.assertTrue(coop.delivered); self.assertEqual(coop.delivery_route, "relay")

    def test_relevance_filters(self) -> None:
        evt = SemanticHazardEvent(1, "animal_crossing", 1, 1, 200.0, "HIGH", 0.9, 1.0, 5.0)
        self.assertTrue(check_hazard_relevance(evt, 1, 50.0, 1, 2.0).accepted)
        self.assertFalse(check_hazard_relevance(evt, 2, 50.0, 1, 2.0).accepted)
        self.assertFalse(check_hazard_relevance(evt, 1, 50.0, -1, 2.0).accepted)
        self.assertFalse(check_hazard_relevance(evt, 1, 210.0, 1, 2.0).accepted)
        self.assertFalse(check_hazard_relevance(evt, 1, 50.0, 1, 9.0).accepted)

    def test_full_simulation_runner(self) -> None:
        res = SimulationRunner().run_trial("blind_curve_truck", mode="cooperative", channel_name="obstructed", seed=7)
        self.assertEqual(res["packet"]["size_bytes"], PACKET_SIZE_BYTES)


if __name__ == "__main__":
    unittest.main()
