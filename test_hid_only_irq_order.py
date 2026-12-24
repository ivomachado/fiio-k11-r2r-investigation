"""Characterize late pending error IRQ after a status STOP.

The IRQ order is injected, not observed on the physical device. These tests
do not establish NVIC priorities, pending behavior, or the freeze's cause.
"""
import struct
import unittest

from unicorn import UC_HOOK_MEM_WRITE

from test_gd32_i2c_mmio import CTL1, I2C, STOP, TBE
from test_gd32_i2c_nack_experiment import AERR, ACTIVE, DRIVER, NackExperimentTest
from test_m79_hid_only_volume import hid_only_image


class LateErrorIRQCharacterization(NackExperimentTest):
    @classmethod
    def setUpClass(cls):
        cls.image = hid_only_image()
        cls.vector = struct.unpack_from("<I", cls.image, (16 + 34) * 4)[0]

    def test_late_empty_error_irq_after_event_nack_and_stop_goes_fatal(self):
        self.start_status()
        self.irq(AERR, stat1=4)
        self.irq(STOP)
        self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\x00")
        self.error_irq(0)
        self.assertEqual(self.fatal, [(b"E ", b"I2C1_ER_IRQHandler")])

    def test_500_modeled_reads_reset_driver_state_after_nack_and_stop(self):
        for index in range(500):
            with self.subTest(index=index):
                self.sent.clear()
                self.start_status()
                self.irq(AERR, stat1=4)
                self.irq(STOP)
                self.assertEqual(bytes(self.cpu.mem_read(DRIVER, 4)), b"\x00\x02\x00\x00")
                self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\x00")
                self.assertEqual(self.fatal, [])

    def test_stop_before_nack_is_not_cleared_while_transmitting(self):
        self.start_status()
        ctl0_writes = []
        self.cpu.hook_add(
            UC_HOOK_MEM_WRITE,
            lambda cpu, access, address, size, value, data: ctl0_writes.append(value),
            begin=I2C, end=I2C + 3,
        )
        # Model repeated delivery of the same event. This is not a physical
        # I2C/NVIC model: whether STOP can precede AERR and re-pend is unknown.
        for _ in range(20):
            self.irq(STOP, stat1=4)
        self.assertEqual(ctl0_writes, [])
        self.assertEqual(bytes(self.cpu.mem_read(DRIVER, 2)), b"\x01\x00")
        self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\xa6")
        self.assertEqual(struct.unpack("<I", self.cpu.mem_read(CTL1, 4))[0] & 0x700, 0x700)
        self.assertEqual(self.fatal, [])

    def test_stop_and_nack_together_are_handled_in_event_irq(self):
        self.start_status()
        ctl0_writes = []
        self.cpu.hook_add(
            UC_HOOK_MEM_WRITE,
            lambda cpu, access, address, size, value, data: ctl0_writes.append(value),
            begin=I2C, end=I2C + 3,
        )
        self.irq(STOP | AERR | TBE, stat1=4)
        self.assertEqual(bytes(self.cpu.mem_read(DRIVER, 2)), b"\x00\x02")
        self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\x00")
        self.assertEqual(len(ctl0_writes), 1)
        self.assertEqual(self.fatal, [])

    def test_pending_error_after_combined_stop_nack_goes_fatal(self):
        self.start_status()
        self.irq(STOP | AERR | TBE, stat1=4)
        self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\x00")
        # Assume IRQ 34 became pending before IRQ 33 cleared AERR. A real
        # GD32 interrupt-controller trace is required to validate that order.
        self.error_irq(0)
        self.assertEqual(self.fatal, [(b"E ", b"I2C1_ER_IRQHandler")])

    def test_latched_stop_model_event_irq_recovers_when_aerr_becomes_visible(self):
        self.start_status()
        # Assume STOP remains asserted; actual latching/order is not emulated.
        for _ in range(100):
            self.irq(STOP, stat1=4)
        self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\xa6")
        self.assertEqual(bytes(self.cpu.mem_read(DRIVER, 2)), b"\x01\x00")
        # The higher-priority event handler itself checks AERR, so another
        # event interrupt can finish recovery without running the error IRQ.
        self.irq(AERR | STOP, stat1=4)
        self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\x00")
        self.assertEqual(bytes(self.cpu.mem_read(DRIVER, 2)), b"\x00\x02")
        self.assertEqual(self.fatal, [])


if __name__ == "__main__":
    unittest.main()
