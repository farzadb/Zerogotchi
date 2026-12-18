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
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import csv
import json
import os
import tempfile

import rangetest
import survey_privacy
import wifi


MAX_RECORDS = 20_000            # Bound memory on a long drive.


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


def save_survey(records):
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
    return final


def write_csv(path, records):
    columns = ["time", "sender", "name", "short", "hops", "direct", "rssi", "snr",
               "hop_limit", "hop_start", "latitude", "longitude", "accuracy"]
    handle = tempfile.NamedTemporaryFile(mode="w", prefix=".cov-", dir=path.parent,
                                         delete=False, encoding="utf-8", newline="")
    temporary = handle.name
    try:
        with handle:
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
                })
            handle.flush()
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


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
                         direct=len(direct)), tuple(records))


def run(label, spreading, bandwidth, coding, frequency, position, cancel, report):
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
                report(status("Private" if fix else "Locating"))
                cancel.wait(0.5)
                continue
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
                        })
                    else:
                        dropped += 1
                    report(status("Listening"))
            cancel.wait(0.045)
    attach_names(records, names)  # back-fill nodes named only after being heard
    saved = tuple(records)
    if saved:
        save_survey(saved)
    return Survey(status("Stopped"), saved)
