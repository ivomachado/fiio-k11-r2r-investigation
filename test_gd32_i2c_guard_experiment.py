"""Offline-only guard hypothesis. No interrupt or I²C peripheral emulation."""

import struct
import unittest

from test_gd32_i2c_mmio import ADDR, CTL1, RBNE, STOP, TBE, TX, I2CRegisterExperiment
from test_gd32_i2c_direction_experiment import DirectionExperimentTest
from test_m79_lo_se import make_test_image
from test_m79_remote_steps import RealKnobStepTest, RemoteStepsTest

GUARD = 0x2000B410
TX_POINTER = 0x20000A58


def guarded_image():
    return make_test_image(absolute=True, fix_po=True, macos_curve=True,
                           remote_output=True, remote_toggle=True, remote_steps=True,
                           readback_prototype=True, readback_direction_experiment=True,
                           readback_guard_experiment=True)


class GuardExperimentTest(unittest.TestCase):
    irq = I2CRegisterExperiment.irq

    @classmethod
    def setUpClass(cls):
        cls.image = guarded_image()

    def setUp(self):
        I2CRegisterExperiment.setUp(self)
        self.cpu.mem_write(TX_POINTER, struct.pack("<I", TX))

    def test_stalled_direct_read_masks_buffer_interrupt_after_sixteen(self):
        # Null TX pointer prevents the direction experiment from responding.
        self.cpu.mem_write(TX_POINTER, b"\x00" * 4)
        self.irq(ADDR | TBE, stat1=4)
        for _ in range(15):
            self.irq(TBE, stat1=4)
        self.assertEqual(bytes(self.cpu.mem_read(GUARD, 3)), b"\x10\x01\x04")
        ctl1 = struct.unpack("<I", self.cpu.mem_read(CTL1, 4))[0]
        self.assertEqual(ctl1 & 0x400, 0)
        self.assertEqual(ctl1 & 0x300, 0x300)

    def test_normal_direct_read_does_not_mask_buffer_interrupt(self):
        self.irq(ADDR | TBE, stat1=4)
        for _ in range(7):
            self.irq(TBE, stat1=4)
        self.assertEqual(bytes(self.sent[:7]), b"K1\x01\x0c\x1c\x31\x02")
        self.assertEqual(bytes(self.cpu.mem_read(GUARD + 1, 1)), b"\x00")
        self.assertNotEqual(struct.unpack("<I", self.cpu.mem_read(CTL1, 4))[0] & 0x400, 0)

    def test_normal_receive_does_not_latch_transmit_direction(self):
        self.irq(ADDR | RBNE, stat1=0)
        self.irq(RBNE, byte=0x20)
        self.irq(RBNE, byte=0xD0)
        self.irq(STOP)
        self.assertEqual(bytes(self.cpu.mem_read(GUARD, 3)), b"\x00\x00\x00")
        self.assertNotEqual(struct.unpack("<I", self.cpu.mem_read(CTL1, 4))[0] & 0x400, 0)

    def test_guard_storage_uses_existing_zero_fill_extension(self):
        # The vector table still puts the downward-growing stack at B410;
        # zero-fill extends by eight bytes as in existing diagnostics.
        self.assertEqual(self.image[0:4], struct.pack("<I", 0x2000B410))
        self.assertEqual(self.image[0x08036F00 - 0x08008000:0x08036F04 - 0x08008000],
                         bytes.fromhex("cca60000"))


class GuardedDirectionRegression(DirectionExperimentTest):
    @classmethod
    def setUpClass(cls):
        cls.image = guarded_image()


class GuardedControlsRegression(RemoteStepsTest):
    @classmethod
    def setUpClass(cls):
        cls.image = guarded_image()


class GuardedKnobRegression(RealKnobStepTest):
    @classmethod
    def setUpClass(cls):
        cls.image = guarded_image()


if __name__ == "__main__":
    unittest.main()
