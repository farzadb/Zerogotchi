"""Offline tests for the Meshtastic range-test decoder.

These exercise the pure decode path (header parse, AES-CTR, protobuf, sequence
extraction, metrics) with no radio. The end-to-end case round-trips a frame
through the module's own crypto, so it proves the pipeline is internally
consistent; matching real over-the-air Meshtastic traffic still needs an
on-device check against a live sender.
"""
import struct
import unittest

import rangetest


def build_data(portnum, payload):
    # Minimal Data protobuf: field 1 (portnum, varint), field 2 (payload, bytes).
    out = bytearray()
    value = portnum
    out.append(0x08)
    while True:
        byte = value & 0x7F
        value >>= 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            break
    out += bytes([0x12, len(payload)]) + payload
    return bytes(out)


def build_frame(node_num, packet_id, data, key, channel="LongFast", psk=rangetest.DEFAULT_PSK):
    flags = 3 | (3 << 5)  # hop_limit 3, hop_start 3
    header = struct.pack("<III", 0xFFFFFFFF, node_num, packet_id)
    header += bytes([flags, rangetest.channel_hash(channel, psk), 0, 0])
    ciphertext = rangetest.decrypt(key, node_num, packet_id, data)  # CTR is symmetric
    return header + ciphertext


class KeyAndHash(unittest.TestCase):
    def test_default_psk_expands_to_published_key(self):
        self.assertEqual(rangetest.expand_key("AQ=="), rangetest.DEFAULT_KEY)

    def test_zero_psk_means_no_encryption(self):
        self.assertIsNone(rangetest.expand_key("AA=="))

    def test_second_default_key_advances_last_byte(self):
        key = rangetest.expand_key("Ag==")  # one byte 0x02
        self.assertEqual(key[:-1], rangetest.DEFAULT_KEY[:-1])
        self.assertEqual(key[-1], (rangetest.DEFAULT_KEY[-1] + 1) & 0xFF)

    def test_full_length_psk_used_verbatim(self):
        import base64
        raw = bytes(range(16))
        self.assertEqual(rangetest.expand_key(base64.b64encode(raw).decode()), raw)

    def test_bad_psk_length_rejected(self):
        import base64
        with self.assertRaises(ValueError):
            rangetest.expand_key(base64.b64encode(b"\x01\x02\x03").decode())

    def test_longfast_default_channel_hash_is_8(self):
        # Independently known Meshtastic value; confirms key expansion + name hash.
        self.assertEqual(rangetest.channel_hash("LongFast", "AQ=="), 8)


class Decode(unittest.TestCase):
    def setUp(self):
        self.key = rangetest.expand_key(rangetest.DEFAULT_PSK)
        self.want = rangetest.channel_hash("LongFast", rangetest.DEFAULT_PSK)

    def test_round_trip_range_test_packet(self):
        data = build_data(rangetest.PORT_RANGE_TEST, b"seq 7")
        frame = build_frame(0xA1B2C3D4, 0x11223344, data, self.key)
        packet = rangetest.decode(frame, self.key, self.want)
        self.assertEqual(packet.node_num, 0xA1B2C3D4)
        self.assertEqual(packet.sender, "!a1b2c3d4")
        self.assertEqual(packet.portnum, rangetest.PORT_RANGE_TEST)
        self.assertEqual(packet.seq, 7)
        self.assertEqual(packet.text, "seq 7")
        self.assertEqual(packet.hop_limit, 3)
        self.assertEqual(packet.hop_start, 3)

    def test_text_message_has_no_seq(self):
        data = build_data(1, b"hello")  # TEXT_MESSAGE_APP
        frame = build_frame(0x01020304, 0x55, data, self.key)
        packet = rangetest.decode(frame, self.key, self.want)
        self.assertEqual(packet.portnum, 1)
        self.assertIsNone(packet.seq)
        self.assertEqual(packet.text, "hello")

    def test_wrong_channel_hash_keeps_header_only(self):
        data = build_data(rangetest.PORT_RANGE_TEST, b"seq 1")
        frame = build_frame(0x01020304, 0x55, data, self.key)
        packet = rangetest.decode(frame, self.key, want_hash=(self.want ^ 0xFF) & 0xFF)
        self.assertEqual(packet.node_num, 0x01020304)
        self.assertIsNone(packet.portnum)
        self.assertIsNone(packet.seq)

    def test_no_key_keeps_header_only(self):
        data = build_data(rangetest.PORT_RANGE_TEST, b"seq 1")
        frame = build_frame(0x0A0B0C0D, 0x99, data, self.key)
        packet = rangetest.decode(frame, None)
        self.assertEqual(packet.node_num, 0x0A0B0C0D)
        self.assertIsNone(packet.portnum)

    def test_wrong_key_is_rejected_not_misread(self):
        data = build_data(rangetest.PORT_RANGE_TEST, b"seq 3")
        frame = build_frame(0x0A0B0C0D, 0x99, data, self.key)
        other = bytes((b ^ 0x5A) for b in self.key)
        packet = rangetest.decode(frame, other)  # no want_hash, so it tries to decrypt
        self.assertIsNone(packet.portnum)  # garbage plaintext fails parse_data

    def test_short_frame_is_not_meshtastic(self):
        self.assertIsNone(rangetest.decode(b"\x00" * 10, self.key, self.want))


class Protobuf(unittest.TestCase):
    def test_truncated_length_field_rejected(self):
        with self.assertRaises(ValueError):
            rangetest.parse_data(b"\x12\x7f\x01\x02")  # says 127 bytes, has 2

    def test_zero_portnum_rejected(self):
        with self.assertRaises(ValueError):
            rangetest.parse_data(build_data(0, b""))


class Metrics(unittest.TestCase):
    def test_sequence_gap_is_counted_as_loss(self):
        records = [
            {"sender": "!aa", "seq": 1, "snr": -5.0, "rssi": -90},
            {"sender": "!aa", "seq": 2, "snr": -7.0, "rssi": -92},
            {"sender": "!aa", "seq": 4, "snr": -11.0, "rssi": -99},  # 3 missing
        ]
        summary = rangetest.summarize(records)
        self.assertEqual(len(summary), 1)
        stats = summary[0]
        self.assertEqual(stats["range_packets"], 3)
        self.assertEqual(stats["expected"], 4)
        self.assertEqual(stats["lost"], 1)
        self.assertEqual(stats["delivery"], 0.75)
        self.assertEqual(stats["snr_best"], -5.0)
        self.assertEqual(stats["snr_worst"], -11.0)


class Presets(unittest.TestCase):
    def test_presets_are_radio_valid(self):
        for key, (label, sf, bw, coding) in rangetest.PRESETS.items():
            self.assertIn(bw, rangetest.BANDWIDTHS, key)
            self.assertIn(sf, rangetest.SPREADINGS, key)
            self.assertIn(coding, rangetest.CODINGS, key)

    def test_custom_ranges_cover_yyc_longmodturbo(self):
        # YYC Mesh runs preset-off SF11 / BW500 / CR4/8; custom must allow it.
        self.assertIn(11, rangetest.SPREADINGS)
        self.assertIn(500, rangetest.BANDWIDTHS)
        self.assertIn(8, rangetest.CODINGS)

    def test_custom_defaults_are_valid(self):
        self.assertIn(rangetest.DEFAULT_CUSTOM_SF, rangetest.SPREADINGS)
        self.assertIn(rangetest.DEFAULT_CUSTOM_BW, rangetest.BANDWIDTHS)
        self.assertIn(rangetest.DEFAULT_CUSTOM_CR, rangetest.CODINGS)


if __name__ == "__main__":
    unittest.main()
