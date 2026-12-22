"""Offline tests using synthetic reports only."""

import unittest
from functools import reduce
from operator import xor

from k11_readback_model import K11Status, decode_status_report


def report(payload: bytes, seq=0x72):
    frame = bytearray(32)
    frame[0], frame[7], frame[8] = 1, seq, len(payload)
    frame[9:9 + len(payload)] = payload
    return bytes(frame)


def payload(flags=0x0C, po=28, lo=49, input_mode=2):
    values = b"K1\x01" + bytes((flags, po, lo, input_mode))
    return values + bytes((reduce(xor, values, 0),))


class StatusDecoderTest(unittest.TestCase):
    def test_po_and_lo(self):
        self.assertEqual(decode_status_report(report(payload()), 0x72),
                         K11Status("PO", 0x0C, 28, 49, 2))
        self.assertEqual(decode_status_report(report(payload(flags=0x12)), 0x72),
                         K11Status("LO SE", 0x12, 28, 49, 2))

    def test_rejects_wrong_sequence_length_and_signature(self):
        for frame, seq in ((report(payload()), 0x71), (report(payload()[:-1]), 0x72),
                           (report(b"NO" + payload()[2:]), 0x72), (b"", 0x72)):
            with self.assertRaises(ValueError):
                decode_status_report(frame, seq)

    def test_rejects_bad_checksum_unknown_output_and_bad_volume(self):
        broken = bytearray(payload())
        broken[4] ^= 1
        for data in (bytes(broken), payload(flags=1), payload(po=100), payload(lo=100)):
            with self.assertRaises(ValueError):
                decode_status_report(report(data), 0x72)


if __name__ == "__main__":
    unittest.main()
