"""Offline decoder for a proposed status frame; no hardware access."""

from dataclasses import dataclass
from functools import reduce
from operator import xor


@dataclass(frozen=True)
class K11Status:
    output: str
    output_flags: int
    po_volume: int
    lo_se_volume: int
    input_mode: int


def decode_status_report(report: bytes, expected_sequence: int) -> K11Status:
    """Decode the experimental eight-byte frame from one complete HID report."""
    if not 1 <= expected_sequence <= 255:
        raise ValueError("invalid expected sequence")
    if len(report) != 32 or report[0] != 1:
        raise ValueError("unexpected HID report")
    if report[7] != expected_sequence or report[8] != 8:
        raise ValueError("sequence or length mismatch")
    payload = report[9:17]
    if payload[:3] != b"K1\x01" or reduce(xor, payload, 0) != 0:
        raise ValueError("status signature, version, or checksum mismatch")
    flags, po, lo, input_mode = payload[3:7]
    if po > 99 or lo > 99:
        raise ValueError("volume outside 0..99")
    output = {0: "PO", 2: "LO SE"}.get(flags & 3)
    if output is None:
        raise ValueError("unknown output mode")
    return K11Status(output, flags, po, lo, input_mode)
