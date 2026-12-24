"""Offline characterization of the installed candidate's I2C guard.

Register snapshots and IRQ calls are injected manually; this does not model
physical interrupt delivery, reproduce a device freeze, or verify installation.
"""
import struct
import unittest

from test_gd32_i2c_guard_experiment import GUARD, TX_POINTER
from test_gd32_i2c_mmio import ADDR, CTL1, STOP, TBE, I2CRegisterExperiment
from test_m79_hid_only_volume import hid_only_image


class GuardLatchTest(I2CRegisterExperiment):
    @classmethod
    def setUpClass(cls):
        cls.image = hid_only_image()

    def test_guard_masks_buffer_irq_and_stop_does_not_restore_it(self):
        self.cpu.mem_write(TX_POINTER, b"\x00" * 4)
        self.irq(ADDR | TBE, stat1=4)
        for _ in range(15):
            self.irq(TBE, stat1=4)
        self.assertEqual(bytes(self.cpu.mem_read(GUARD + 1, 1)), b"\x01")
        self.assertEqual(struct.unpack("<I", self.cpu.mem_read(CTL1, 4))[0] & 0x400, 0)
        # STOP/event IRQ is injected independently of the disabled buffer IRQ.
        self.irq(STOP)
        self.assertEqual(struct.unpack("<I", self.cpu.mem_read(CTL1, 4))[0] & 0x400, 0)


if __name__ == "__main__":
    unittest.main()
