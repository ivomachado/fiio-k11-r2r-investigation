"""Offline readback hypothesis: injected I²C flags, no bridge/peripheral model."""

import unittest

from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP

from test_gd32_i2c_repeated_start import ADDR, AERR, BASE, RBNE, RX, RX_COUNT, STOP, TBE, TX, RepeatedStartTest
from test_m79_lo_se import UI, make_test_image
from test_m79_remote_steps import RealKnobStepTest, RemoteStepsTest

IRQ_CALL = 0x0800D894


def prototype_image():
    return make_test_image(absolute=True, fix_po=True, macos_curve=True,
                           remote_output=True, remote_toggle=True,
                           remote_steps=True, readback_prototype=True)


class ReadbackPrototypeTest(RepeatedStartTest):
    @classmethod
    def setUpClass(cls):
        cls.image = prototype_image()

    def setUp(self):
        super().setUp()
        self.cpu.mem_write(BASE, self.image)
        self.cpu.mem_write(UI + 1, b"\x1c")
        self.cpu.mem_write(UI + 3, b"\x31")
        self.cpu.mem_write(UI + 6, b"\x02\x0c")

    def irq(self, *flags, received=None):
        self.flags = set(flags)
        if received is not None:
            self.received.append(received)
        self.cpu.reg_write(UC_ARM_REG_R0, TX)
        self.cpu.reg_write(UC_ARM_REG_R1, RX)
        self.cpu.reg_write(UC_ARM_REG_SP, 0x20003000)
        self.cpu.emu_start(IRQ_CALL | 1, IRQ_CALL + 4, count=2000)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), IRQ_CALL + 4)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_SP), 0x20003000)

    def request(self, marker=(0xC3, 0x3C)):
        self.irq(ADDR, RBNE)
        for byte in marker:
            self.irq(RBNE, received=byte)
        self.irq(ADDR, TBE)

    def test_snapshot_and_next_normal_write(self):
        self.request()
        self.assertEqual(bytes(self.cpu.mem_read(RX_COUNT, 1)), b"\x00")
        for _ in range(8):
            self.irq(TBE)
        payload = bytes(self.sent)
        self.assertEqual(payload[:7], b"K1\x01\x0c\x1c\x31\x02")
        check = 0
        for value in payload[:7]:
            check ^= value
        self.assertEqual(payload[7], check)
        self.irq(AERR)
        self.irq(ADDR, RBNE)
        self.irq(RBNE, received=0x20)
        self.irq(RBNE, received=0xD0)
        self.irq(STOP)
        self.assertEqual(bytes(self.cpu.mem_read(RX, 3)), b"\x03\x20\xd0")

    def test_snapshot_tracks_changed_state_between_requests(self):
        self.request()
        for _ in range(8):
            self.irq(TBE)
        self.irq(AERR)
        self.cpu.mem_write(UI + 1, b"\x07")
        self.cpu.mem_write(UI + 3, b"\x14")
        self.cpu.mem_write(UI + 6, b"\x03\x12")
        self.sent.clear()
        self.request()
        for _ in range(8):
            self.irq(TBE)
        self.assertEqual(bytes(self.sent[:7]), b"K1\x01\x12\x07\x14\x03")

    def test_final_dummy_byte_and_second_address_in_same_irq(self):
        self.irq(ADDR, RBNE)
        self.irq(RBNE, received=0xC3)
        self.irq(ADDR, RBNE, TBE, received=0x3C)
        self.assertEqual(bytes(self.cpu.mem_read(RX_COUNT, 1)), b"\x00")
        for _ in range(8):
            self.irq(TBE)
        self.assertEqual(bytes(self.sent[:7]), b"K1\x01\x0c\x1c\x31\x02")

    def test_repeated_snapshots_do_not_contaminate_next_write(self):
        for _ in range(4):
            self.request()
            for _ in range(8):
                self.irq(TBE)
            self.irq(AERR)
        self.irq(ADDR, RBNE)
        self.irq(RBNE, received=0x20)
        self.irq(RBNE, received=0xD0)
        self.irq(STOP)
        self.assertEqual(bytes(self.cpu.mem_read(RX, 3)), b"\x03\x20\xd0")

    def test_direct_read_stays_without_data_across_repeated_tbe_interrupts(self):
        # A possible failure mode, not a trace recorded from the hardware.
        self.irq(ADDR, TBE)
        for _ in range(100):
            self.irq(TBE)
        self.assertEqual(self.sent, [])
        self.assertEqual(bytes(self.cpu.mem_read(0x20000A68, 2)), b"\x01\x02")

    def test_direct_read_with_transmit_mode_already_set_sends_old_buffer(self):
        # A different initial state leads to a different result; the model
        # does not establish which state the physical device was in.
        self.cpu.mem_write(0x20000A69, b"\x00")
        self.irq(ADDR, TBE)
        self.assertEqual(self.sent, [0xA5])
        self.assertEqual(bytes(self.cpu.mem_read(TX, 2)), b"\xa5\x5a")

    def test_stop_between_dummy_write_and_read_loses_transmit_transition(self):
        # If the bridge inserts STOP rather than repeated START, the driver
        # resets its address counter before the following read.
        self.irq(ADDR, RBNE)
        self.irq(RBNE, received=0xC3)
        self.irq(RBNE, received=0x3C)
        self.irq(STOP)
        self.irq(ADDR, TBE)
        for _ in range(100):
            self.irq(TBE)
        self.assertEqual(self.sent, [])
        self.assertEqual(bytes(self.cpu.mem_read(0x20000A68, 2)), b"\x01\x02")

    def test_delayed_tbe_after_second_address_still_prepares_status(self):
        self.irq(ADDR, RBNE)
        self.irq(RBNE, received=0xC3)
        self.irq(RBNE, received=0x3C)
        self.irq(ADDR)
        self.assertEqual(bytes(self.cpu.mem_read(RX_COUNT, 1)), b"\x02")
        self.irq(TBE)
        self.assertEqual(bytes(self.cpu.mem_read(RX_COUNT, 1)), b"\x00")
        for _ in range(8):
            self.irq(TBE)
        self.assertEqual(bytes(self.sent[:7]), b"K1\x01\x0c\x1c\x31\x02")

    def test_other_dummy_write_remains_unmodified(self):
        self.request((0x00, 0x00))
        self.assertEqual(bytes(self.cpu.mem_read(RX_COUNT, 1)), b"\x02")
        self.irq(TBE)
        self.assertEqual(self.sent, [0xA5])
        self.assertEqual(bytes(self.cpu.mem_read(RX + 1, 2)), b"\x00\x00")

    def test_normal_write_does_not_activate_snapshot(self):
        self.irq(ADDR, RBNE)
        self.irq(RBNE, received=0x20)
        self.irq(RBNE, received=0xD0)
        self.irq(STOP)
        self.assertEqual(bytes(self.cpu.mem_read(RX, 3)), b"\x03\x20\xd0")
        self.assertEqual(bytes(self.cpu.mem_read(TX, 2)), b"\xa5\x5a")


class ReadbackControlRegressionTest(RemoteStepsTest):
    @classmethod
    def setUpClass(cls):
        cls.image = prototype_image()


class ReadbackKnobRegressionTest(RealKnobStepTest):
    @classmethod
    def setUpClass(cls):
        cls.image = prototype_image()


if __name__ == "__main__":
    unittest.main()
