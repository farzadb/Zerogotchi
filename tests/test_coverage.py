"""Offline tests for the Meshtastic mesh-coverage decoder and metrics.

Coverage never decrypts: it classifies each node by how many hops its packets
travelled (0 = heard directly). These exercise that classification, the
header-only decode it relies on, and a survey save/load round-trip, with no
radio.
"""
import struct
import tempfile
import unittest
from pathlib import Path

import coverage
import rangetest


def build_frame(node_num, packet_id, hop_limit, hop_start):
    # Cleartext header + arbitrary ciphertext; coverage reads only the header.
    flags = (hop_limit & 0x07) | ((hop_start & 0x07) << 5)
    header = struct.pack("<III", 0xFFFFFFFF, node_num, packet_id)
    header += bytes([flags, 0, 0, 0])
    return header + b"\x00" * 8


class Hops(unittest.TestCase):
    def test_direct_is_zero(self):
        self.assertEqual(coverage.hops_used(3, 3), 0)

    def test_relayed_counts_consumed_hops(self):
        self.assertEqual(coverage.hops_used(7, 4), 3)

    def test_impossible_negative_is_clamped(self):
        self.assertEqual(coverage.hops_used(0, 3), 0)

    def test_missing_fields_treated_as_zero(self):
        self.assertEqual(coverage.hops_used(None, None), 0)


class DecodeHeaderOnly(unittest.TestCase):
    def test_coverage_reads_header_without_a_key(self):
        frame = build_frame(0xA1B2C3D4, 0x55, hop_limit=2, hop_start=3)
        packet = rangetest.decode(frame, None)
        self.assertEqual(packet.sender, "!a1b2c3d4")
        self.assertEqual(packet.hop_limit, 2)
        self.assertEqual(packet.hop_start, 3)
        self.assertEqual(coverage.hops_used(packet.hop_start, packet.hop_limit), 1)
        self.assertIsNone(packet.portnum)  # payload is never decoded


class Summary(unittest.TestCase):
    def test_direct_vs_relayed_classification(self):
        records = [
            {"sender": "!direct", "hop_start": 3, "hop_limit": 3, "rssi": -40, "snr": 6.0},
            {"sender": "!direct", "hop_start": 3, "hop_limit": 3, "rssi": -50, "snr": 4.0},
            {"sender": "!far", "hop_start": 7, "hop_limit": 3, "rssi": -80, "snr": -2.0},
            {"sender": "!mix", "hop_start": 3, "hop_limit": 1, "rssi": -70, "snr": 0.0},
            {"sender": "!mix", "hop_start": 3, "hop_limit": 3, "rssi": -60, "snr": 1.0},
        ]
        by = {node["sender"]: node for node in coverage.summarize(records)}
        self.assertTrue(by["!direct"]["direct"])
        self.assertEqual(by["!direct"]["min_hops"], 0)
        self.assertEqual(by["!direct"]["rssi_best"], -40)
        self.assertEqual(by["!direct"]["rssi_worst"], -50)
        self.assertFalse(by["!far"]["direct"])
        self.assertEqual(by["!far"]["min_hops"], 4)
        self.assertTrue(by["!mix"]["direct"])     # heard directly at least once
        self.assertEqual(by["!mix"]["min_hops"], 0)

    def test_direct_nodes_sort_before_stronger_relayed(self):
        records = [
            {"sender": "!far", "hop_start": 7, "hop_limit": 2, "rssi": -30, "snr": 5},
            {"sender": "!near", "hop_start": 3, "hop_limit": 3, "rssi": -90, "snr": 1},
        ]
        summary = coverage.summarize(records)
        self.assertEqual(summary[0]["sender"], "!near")


class SurveyRoundTrip(unittest.TestCase):
    def test_save_and_load(self):
        records = (
            {"time": "2026-01-01 00:00:00", "sender": "!aa", "node_num": 1,
             "hop_limit": 3, "hop_start": 3, "rssi": -40, "snr": 6.0,
             "receiver": [51.0, -114.0, 10]},
            {"time": "2026-01-01 00:00:01", "sender": "!bb", "node_num": 2,
             "hop_limit": 1, "hop_start": 3, "rssi": -80, "snr": -1.0, "receiver": None},
        )
        with tempfile.TemporaryDirectory() as tmp:
            original = coverage.wifi.DATA
            coverage.wifi.DATA = Path(tmp)
            try:
                path = coverage.save_survey(records)
                self.assertTrue(path.exists())
                self.assertTrue(path.with_suffix(".csv").exists())
                survey = coverage.load_survey(path)
            finally:
                coverage.wifi.DATA = original
        self.assertEqual(survey.status.nodes, 2)
        self.assertEqual(survey.status.direct, 1)  # only !aa was heard at 0 hops
        self.assertEqual(len(survey.records), 2)


if __name__ == "__main__":
    unittest.main()
