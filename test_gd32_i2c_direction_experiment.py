"""Offline TRS-direction hypothesis; register events are synthetic."""

import struct
import unittest

from test_gd32_i2c_mmio import ADDR, RBNE, STOP, TBE, TX, I2CRegisterExperiment
from test_m79_lo_se import UI, make_test_image


class DirectionExperimentTest(unittest.TestCase):
    irq = I2CRegisterExperiment.irq
    test_repeated_start_still_uses_existing_path = (
        I2CRegisterExperiment.test_write_then_repeated_start_produces_status_in_supplied_sequence
    )

    @classmethod
    def setUpClass(cls):
        cls.image = make_test_image(absolute=True, fix_po=True, macos_curve=True,
                                    remote_output=True, remote_toggle=True,
                                    remote_steps=True, readback_prototype=True,
                                    readback_direction_experiment=True)

    def setUp(self):
        I2CRegisterExperiment.setUp(self)
        self.cpu.mem_write(0x20000A58, struct.pack("<I", TX))

    def test_direct_read_transmits_status_with_injected_trs(self):
        self.irq(ADDR | TBE, stat1=4)
        for _ in range(7):
            self.irq(TBE, stat1=4)
        self.assertEqual(bytes(self.sent[:7]), b"K1\x01\x0c\x1c\x31\x02")
        self.assertEqual(self.sent[7], 0x4B ^ 0x31 ^ 0x01 ^ 0x0C ^ 0x1C ^ 0x31 ^ 0x02)

    def test_nontransmitter_address_leaves_mode_idle(self):
        self.irq(ADDR, stat1=0)
        self.assertEqual(self.sent, [])
        self.assertEqual(bytes(self.cpu.mem_read(0x20000A69, 1)), b"\x02")

    def test_direct_read_from_prior_transmit_mode_does_not_return_stale_buffer(self):
        self.cpu.mem_write(0x20000A69, b"\x00")
        self.irq(ADDR | TBE, stat1=4)
        for _ in range(7):
            self.irq(TBE, stat1=4)
        self.assertEqual(bytes(self.sent[:7]), b"K1\x01\x0c\x1c\x31\x02")

    def test_direct_address_then_delayed_tbe(self):
        self.irq(ADDR, stat1=4)
        self.assertEqual(self.sent, [])
        for _ in range(8):
            self.irq(TBE, stat1=4)
        self.assertEqual(bytes(self.sent[:7]), b"K1\x01\x0c\x1c\x31\x02")

    def test_missing_tx_pointer_or_pending_receive_are_not_discarded(self):
        self.cpu.mem_write(0x20000A58, b"\x00" * 4)
        self.irq(ADDR, stat1=4)
        self.assertEqual(bytes(self.cpu.mem_read(0x20000A69, 1)), b"\x02")
        self.setUp()
        self.cpu.mem_write(0x20000A6A, b"\x01")
        self.irq(ADDR, stat1=4)
        self.assertEqual(bytes(self.cpu.mem_read(0x20000A69, 2)), b"\x02\x01")

    def test_regular_write_preserves_original_parser_input(self):
        self.irq(ADDR | RBNE, stat1=0)
        self.irq(RBNE, byte=0x20)
        self.irq(RBNE, byte=0xD0)
        self.irq(STOP)
        self.assertEqual(bytes(self.cpu.mem_read(0x2000138B, 3)), b"\x03\x20\xd0")

    def test_stop_then_read_returns_snapshot_in_simulation(self):
        self.irq(ADDR | RBNE)
        self.irq(RBNE, byte=0xC3)
        self.irq(RBNE, byte=0x3C)
        self.irq(STOP)
        self.irq(ADDR | TBE, stat1=4)
        for _ in range(7):
            self.irq(TBE, stat1=4)
        self.assertEqual(bytes(self.sent[:7]), b"K1\x01\x0c\x1c\x31\x02")

    def test_two_direct_reads_refresh_state_after_nack(self):
        self.irq(ADDR | TBE, stat1=4)
        for _ in range(7):
            self.irq(TBE, stat1=4)
        self.irq(1 << 10, stat1=4)  # Inject AERR/NACK; no hardware emulation.
        self.cpu.mem_write(UI + 1, b"\x07")
        self.cpu.mem_write(UI + 3, b"\x14")
        self.cpu.mem_write(UI + 6, b"\x03\x12")
        self.sent.clear()
        self.irq(ADDR | TBE, stat1=4)
        for _ in range(7):
            self.irq(TBE, stat1=4)
        self.assertEqual(bytes(self.sent[:7]), b"K1\x01\x12\x07\x14\x03")

if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(DirectionExperimentTest)
    unittest.TextTestRunner(verbosity=2).run(suite)
