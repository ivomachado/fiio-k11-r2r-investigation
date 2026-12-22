"""Offline-only experiment: selective I2C1 error IRQ routing."""

import struct
import unittest

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP

from test_gd32_i2c_error_irq import FATAL, LOG, RETURN, cstring
from test_gd32_i2c_direction_experiment import DirectionExperimentTest
from test_gd32_i2c_guard_experiment import GuardExperimentTest
from test_gd32_i2c_mmio import ADDR, CTL1, I2C, RBNE, STAT0, STOP, TBE, TX, I2CRegisterExperiment
from test_m79_lo_se import make_test_image
from test_m79_remote_steps import RealKnobStepTest, RemoteStepsTest

ACTIVE, DRIVER = 0x2000B413, 0x20000A68
AERR, BERR, OUERR = 0x400, 0x100, 0x800


def nack_image():
    return make_test_image(absolute=True, fix_po=True, macos_curve=True,
                           remote_output=True, remote_toggle=True, remote_steps=True,
                           readback_prototype=True, readback_direction_experiment=True,
                           readback_guard_experiment=True, readback_nack_experiment=True)


class NackExperimentTest(unittest.TestCase):
    irq = I2CRegisterExperiment.irq

    @classmethod
    def setUpClass(cls):
        cls.image = nack_image()
        cls.vector = struct.unpack_from("<I", cls.image, (16 + 34) * 4)[0]

    def setUp(self):
        I2CRegisterExperiment.setUp(self)
        self.cpu.mem_write(0x20000A58, struct.pack("<I", TX))
        self.fatal = []

        def hook(cpu, address, size, data):
            if address == 0x080174F2 and cpu.reg_read(UC_ARM_REG_R3) == STAT0:
                # Model the original helper's STAT0 write-zero-to-clear for
                # these tests. Unicorn RAM alone would incorrectly set STOP.
                old = struct.unpack("<I", cpu.mem_read(STAT0, 4))[0]
                value = cpu.reg_read(UC_ARM_REG_R2)
                cpu.mem_write(STAT0, struct.pack("<I", old & value))
                cpu.reg_write(UC_ARM_REG_PC, 0x080174F5)
            elif address == LOG:
                cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))
            elif address == FATAL:
                self.fatal.append((cstring(cpu, cpu.reg_read(UC_ARM_REG_R0)),
                                   cstring(cpu, cpu.reg_read(UC_ARM_REG_R1))))
                cpu.reg_write(UC_ARM_REG_PC, RETURN)

        self.cpu.hook_add(UC_HOOK_CODE, hook)

    def error_irq(self, flags):
        self.cpu.mem_write(STAT0, struct.pack("<I", flags))
        self.cpu.reg_write(UC_ARM_REG_SP, 0x20003000)
        self.cpu.reg_write(UC_ARM_REG_LR, RETURN | 1)
        self.cpu.emu_start(self.vector, RETURN, count=10000)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), RETURN)
        # The test stops at the original fatal call, while its IRQ frame is
        # intentionally still on the stack; the real fatal path does not return.
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_SP),
                         0x20002FF0 if self.fatal else 0x20003000)

    def start_status(self):
        self.irq(ADDR | TBE, stat1=4)
        for _ in range(7):
            self.irq(TBE, stat1=4)
        self.assertEqual(bytes(self.sent[:7]), b"K1\x01\x0c\x1c\x31\x02")
        self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\xa6")

    def test_expected_nack_returns_without_disabling_peripheral(self):
        self.start_status()
        self.cpu.mem_write(I2C, struct.pack("<I", 1))
        self.error_irq(AERR)
        self.assertEqual(self.fatal, [])
        self.assertEqual(bytes(self.cpu.mem_read(DRIVER, 4)), b"\x00\x02\x00\x00")
        self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\xa7")
        self.assertEqual(struct.unpack("<I", self.cpu.mem_read(STAT0, 4))[0], 0xFFFFFBFF)
        self.assertEqual(struct.unpack("<I", self.cpu.mem_read(I2C, 4))[0] & 1, 1)
        self.assertEqual(struct.unpack("<I", self.cpu.mem_read(CTL1, 4))[0] & 0x700, 0x700)

    def test_write_and_second_read_after_nack_in_model(self):
        self.start_status()
        self.error_irq(AERR)
        self.irq(ADDR | RBNE)
        self.irq(RBNE, byte=0x20)
        self.irq(RBNE, byte=0xD0)
        self.irq(STOP)
        self.assertEqual(bytes(self.cpu.mem_read(0x2000138B, 3)), b"\x03\x20\xd0")
        self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\x00")
        self.sent.clear()
        self.start_status()
        self.error_irq(AERR)
        self.assertEqual(self.fatal, [])

    def test_event_irq_consumes_nack_and_disarms(self):
        self.start_status()
        self.irq(AERR, stat1=4)
        self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\xa7")
        self.assertEqual(bytes(self.cpu.mem_read(DRIVER, 4)), b"\x00\x02\x00\x00")

    def test_delayed_stop_is_cleared_without_fatal(self):
        self.start_status()
        self.error_irq(AERR)
        writes = []

        def on_write(cpu, access, address, size, value, data):
            writes.append(value)

        from unicorn import UC_HOOK_MEM_WRITE
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, on_write, begin=I2C, end=I2C + 3)
        self.irq(STOP)
        self.assertEqual(len(writes), 1)
        self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\x00")
        self.assertEqual(self.fatal, [])

    def test_empty_error_irq_after_event_consumed_nack_is_not_fatal(self):
        self.start_status()
        self.irq(AERR, stat1=4)
        self.error_irq(0)
        self.assertEqual(self.fatal, [])
        self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\xa7")

    def test_nack_with_stop_clears_stop_in_error_irq(self):
        self.start_status()
        self.cpu.mem_write(I2C, struct.pack("<I", 1))
        self.error_irq(AERR | STOP)
        self.assertEqual(bytes(self.cpu.mem_read(ACTIVE, 1)), b"\x00")
        self.assertEqual(self.fatal, [])

    def test_prior_primask_is_restored(self):
        for mask in (0, 1):
            with self.subTest(mask=mask):
                self.setUp()
                self.start_status()
                self.cpu.reg_write(UC_ARM_REG_PRIMASK, mask)
                self.error_irq(AERR)
                self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PRIMASK), mask)

    def test_other_errors_and_unarmed_nack_follow_original_fatal_handler(self):
        for flags, active, mode, txcount in (
            (AERR, 0, 0, 8),
            (AERR | BERR, 0xA6, 0, 8),
            (BERR, 0xA6, 0, 8),
            (OUERR, 0xA6, 0, 8),
            (AERR, 0xA6, 1, 8),
            (AERR, 0xA6, 0, 0),
            (AERR, 0xA6, 0, 11),
        ):
            with self.subTest(flags=flags, active=active, mode=mode, txcount=txcount):
                self.setUp()
                self.cpu.mem_write(ACTIVE, bytes([active]))
                self.cpu.mem_write(DRIVER, bytes([1, mode, 0, txcount]))
                self.error_irq(flags)
                self.assertEqual(self.fatal, [(b"E ", b"I2C1_ER_IRQHandler")])


class NackGuardRegression(GuardExperimentTest):
    @classmethod
    def setUpClass(cls):
        cls.image = nack_image()


class NackDirectionRegression(DirectionExperimentTest):
    @classmethod
    def setUpClass(cls):
        cls.image = nack_image()


class NackControlsRegression(RemoteStepsTest):
    @classmethod
    def setUpClass(cls):
        cls.image = nack_image()


class NackKnobRegression(RealKnobStepTest):
    @classmethod
    def setUpClass(cls):
        cls.image = nack_image()


if __name__ == "__main__":
    unittest.main()
