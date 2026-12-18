"""Passive Meshtastic range test and coverage survey over the LoRa cap.

Receive-only, like Meshmapping, but tuned to a Meshtastic channel instead of
MeshCore. Every CRC-valid frame on the channel's sync word is logged with its
signal (RSSI and SNR) and the current GPS fix. The over-the-air header is
cleartext, so the sender node and hop information are always available. When a
channel key is configured and the frame is on that channel, the payload is
decrypted (AES-CTR) far enough to read the port and, for Range Test packets,
the ``seq N`` sequence number. Gaps in the sequence are lost packets, which is
what makes this a range test: drive or walk away from a fixed sender and watch
where reception degrades.

The radio is never keyed for transmit; this only listens.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import base64
import csv
import json
import os
import re
import struct
import tempfile

import survey_privacy
import wifi


MESHTASTIC_SYNC = 0x2B          # Public Meshtastic LoRa sync word.
PREAMBLE = 16                   # Meshtastic uses a 16-symbol preamble.
HEADER = 16                     # Cleartext over-the-air header length in bytes.
PORT_RANGE_TEST = 66            # PortNum.RANGE_TEST_APP.
PORT_NODEINFO = 4               # PortNum.NODEINFO_APP (carries the node's name).
MAX_RECORDS = 10_000            # Bound memory on a long survey.

# This is a custom-radio receiver: the user sets spreading factor, bandwidth,
# coding rate and frequency directly to match the sender exactly (Meshtastic
# "preset off" — e.g. YYC Mesh's SF11 / BW500 / CR4/8 at 902.6875 MHz). Nodes
# only hear each other on matching radio values and frequency. Valid ranges,
# used to validate the stored settings:
SPREADINGS = (7, 8, 9, 10, 11, 12)
BANDWIDTHS = (62.5, 125, 250, 500)
CODINGS = (5, 6, 7, 8)          # coding denominator: 4/5 .. 4/8

DEFAULT_FREQUENCY = 906.875     # US LongFast slot, as a starting point only.
DEFAULT_CHANNEL = "LongFast"
DEFAULT_PSK = "AQ=="            # One-byte 0x01: the public default channel key.
DEFAULT_CUSTOM_SF = 11
DEFAULT_CUSTOM_BW = 250.0
DEFAULT_CUSTOM_CR = 5

# The published Meshtastic default channel key. A one-byte PSK of value N selects
# this key with its last byte advanced by N-1 (so 0x01 is this key unchanged).
DEFAULT_KEY = bytes.fromhex("d4f1bb3a20290759f0bcffabcf4e6901")

SEQ_TEXT = re.compile(rb"^seq (\d+)$")


@dataclass(frozen=True)
class Packet:
    node_num: int
    packet_id: int
    channel_hash: int
    hop_limit: int
    hop_start: int
    portnum: int | None = None
    text: str = ""
    seq: int | None = None
    long_name: str = ""
    short_name: str = ""
    user_id: str = ""

    @property
    def sender(self):
        return f"!{self.node_num:08x}"


@dataclass(frozen=True)
class Status:
    phase: str
    profile: str = ""
    packets: int = 0
    senders: int = 0
    range_packets: int = 0


@dataclass(frozen=True)
class Survey:
    status: Status
    records: tuple


def expand_key(psk):
    """Return the raw AES key for a base64 PSK, or None for no encryption."""
    raw = base64.b64decode(psk, validate=True)
    if len(raw) == 1:
        index = raw[0]
        if index == 0:
            return None
        key = bytearray(DEFAULT_KEY)
        key[-1] = (key[-1] + index - 1) & 0xFF
        return bytes(key)
    if len(raw) in (16, 32):
        return raw
    raise ValueError("Channel key must be 1, 16, or 32 bytes")


def channel_hash(name, psk):
    """One-byte channel hash: XOR of the name bytes and the expanded key bytes."""
    key = expand_key(psk)
    code = 0
    for byte in name.encode("utf-8"):
        code ^= byte
    for byte in key or b"":
        code ^= byte
    return code


def read_varint(data, pos):
    result = shift = 0
    while True:
        if pos >= len(data):
            raise ValueError("truncated varint")
        byte = data[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, pos
        shift += 7
        if shift > 63:
            raise ValueError("varint too long")


def parse_data(plain):
    """Parse a Meshtastic Data protobuf, returning (portnum, payload bytes).

    Raises ValueError if the bytes are not a plausible Data message, which is
    how a wrong key or a different channel is rejected.
    """
    portnum = 0
    payload = b""
    pos = 0
    while pos < len(plain):
        tag, pos = read_varint(plain, pos)
        field, wire = tag >> 3, tag & 0x07
        if wire == 0:
            value, pos = read_varint(plain, pos)
            if field == 1:
                portnum = value
        elif wire == 2:
            length, pos = read_varint(plain, pos)
            if length < 0 or pos + length > len(plain):
                raise ValueError("truncated field")
            chunk, pos = plain[pos:pos + length], pos + length
            if field == 2:
                payload = chunk
        elif wire == 5:
            pos += 4
        elif wire == 1:
            pos += 8
        else:
            raise ValueError("unsupported wire type")
    if not 0 < portnum <= 511:
        raise ValueError("implausible portnum")
    return portnum, payload


def decrypt(key, node_num, packet_id, ciphertext):
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    # CTR counter block: packet id (little-endian, 64-bit) then sender node
    # number (little-endian, 32-bit) then a zero 32-bit block counter.
    nonce = struct.pack("<QII", packet_id, node_num, 0)
    worker = Cipher(algorithms.AES(key), modes.CTR(nonce)).decryptor()
    return worker.update(ciphertext) + worker.finalize()


def parse_seq(payload):
    match = SEQ_TEXT.match(payload)
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def parse_user(payload):
    """Parse a Meshtastic NodeInfo ``User`` protobuf.

    Returns (id, long_name, short_name); any field absent from the message comes
    back empty. Raises ValueError on malformed bytes, exactly as parse_data does,
    so a bad decrypt is rejected rather than yielding a garbage name.
    """
    user_id = long_name = short_name = ""
    pos = 0
    while pos < len(payload):
        tag, pos = read_varint(payload, pos)
        field, wire = tag >> 3, tag & 0x07
        if wire == 2:
            length, pos = read_varint(payload, pos)
            if length < 0 or pos + length > len(payload):
                raise ValueError("truncated user field")
            chunk, pos = payload[pos:pos + length], pos + length
            if field == 1:
                user_id = chunk.decode("utf-8", "replace")
            elif field == 2:
                long_name = chunk.decode("utf-8", "replace")
            elif field == 3:
                short_name = chunk.decode("utf-8", "replace")
        elif wire == 0:
            _, pos = read_varint(payload, pos)
        elif wire == 5:
            pos += 4
        elif wire == 1:
            pos += 8
        else:
            raise ValueError("unsupported wire type")
    return user_id, long_name, short_name


def decode(frame, key, want_hash=None):
    """Decode one received frame into a Packet, or None if it is not Meshtastic.

    Header fields are always read. The payload is decrypted only when a key is
    given and (if want_hash is set) the frame is on that channel.
    """
    if len(frame) < HEADER:
        return None
    _dest, node_num, packet_id = struct.unpack_from("<III", frame, 0)
    flags, channel_hash_byte = frame[12], frame[13]
    ciphertext = frame[HEADER:]
    packet = Packet(node_num, packet_id, channel_hash_byte,
                    flags & 0x07, (flags >> 5) & 0x07)
    if not key or not ciphertext:
        return packet
    if want_hash is not None and channel_hash_byte != want_hash:
        return packet
    try:
        plain = decrypt(key, node_num, packet_id, ciphertext)
        portnum, payload = parse_data(plain)
    except ValueError:
        # Wrong key or a different channel: keep the cleartext header fields.
        return packet
    text = "".join(char for char in payload.decode("utf-8", "replace") if char.isprintable())
    seq = parse_seq(payload) if portnum == PORT_RANGE_TEST else None
    long_name = short_name = user_id = ""
    if portnum == PORT_NODEINFO:
        try:
            user_id, long_name, short_name = parse_user(payload)
        except ValueError:
            pass
    return Packet(node_num, packet_id, channel_hash_byte, flags & 0x07,
                  (flags >> 5) & 0x07, portnum, text, seq, long_name, short_name, user_id)


def summarize(records):
    """Per-sender range-test metrics: receptions, loss, and signal spread."""
    senders = {}
    for row in records:
        sender = row["sender"]
        stats = senders.setdefault(sender, {
            "sender": sender, "packets": 0, "range_packets": 0,
            "seqs": set(), "snr": [], "rssi": [],
        })
        stats["packets"] += 1
        if isinstance(row.get("snr"), (int, float)):
            stats["snr"].append(row["snr"])
        if isinstance(row.get("rssi"), (int, float)):
            stats["rssi"].append(row["rssi"])
        if isinstance(row.get("seq"), int):
            stats["range_packets"] += 1
            stats["seqs"].add(row["seq"])
    summary = []
    for stats in senders.values():
        seqs = stats.pop("seqs")
        snr, rssi = stats.pop("snr"), stats.pop("rssi")
        if seqs:
            expected = max(seqs) - min(seqs) + 1
            stats["seq_min"], stats["seq_max"] = min(seqs), max(seqs)
            stats["expected"] = expected
            stats["lost"] = expected - len(seqs)
            stats["delivery"] = round(len(seqs) / expected, 3)
        if snr:
            stats["snr_best"], stats["snr_worst"] = max(snr), min(snr)
            stats["snr_avg"] = round(sum(snr) / len(snr), 1)
        if rssi:
            stats["rssi_best"], stats["rssi_worst"] = max(rssi), min(rssi)
        summary.append(stats)
    return sorted(summary, key=lambda stats: -stats["packets"])


def save_survey(records):
    folder = wifi.DATA / "rangetest"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = f"{datetime.now(timezone.utc):%Y%m%d-%H%M%S}"
    with tempfile.NamedTemporaryFile(mode="w", prefix=".rt-", dir=folder, delete=False,
                                     encoding="utf-8") as output:
        temporary = output.name
        try:
            json.dump(records, output, allow_nan=False)
            output.flush()
            suffix = output.name[-8:]
            final = folder / f"rangetest-{stamp}-{suffix}.json"
            os.replace(temporary, final)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    write_csv(final.with_suffix(".csv"), records)
    return final


def write_csv(path, records):
    columns = ["time", "sender", "seq", "portnum", "rssi", "snr",
               "hop_limit", "hop_start", "latitude", "longitude", "accuracy", "payload"]
    with tempfile.NamedTemporaryFile(mode="w", prefix=".rt-", dir=path.parent, delete=False,
                                     encoding="utf-8", newline="") as output:
        temporary = output.name
        try:
            writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            for row in records:
                receiver = row.get("receiver") or [None, None, None]
                writer.writerow({
                    "time": row.get("time", ""), "sender": row.get("sender", ""),
                    "seq": row.get("seq", ""), "portnum": row.get("portnum", ""),
                    "rssi": row.get("rssi", ""), "snr": row.get("snr", ""),
                    "hop_limit": row.get("hop_limit", ""), "hop_start": row.get("hop_start", ""),
                    "latitude": receiver[0], "longitude": receiver[1], "accuracy": receiver[2],
                    "payload": row.get("payload", ""),
                })
            output.flush()
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


def saved_surveys():
    folder = wifi.DATA / "rangetest"
    return sorted((path for path in folder.glob("rangetest-*.json")
                   if not path.is_symlink() and path.is_file()), reverse=True)


def load_survey(path):
    required = {"time", "sender", "node_num", "seq", "portnum",
                "rssi", "snr", "hop_limit", "hop_start", "receiver"}
    try:
        records = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(records, list) or any(
            not isinstance(row, dict) or not required.issubset(row) for row in records
        ):
            raise ValueError("Invalid range-test survey")
    except (OSError, ValueError) as error:
        raise wifi.WifiError("Could not read the saved range-test survey") from error
    senders = {row["sender"] for row in records}
    ranged = sum(isinstance(row.get("seq"), int) for row in records)
    return Survey(Status("Saved", packets=len(records), senders=len(senders),
                         range_packets=ranged), tuple(records))


def run(label, spreading, bandwidth, coding, frequency, channel, psk, position, cancel, report):
    import lora

    profile = lora.Profile(frequency, bandwidth, spreading, coding, MESHTASTIC_SYNC, PREAMBLE)
    try:
        key = expand_key(psk)
        want_hash = channel_hash(channel, psk)
    except ValueError as error:
        raise wifi.WifiError("Fix the channel key in Settings") from error
    zones = survey_privacy.zones()
    records = []
    senders = set()
    range_packets = 0
    dropped = 0
    listening = False

    def status(phase):
        return Status(phase, f"{label} · {frequency:.7g} MHz",
                      len(records) + dropped, len(senders), range_packets)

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
                packet = decode(frame, key, want_hash)
                if packet:
                    senders.add(packet.sender)
                    if packet.seq is not None:
                        range_packets += 1
                    if len(records) < MAX_RECORDS:
                        records.append({
                            "time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                            "sender": packet.sender, "node_num": packet.node_num,
                            "seq": packet.seq, "portnum": packet.portnum,
                            "rssi": rssi, "snr": snr,
                            "hop_limit": packet.hop_limit, "hop_start": packet.hop_start,
                            "payload": packet.text,
                            "receiver": [fix.latitude, fix.longitude, fix.accuracy] if fix else None,
                        })
                    else:
                        dropped += 1
                    report(status("Listening"))
            cancel.wait(0.045)
    saved = tuple(records)
    if saved:
        save_survey(saved)
    return Survey(status("Stopped"), saved)
