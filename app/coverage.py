"""Passive Meshtastic mesh-coverage survey over the LoRa cap.

Like Range Test, but channel-agnostic and receive-only. For every frame on the
mesh's radio it reads the cleartext over-the-air header -- the originating node
and the hop count -- and logs where the packet was heard. A node heard with no
hops consumed is in direct radio range; a node heard only after one or more
relays is reachable through the mesh but not directly. Drive or walk the area to
map how much of the mesh each spot can hear.

The header is cleartext, so traffic on any channel counts, including channels
whose keys you do not have -- those nodes are logged by number. As a convenience
the public default channel (PSK "AQ==") is also decrypted just far enough to
read the NodeInfo a node broadcasts about itself, so default-channel nodes are
labelled with their name once heard; every other channel stays by number. The
radio is never keyed for transmit; this only listens.

Alongside the packets, the receiver's own position is sampled every few seconds
whether or not anything is heard, and saved as a GPX track of the walk or drive,
so a survey also shows where the mesh was silent.

Every frame is logged, rebroadcasts included, so one packet can appear several
times. Each record keeps the packet id, which its rebroadcasts share, and the
header's relay byte: the last byte of the id of the node that transmitted the
copy heard. Meshtastic 2.6 and later fill it in; 0 means not set. It tells which
node a relayed packet came from, so a survey shows where each relay is heard.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import csv
import json
import os
import tempfile
import time

import rangetest
import survey_privacy
import wifi


MAX_RECORDS = 20_000            # Bound memory on a long drive.
TRACK_INTERVAL = 5              # Default seconds between GPS track points.
TRACK_INTERVALS = (1, 2, 5, 10, 15, 30, 60)    # Choices offered in the menu.
TRACK_GAP = 30.0                # A longer dropout (or 3 intervals) starts a new segment.
MAX_TRACK_POINTS = 20_000       # About 28 hours at 5 s; 5.5 hours at 1 s.
RELAY_BYTE = 15                 # Header byte: last byte of the transmitting node's id.


def track_interval(setting):
    """The saved track-interval setting in seconds, or the default if it is
    unset or not one of the offered choices."""
    try:
        value = int(setting)
    except ValueError:
        return TRACK_INTERVAL
    return value if value in TRACK_INTERVALS else TRACK_INTERVAL


@dataclass(frozen=True)
class Status:
    phase: str
    profile: str = ""
    packets: int = 0
    nodes: int = 0
    direct: int = 0


@dataclass(frozen=True)
class Survey:
    status: Status
    records: tuple
    track_points: int = 0


class Track:
    """The receiver's own path: one GPS point every ``interval`` seconds,
    independent of packets.

    Points are grouped into segments. A new segment starts after a gap with no
    fix longer than ``gap`` seconds, or after ``pause()`` (a Private Zone), so a
    map never draws a straight line across a dropout or through a private area.
    By default ``gap`` is 30 seconds, or three intervals if that is longer, so a
    slow interval does not split the track at every point.
    """

    def __init__(self, interval=TRACK_INTERVAL, gap=None, limit=MAX_TRACK_POINTS):
        if gap is None:
            gap = max(TRACK_GAP, 3 * interval)
        self.interval, self.gap, self.limit = interval, gap, limit
        self.segments = []
        self.points = 0
        self.last = None            # Monotonic time of the last point.
        self.last_fix = None        # received_at of the fix behind it.
        self.broken = True          # The next point opens a new segment.

    def add(self, fix, now, when=None):
        """Log ``fix`` if a point is due; return whether one was logged."""
        if fix is None or self.points >= self.limit:
            return False
        if self.last is not None and now - self.last < self.interval:
            return False
        if fix.received_at == self.last_fix:
            return False            # Same fix as last time: nothing new to log.
        if self.broken or now - self.last > self.gap:
            self.segments.append([])
            self.broken = False
        when = when or datetime.now(timezone.utc)
        self.segments[-1].append({
            "time": when.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "latitude": fix.latitude, "longitude": fix.longitude,
            "altitude": fix.altitude, "accuracy": fix.accuracy,
        })
        self.points += 1
        self.last, self.last_fix = now, fix.received_at
        return True

    def pause(self):
        """End the current segment; the next point starts a fresh one."""
        self.broken = True


def hops_used(hop_start, hop_limit):
    """Hops a packet travelled before reaching us; 0 means heard directly."""
    return max(0, (hop_start or 0) - (hop_limit or 0))


def name_from(packet):
    """A (node_num, long, short) name learned from a trusted NodeInfo, else None.

    Only NodeInfo frames that decrypted on the default channel carry a name, and
    only when the ``User.id`` inside matches the sender in the cleartext header:
    that match is the proof the decrypt was genuine, so a frame on another
    channel (wrong key -> garbage) can never inject a bogus name.
    """
    if packet.portnum != rangetest.PORT_NODEINFO:
        return None
    if packet.user_id != packet.sender:
        return None
    long_name = packet.long_name.strip()
    short = packet.short_name.strip()
    if not long_name and not short:
        return None
    return packet.node_num, long_name, short


def attach_names(records, names):
    """Label every sighting with its node's learned name, back-filling earlier
    sightings heard before that node's NodeInfo arrived."""
    for row in records:
        long_name, short = names.get(row.get("node_num"), ("", ""))
        row["name"], row["short"] = long_name, short
    return records


def summarize(records):
    """Per-node coverage: direct vs relayed, hop reach, and signal spread."""
    nodes = {}
    for row in records:
        sender = row["sender"]
        used = hops_used(row.get("hop_start"), row.get("hop_limit"))
        node = nodes.setdefault(sender, {
            "sender": sender, "name": "", "short": "", "packets": 0,
            "snr": [], "rssi": [], "min_hops": used, "direct": False,
        })
        if not node["name"] and row.get("name"):
            node["name"] = row["name"]
        if not node["short"] and row.get("short"):
            node["short"] = row["short"]
        node["packets"] += 1
        node["min_hops"] = min(node["min_hops"], used)
        if used == 0:
            node["direct"] = True
        if isinstance(row.get("snr"), (int, float)):
            node["snr"].append(row["snr"])
        if isinstance(row.get("rssi"), (int, float)):
            node["rssi"].append(row["rssi"])
    summary = []
    for node in nodes.values():
        snr, rssi = node.pop("snr"), node.pop("rssi")
        if rssi:
            node["rssi_best"], node["rssi_worst"] = max(rssi), min(rssi)
        if snr:
            node["snr_best"] = max(snr)
            node["snr_avg"] = round(sum(snr) / len(snr), 1)
        summary.append(node)
    # Direct nodes first, then by fewest hops, then by strongest signal.
    return sorted(summary, key=lambda node: (
        not node["direct"], node["min_hops"], -(node.get("rssi_best") or -999)))


def save_survey(records, segments=()):
    """Save the packets as JSON and CSV, plus the GPS track as GPX when there
    is one. All three share a name, so they sort and open together."""
    folder = wifi.DATA / "coverage"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = f"{datetime.now(timezone.utc):%Y%m%d-%H%M%S}"
    handle = tempfile.NamedTemporaryFile(mode="w", prefix=".cov-", dir=folder,
                                         delete=False, encoding="utf-8")
    temporary = handle.name
    try:
        with handle:
            json.dump(records, handle, allow_nan=False)
            handle.flush()
        final = folder / f"coverage-{stamp}-{temporary[-8:]}.json"
        os.replace(temporary, final)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    write_csv(final.with_suffix(".csv"), records)
    if any(segments):
        write_gpx(final.with_suffix(".gpx"), segments, f"Mesh Coverage {stamp}")
    return final


def _write_atomically(path, write):
    """Write ``path`` through a temporary file so a crash never leaves half a file."""
    handle = tempfile.NamedTemporaryFile(mode="w", prefix=".cov-", dir=path.parent,
                                         delete=False, encoding="utf-8", newline="")
    temporary = handle.name
    try:
        with handle:
            write(handle)
            handle.flush()
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def relay_hex(value):
    """The relay byte as two hex digits, or "" when it is missing or not set."""
    return f"{value:02x}" if isinstance(value, int) and 0 < value < 256 else ""


def write_csv(path, records):
    columns = ["time", "sender", "name", "short", "hops", "direct", "rssi", "snr",
               "hop_limit", "hop_start", "latitude", "longitude", "accuracy",
               "id", "relay"]

    def write(handle):
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in records:
            receiver = row.get("receiver") or [None, None, None]
            used = hops_used(row.get("hop_start"), row.get("hop_limit"))
            writer.writerow({
                "time": row.get("time", ""), "sender": row.get("sender", ""),
                "name": row.get("name", ""), "short": row.get("short", ""),
                "hops": used, "direct": int(used == 0),
                "rssi": row.get("rssi", ""), "snr": row.get("snr", ""),
                "hop_limit": row.get("hop_limit", ""), "hop_start": row.get("hop_start", ""),
                "latitude": receiver[0], "longitude": receiver[1], "accuracy": receiver[2],
                "id": row.get("id", ""), "relay": relay_hex(row.get("relay")),
            })

    _write_atomically(path, write)


def write_gpx(path, segments, name):
    """Write the track as GPX 1.1, one <trkseg> per unbroken stretch."""
    def write(handle):
        handle.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                     '<gpx version="1.1" creator="Zerogotchi" '
                     'xmlns="http://www.topografix.com/GPX/1/1">\n'
                     f'  <trk>\n    <name>{name}</name>\n')
        for segment in segments:
            if not segment:
                continue
            handle.write("    <trkseg>\n")
            for point in segment:
                handle.write(f'      <trkpt lat="{point["latitude"]:.7f}" lon="{point["longitude"]:.7f}">'
                             f'<ele>{point["altitude"]:.1f}</ele><time>{point["time"]}</time></trkpt>\n')
            handle.write("    </trkseg>\n")
        handle.write("  </trk>\n</gpx>\n")

    _write_atomically(path, write)


def track_points(path):
    """Points in the GPX track saved beside a survey; 0 if it has none."""
    gpx = path.with_suffix(".gpx")
    try:
        if gpx.is_symlink() or not gpx.is_file():
            return 0
        return gpx.read_text(encoding="utf-8").count("<trkpt ")
    except (OSError, ValueError):
        return 0


def saved_surveys():
    folder = wifi.DATA / "coverage"
    return sorted((path for path in folder.glob("coverage-*.json")
                   if not path.is_symlink() and path.is_file()), reverse=True)


def load_survey(path):
    required = {"time", "sender", "node_num", "hop_limit", "hop_start",
                "rssi", "snr", "receiver"}
    try:
        records = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(records, list) or any(
            not isinstance(row, dict) or not required.issubset(row) for row in records
        ):
            raise ValueError("Invalid coverage survey")
    except (OSError, ValueError) as error:
        raise wifi.WifiError("Could not read the saved coverage survey") from error
    nodes = {row["sender"] for row in records}
    direct = {row["sender"] for row in records
              if hops_used(row.get("hop_start"), row.get("hop_limit")) == 0}
    return Survey(Status("Saved", packets=len(records), nodes=len(nodes),
                         direct=len(direct)), tuple(records), track_points(path))


def run(label, spreading, bandwidth, coding, frequency, position, cancel, report,
        track_interval=TRACK_INTERVAL):
    import lora

    profile = lora.Profile(frequency, bandwidth, spreading, coding,
                           rangetest.MESHTASTIC_SYNC, rangetest.PREAMBLE)
    zones = survey_privacy.zones()
    # The public default channel (PSK "AQ==") is decrypted only far enough to
    # read the NodeInfo names nodes broadcast; every other channel stays
    # header-only. Independent of the radio preset, so a custom default works.
    key = rangetest.expand_key(rangetest.DEFAULT_PSK)
    names = {}
    records = []
    track = Track(track_interval)
    nodes = set()
    direct = set()
    dropped = 0
    listening = False

    def status(phase):
        return Status(phase, f"{label} · {frequency:.7g} MHz",
                      len(records) + dropped, len(nodes), len(direct))

    with lora.open_receiver() as radio:
        while not cancel.is_set():
            fix = position()
            if zones and (fix is None or survey_privacy.private(fix, zones)):
                if listening:
                    radio.standby()
                    listening = False
                track.pause()       # No points in, or lines through, a zone.
                report(status("Private" if fix else "Locating"))
                cancel.wait(0.5)
                continue
            track.add(fix, time.monotonic())
            if not listening:
                radio.tune(profile)
                listening = True
                report(status("Listening"))
            received = radio.packet()
            if received:
                frame, rssi, snr = received
                packet = rangetest.decode(frame, key)  # default key: for names
                if packet:
                    nodes.add(packet.sender)
                    learned = name_from(packet)
                    if learned:
                        names[learned[0]] = (learned[1], learned[2])
                    used = hops_used(packet.hop_start, packet.hop_limit)
                    if used == 0:
                        direct.add(packet.sender)
                    if len(records) < MAX_RECORDS:
                        name, short = names.get(packet.node_num, ("", ""))
                        records.append({
                            "time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                            "sender": packet.sender, "node_num": packet.node_num,
                            "name": name, "short": short,
                            "hop_limit": packet.hop_limit, "hop_start": packet.hop_start,
                            "rssi": rssi, "snr": snr,
                            "receiver": [fix.latitude, fix.longitude, fix.accuracy] if fix else None,
                            # decode() only returns a Packet for a full header,
                            # so the relay byte is there.
                            "id": packet.packet_id, "relay": frame[RELAY_BYTE],
                        })
                    else:
                        dropped += 1
                    report(status("Listening"))
            cancel.wait(0.045)
    attach_names(records, names)  # back-fill nodes named only after being heard
    saved = tuple(records)
    # A track with no packets is still worth keeping: it maps where the mesh
    # was silent.
    if saved or track.points:
        save_survey(saved, track.segments)
    return Survey(status("Stopped"), saved, track.points)
