"""Characterize a possible delayed-NACK ordering in the HID-only candidate.

Snapshots are injected by the test, not captured from hardware. In particular,
this does not establish whether a physical master can produce this ordering.
"""
import struct
import unittest

from test_gd32_i2c_mmio import CTL1, TBE
from test_gd32_i2c_nack_experiment import AERR, DRIVER, NackExperimentTest
from test_m79_hid_only_volume import hid_only_image


class DelayedNackCharacterization(NackExperimentTest):
    @classmethod
    def setUpClass(cls):
        cls.image = hid_only_image()
        cls.vector = struct.unpack_from("<I", cls.image, (16 + 34) * 4)[0]

    def test_error_irq_after_more_than_ten_loaded_bytes_is_fatal(self):
        self.start_status()
        while self.cpu.mem_read(DRIVER + 3, 1)[0] <= 10:
            self.irq(TBE, stat1=4)
        self.error_irq(AERR)
        self.assertEqual(self.fatal, [(b"E ", b"I2C1_ER_IRQHandler")])

    def test_transmit_ready_repeats_do_not_trip_idle_direction_guard(self):
        self.start_status()
        for _ in range(32):
            self.irq(TBE, stat1=4)
        self.assertGreater(self.cpu.mem_read(DRIVER + 3, 1)[0], 10)
        self.assertNotEqual(struct.unpack("<I", self.cpu.mem_read(CTL1, 4))[0] & 0x400, 0)


if __name__ == "__main__":
    unittest.main()
