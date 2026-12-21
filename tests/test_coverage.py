"""Offline tests for the Meshtastic mesh-coverage decoder, metrics and track.

Coverage classifies each node by how many hops its packets travelled (0 = heard
directly), decrypting only default-channel NodeInfo for names. These exercise
that classification, the header-only decode, name learning, a survey save/load
round-trip, the packet id and relay byte, and the GPS track log (throttling,
segments, GPX output, and the capture loop against a fake radio and clock),
with no radio.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from xml.etree import ElementTree
import csv
import struct
import sys
import tempfile
import unittest

import coverage
import rangetest


def build_frame(node_num, packet_id, hop_limit, hop_start, relay=0):
    # Cleartext header + arbitrary ciphertext; coverage reads only the header.
    # The last header byte is the relay byte (0 = not set).
    flags = (hop_limit & 0x07) | ((hop_start & 0x07) << 5)
    header = struct.pack("<III", 0xFFFFFFFF, node_num, packet_id)
    header += bytes([flags, 0, 0, relay])
    return header + b"\x00" * 8


def _varint(value):
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        out.append(byte | 0x80 if value else byte)
        if not value:
            return bytes(out)


def _field_str(field, text):
    data = text.encode("utf-8")
    return bytes([(field << 3) | 2]) + _varint(len(data)) + data


def build_nodeinfo_frame(node_num, packet_id, user_id, long_name, short_name,
                         hop_limit=3, hop_start=3, portnum=rangetest.PORT_NODEINFO):
    # A real NodeInfo frame: a User protobuf wrapped in a Data message, encrypted
    # with the public default-channel key (AES-CTR is symmetric, so encrypt and
    # decrypt are the same call) and framed behind the cleartext header.
    user = _field_str(1, user_id) + _field_str(2, long_name) + _field_str(3, short_name)
    data = bytes([(1 << 3) | 0]) + _varint(portnum)
    data += bytes([(2 << 3) | 2]) + _varint(len(user)) + user
    key = rangetest.expand_key(rangetest.DEFAULT_PSK)
    cipher = rangetest.decrypt(key, node_num, packet_id, data)
    flags = (hop_limit & 0x07) | ((hop_start & 0x07) << 5)
    header = struct.pack("<III", 0xFFFFFFFF, node_num, packet_id) + bytes([flags, 0, 0, 0])
    return header + cipher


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


class Names(unittest.TestCase):
    KEY = rangetest.expand_key(rangetest.DEFAULT_PSK)

    def test_default_channel_nodeinfo_yields_a_name(self):
        frame = build_nodeinfo_frame(0xA1B2C3D4, 0x99, "!a1b2c3d4",
                                     "Front Paddock", "FPdk")
        packet = rangetest.decode(frame, self.KEY)
        self.assertEqual(packet.portnum, rangetest.PORT_NODEINFO)
        self.assertEqual(packet.long_name, "Front Paddock")
        self.assertEqual(packet.short_name, "FPdk")
        self.assertEqual(packet.user_id, "!a1b2c3d4")
        self.assertEqual(coverage.name_from(packet),
                         (0xA1B2C3D4, "Front Paddock", "FPdk"))

    def test_name_rejected_when_embedded_id_is_not_the_sender(self):
        # A NodeInfo whose User.id does not match the header's sender cannot be
        # trusted (it is how a wrong-key garbage decrypt is caught).
        frame = build_nodeinfo_frame(0xA1B2C3D4, 0x99, "!deadbeef", "Spoof", "Spf")
        packet = rangetest.decode(frame, self.KEY)
        self.assertIsNone(coverage.name_from(packet))

    def test_non_nodeinfo_packet_has_no_name(self):
        frame = build_nodeinfo_frame(0xA1B2C3D4, 0x99, "!a1b2c3d4", "x", "x",
                                     portnum=1)  # TEXT_MESSAGE_APP
        packet = rangetest.decode(frame, self.KEY)
        self.assertIsNone(coverage.name_from(packet))

    def test_header_only_decode_never_names(self):
        # Without a key (or on another channel) there is no payload to read.
        frame = build_nodeinfo_frame(0xA1B2C3D4, 0x99, "!a1b2c3d4", "Barn", "Barn")
        packet = rangetest.decode(frame, None)
        self.assertIsNone(packet.portnum)
        self.assertIsNone(coverage.name_from(packet))

    def test_attach_names_backfills_earlier_sightings(self):
        records = [
            {"node_num": 1, "sender": "!01"},
            {"node_num": 2, "sender": "!02"},
            {"node_num": 1, "sender": "!01"},
        ]
        coverage.attach_names(records, {1: ("Barn", "Barn")})
        self.assertEqual(records[0]["name"], "Barn")
        self.assertEqual(records[2]["short"], "Barn")
        self.assertEqual(records[1]["name"], "")  # a node with no NodeInfo stays blank

    def test_summary_carries_the_learned_name(self):
        records = [
            {"sender": "!01", "node_num": 1, "name": "Barn", "short": "Barn",
             "hop_start": 3, "hop_limit": 3, "rssi": -40, "snr": 6.0},
            {"sender": "!01", "node_num": 1, "name": "", "short": "",
             "hop_start": 3, "hop_limit": 3, "rssi": -50, "snr": 5.0},
        ]
        node = coverage.summarize(records)[0]
        self.assertEqual(node["name"], "Barn")  # first non-empty wins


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
        self.assertEqual(survey.track_points, 0)   # no track given, no .gpx written


class RelayByte(unittest.TestCase):
    def test_relay_is_two_hex_digits(self):
        self.assertEqual(coverage.relay_hex(0xF3), "f3")
        self.assertEqual(coverage.relay_hex(0x05), "05")

    def test_unset_or_missing_relay_is_blank(self):
        # 0 is what firmware before Meshtastic 2.6 sends; older surveys have none.
        for value in (0, None, 256, -1, "f3"):
            self.assertEqual(coverage.relay_hex(value), "")

    def test_csv_carries_id_and_relay(self):
        records = (
            {"time": "2026-01-01 00:00:00", "sender": "!aa", "hop_limit": 3,
             "hop_start": 3, "rssi": -40, "snr": 6.0, "receiver": None,
             "id": 4660, "relay": 0xF3},
            # A record from a survey saved before id and relay were logged.
            {"time": "2026-01-01 00:00:01", "sender": "!bb", "hop_limit": 1,
             "hop_start": 3, "rssi": -80, "snr": -1.0, "receiver": None},
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "survey.csv"
            coverage.write_csv(path, records)
            with path.open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
        self.assertEqual(list(rows[0])[-2:], ["id", "relay"])
        self.assertEqual((rows[0]["id"], rows[0]["relay"]), ("4660", "f3"))
        self.assertEqual((rows[1]["id"], rows[1]["relay"]), ("", ""))


def fix(received_at, latitude=51.0, longitude=-114.0):
    return SimpleNamespace(latitude=latitude, longitude=longitude, altitude=1040.0,
                           accuracy=5.0, received_at=received_at)


class TrackLog(unittest.TestCase):
    def test_points_are_throttled_to_the_interval(self):
        track = coverage.Track(interval=5)
        for now in (0, 1, 4.9, 5, 9.9, 10):
            track.add(fix(now), now)
        self.assertEqual(track.points, 3)          # at 0, 5 and 10
        self.assertEqual(len(track.segments), 1)

    def test_no_fix_logs_nothing(self):
        track = coverage.Track()
        self.assertFalse(track.add(None, 0))
        self.assertEqual(track.points, 0)

    def test_a_stale_repeated_fix_is_not_logged_twice(self):
        track = coverage.Track(interval=5)
        same = fix(received_at=100)
        self.assertTrue(track.add(same, 0))
        self.assertFalse(track.add(same, 6))

    def test_a_long_dropout_starts_a_new_segment(self):
        track = coverage.Track(interval=5, gap=30)
        for now in (0, 5, 10, 50, 55):            # nothing between 10 and 50
            track.add(fix(now), now)
        self.assertEqual([len(segment) for segment in track.segments], [3, 2])

    def test_pause_starts_a_new_segment(self):
        track = coverage.Track(interval=5, gap=30)
        track.add(fix(0), 0)
        track.pause()                              # e.g. entered a Private Zone
        track.add(fix(6), 6)
        self.assertEqual([len(segment) for segment in track.segments], [1, 1])

    def test_point_limit_bounds_memory(self):
        track = coverage.Track(interval=1, limit=2)
        for now in range(5):
            track.add(fix(now), now)
        self.assertEqual(track.points, 2)

    def test_slow_interval_does_not_split_every_point(self):
        track = coverage.Track(interval=60)        # gap defaults to 3 intervals
        for now in (0, 60, 120, 180):
            track.add(fix(now), now)
        self.assertEqual([len(segment) for segment in track.segments], [4])

    def test_fast_interval_keeps_the_30_second_gap(self):
        self.assertEqual(coverage.Track(interval=1).gap, coverage.TRACK_GAP)

    def test_point_carries_position_and_utc_time(self):
        track = coverage.Track()
        track.add(fix(0, 51.5, -114.25), 0, when=datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc))
        point = track.segments[0][0]
        self.assertEqual((point["latitude"], point["longitude"]), (51.5, -114.25))
        self.assertEqual(point["time"], "2026-01-02T03:04:05Z")


class TrackIntervalSetting(unittest.TestCase):
    def test_default_is_five_seconds(self):
        self.assertEqual(coverage.TRACK_INTERVAL, 5)
        self.assertIn(coverage.TRACK_INTERVAL, coverage.TRACK_INTERVALS)

    def test_saved_choice_is_used(self):
        self.assertEqual(coverage.track_interval("2"), 2)
        self.assertEqual(coverage.track_interval("60"), 60)

    def test_unset_or_invalid_falls_back_to_default(self):
        for setting in ("", "abc", "0", "-5", "7", "2.5"):
            self.assertEqual(coverage.track_interval(setting), coverage.TRACK_INTERVAL, setting)


class Gpx(unittest.TestCase):
    NS = {"gpx": "http://www.topografix.com/GPX/1/1"}

    def test_gpx_has_one_trkseg_per_segment(self):
        segments = [
            [{"time": "2026-01-01T00:00:00Z", "latitude": 51.0, "longitude": -114.0, "altitude": 1040.0},
             {"time": "2026-01-01T00:00:05Z", "latitude": 51.0001, "longitude": -114.0001, "altitude": 1041.5}],
            [],                                    # empty segments are skipped
            [{"time": "2026-01-01T00:01:00Z", "latitude": 51.001, "longitude": -114.001, "altitude": 1039.0}],
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "track.gpx"
            coverage.write_gpx(path, segments, "Mesh Coverage test")
            root = ElementTree.parse(path).getroot()
        trksegs = root.findall("gpx:trk/gpx:trkseg", self.NS)
        self.assertEqual([len(seg.findall("gpx:trkpt", self.NS)) for seg in trksegs], [2, 1])
        first = trksegs[0].find("gpx:trkpt", self.NS)
        self.assertEqual((float(first.get("lat")), float(first.get("lon"))), (51.0, -114.0))
        self.assertEqual(first.find("gpx:time", self.NS).text, "2026-01-01T00:00:00Z")
        self.assertEqual(root.find("gpx:trk/gpx:name", self.NS).text, "Mesh Coverage test")


class FakeRadio:
    def __init__(self, frames=()):
        self.standbys = 0
        self.frames = list(frames)

    def tune(self, profile):
        pass

    def standby(self):
        self.standbys += 1

    def packet(self):
        if self.frames:                            # (frame, rssi, snr)
            return self.frames.pop(0), -110.0, -12.25
        return None                                # a silent mesh


class FakeClock:
    """Stands in for both time.monotonic and the cancel event: each wait()
    advances the clock, and the run is cancelled once ``stop`` is reached."""

    def __init__(self, stop):
        self.now, self.stop = 0.0, stop

    def monotonic(self):
        return self.now

    def wait(self, seconds):
        self.now += seconds

    def is_set(self):
        return self.now >= self.stop


class RunLogsTrack(unittest.TestCase):
    def run_survey(self, stop, private=lambda now: False, frames=(), **options):
        clock = FakeClock(stop)
        radio = FakeRadio(frames)

        @contextmanager
        def open_receiver():
            yield radio

        lora = SimpleNamespace(Profile=lambda *args: args, open_receiver=open_receiver)
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(sys.modules, {"lora": lora}), \
                mock.patch.object(coverage.wifi, "DATA", Path(tmp)), \
                mock.patch.object(coverage.time, "monotonic", clock.monotonic), \
                mock.patch.object(coverage.survey_privacy, "zones", lambda: ["zone"]), \
                mock.patch.object(coverage.survey_privacy, "private",
                                  lambda point, zones: private(clock.now)):
            survey = coverage.run("SF11 BW250", 11, 250, 5, 906.875,
                                  lambda: fix(clock.now), clock, lambda status: None, **options)
            saved = coverage.saved_surveys()
            loaded = coverage.load_survey(saved[0]) if saved else None
            gpx = saved[0].with_suffix(".gpx").read_text(encoding="utf-8") if saved else ""
        return survey, loaded, gpx, radio

    def test_track_is_logged_with_no_packets_heard(self):
        survey, loaded, gpx, _ = self.run_survey(stop=21)
        self.assertEqual(survey.records, ())
        self.assertEqual(survey.track_points, 5)   # about every 5 s over 21 s
        self.assertIsNotNone(loaded)               # saved despite no packets
        self.assertEqual(loaded.track_points, 5)
        self.assertEqual(gpx.count("<trkseg>"), 1)

    def test_chosen_interval_sets_the_point_rate(self):
        survey, _, gpx, _ = self.run_survey(stop=21, track_interval=2)
        self.assertEqual(survey.track_points, 11)  # 0, 2, 4 ... 20
        self.assertEqual(gpx.count("<trkseg>"), 1)

    def test_private_zone_pauses_and_splits_the_track(self):
        survey, _, gpx, radio = self.run_survey(stop=19, private=lambda now: 7 <= now < 12)
        self.assertEqual(survey.track_points, 4)   # 0, 5 | 12, 17: none inside the zone
        self.assertEqual(gpx.count("<trkseg>"), 2)
        self.assertEqual(radio.standbys, 1)

    def test_packets_keep_their_id_and_relay_byte(self):
        frames = [
            build_frame(0xA1B2C3D4, 0x1234, hop_limit=3, hop_start=3, relay=0xD4),
            build_frame(0x11223344, 0x5678, hop_limit=1, hop_start=4, relay=0x9C),
            build_frame(0x55667788, 0x9ABC, hop_limit=2, hop_start=3),  # relay not set
        ]
        survey, loaded, _, _ = self.run_survey(stop=1, frames=frames)
        logged = [(row["sender"], row["id"], row["relay"]) for row in survey.records]
        self.assertEqual(logged, [("!a1b2c3d4", 0x1234, 0xD4),
                                  ("!11223344", 0x5678, 0x9C),
                                  ("!55667788", 0x9ABC, 0)])
        self.assertEqual([row["relay"] for row in loaded.records], [0xD4, 0x9C, 0])


if __name__ == "__main__":
    unittest.main()
