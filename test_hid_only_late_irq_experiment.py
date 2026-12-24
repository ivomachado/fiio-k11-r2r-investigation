"""Offline-only candidate for an already-pending empty I2C error IRQ.

NVIC pending bits and MMIO are manually supplied; this is not a CPU interrupt
or I2C peripheral emulator, and does not establish safety on the device.
No export/flash path is provided.
"""
import hashlib
import struct
import unittest

from test_gd32_i2c_mmio import STOP, TBE
from test_gd32_i2c_nack_experiment import ACTIVE, AERR, BERR, DRIVER, NackExperimentTest
from test_m79_hid_only_volume import (
    HIDOnlyDirectionRegression, HIDOnlyGuardRegression, HIDOnlyKnobRegression,
    HIDOnlyReceiverTest, HIDOnlyVolumeTest, hid_only_image,
)
from test_m79_lo_se import make_test_image

ISPR1 = 0xE000E204


def experimental_image():
    return make_test_image(
        absolute=True, fix_po=True, macos_curve=True, remote_output=True,
        remote_toggle=True, remote_steps=True, readback_prototype=True,
        readback_direction_experiment=True, readback_guard_experiment=True,
        readback_nack_experiment=True, remote_absolute_exact=True,
        hid_only_volume=True, readback_late_irq_experiment=True,
    )


class LateIRQExperiment(NackExperimentTest):
    @classmethod
    def setUpClass(cls):
        cls.image = experimental_image()
        cls.vector = struct.unpack_from("<I", cls.image, (16 + 34) * 4)[0]

    def setUp(self):
        super().setUp()
        if hasattr(self, "cpu"):
            self.cpu.mem_map(0xE000E000, 0x1000)

    def pending(self, value):
        self.cpu.mem_write(ISPR1, struct.pack("<I", value))

    def complete_read(self, pending):
        self.start_status()
        self.pending(pending)
        self.irq(STOP | AERR | TBE, stat1=4)

    def test_pending_empty_error_after_combined_event_returns_once(self):
        self.complete_read(4)
        self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\xa8")
        self.error_irq(0)
        self.assertEqual(self.fatal, [])
        self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\x00")
        self.error_irq(0)
        self.assertEqual(self.fatal, [(b"E ", b"I2C1_ER_IRQHandler")])

    def test_without_pending_error_empty_irq_remains_fatal(self):
        self.complete_read(0)
        self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\x00")
        self.error_irq(0)
        self.assertEqual(self.fatal, [(b"E ", b"I2C1_ER_IRQHandler")])

    def test_other_error_is_not_suppressed(self):
        self.complete_read(4)
        self.error_irq(BERR)
        self.assertEqual(self.fatal, [(b"E ", b"I2C1_ER_IRQHandler")])

    def test_pending_empty_error_then_next_read_recovers(self):
        self.complete_read(4)
        self.error_irq(0)
        self.assertEqual(bytes(self.cpu.mem_read(DRIVER, 4)), b"\x00\x02\x00\x00")
        self.sent.clear()
        self.pending(0)
        self.start_status()
        self.assertEqual(self.fatal, [])

    def test_original_hid_only_binary_is_unchanged(self):
        digest = hashlib.sha256(hid_only_image()).hexdigest()
        self.assertEqual(digest, "c4d9e854e020f9651e701d33e510de603f3e04c150ecdd5203f8aa71f4cdc0dd")


class ExperimentalImageMixin:
    @classmethod
    def setUpClass(cls):
        cls.image = experimental_image()

    def setUp(self):
        super().setUp()
        if hasattr(self, "cpu"):
            self.cpu.mem_map(0xE000E000, 0x1000)


class ExperimentalVolumeRegression(ExperimentalImageMixin, HIDOnlyVolumeTest):
    pass


class ExperimentalReceiverRegression(ExperimentalImageMixin, HIDOnlyReceiverTest):
    pass


class ExperimentalDirectionRegression(ExperimentalImageMixin, HIDOnlyDirectionRegression):
    pass


class ExperimentalGuardRegression(ExperimentalImageMixin, HIDOnlyGuardRegression):
    pass


class ExperimentalKnobRegression(ExperimentalImageMixin, HIDOnlyKnobRegression):
    pass


if __name__ == "__main__":
    unittest.main()
