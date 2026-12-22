"""Exercise real GD32 flag helpers against manually supplied MMIO registers.

This is not an I²C peripheral model or a record of physical bus events.
"""

import struct
import unittest

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_MEM_WRITE, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP

from test_gd32_i2c_repeated_start import ADDR_COUNT, MODE, RX, RX_CB, RX_COUNT, TX, TX_CB
from test_m79_lo_se import BASE, UI, make_test_image

I2C = 0x40005800
CTL1, DATA, STAT0, STAT1 = I2C + 4, I2C + 0x10, I2C + 0x14, I2C + 0x18
ADDR, TBE, RBNE, STOP = 1 << 1, 1 << 7, 1 << 6, 1 << 4
IRQ_CALL = 0x0800D894


class I2CRegisterExperiment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = make_test_image(absolute=True, fix_po=True, macos_curve=True,
                                    remote_output=True, remote_toggle=True,
                                    remote_steps=True, readback_prototype=True)

    def setUp(self):
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.cpu.mem_map(BASE, 0x30000)
        self.cpu.mem_map(0x20000000, 0x10000)
        self.cpu.mem_map(0x40005000, 0x1000)
        self.cpu.mem_write(BASE, self.image)
        self.cpu.mem_write(MODE, b"\x02")
        self.cpu.mem_write(RX_CB, b"\x00" * 4)
        self.cpu.mem_write(TX_CB, b"\x00" * 4)
        self.cpu.mem_write(UI + 1, b"\x1c")
        self.cpu.mem_write(UI + 3, b"\x31")
        self.cpu.mem_write(UI + 6, b"\x02\x0c")
        self.cpu.mem_write(CTL1, struct.pack("<I", 0x700))
        self.sent = []

        def on_data_write(cpu, access, address, size, value, data):
            self.sent.append(value & 0xFF)

        self.cpu.hook_add(UC_HOOK_MEM_WRITE, on_data_write, begin=DATA, end=DATA + 3)

    def irq(self, stat0, stat1=0, byte=0):
        # The test injects the entire register snapshot. It does not emulate
        # automatic flag clearing, interrupt re-entry, timing or clock stretching.
        self.cpu.mem_write(STAT0, struct.pack("<I", stat0))
        self.cpu.mem_write(STAT1, struct.pack("<I", stat1))
        self.cpu.mem_write(DATA, struct.pack("<I", byte))
        self.cpu.reg_write(UC_ARM_REG_R0, TX)
        self.cpu.reg_write(UC_ARM_REG_R1, RX)
        self.cpu.reg_write(UC_ARM_REG_SP, 0x20003000)
        self.cpu.emu_start(IRQ_CALL | 1, IRQ_CALL + 4, count=10000)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), IRQ_CALL + 4)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_SP), 0x20003000)

    def test_direct_read_no_forward_progress_even_with_actual_flag_helpers(self):
        self.irq(ADDR | TBE, stat1=4)
        for _ in range(100):
            self.irq(TBE, stat1=4)
        self.assertEqual(self.sent, [])
        self.assertEqual(bytes(self.cpu.mem_read(ADDR_COUNT, 2)), b"\x01\x02")

    def test_write_then_repeated_start_produces_status_in_supplied_sequence(self):
        self.irq(ADDR | RBNE)
        self.irq(RBNE, byte=0xC3)
        self.irq(RBNE, byte=0x3C)
        self.irq(ADDR, stat1=4)
        self.irq(TBE, stat1=4)
        self.assertEqual(bytes(self.cpu.mem_read(RX_COUNT, 1)), b"\x00")
        for _ in range(8):
            self.irq(TBE, stat1=4)
        self.assertEqual(bytes(self.sent[:7]), b"K1\x01\x0c\x1c\x31\x02")
        self.assertEqual(self.sent[7], 0x4B ^ 0x31 ^ 0x01 ^ 0x0C ^ 0x1C ^ 0x31 ^ 0x02)

    def test_stop_before_read_returns_to_nontransmitting_state(self):
        self.irq(ADDR | RBNE)
        self.irq(RBNE, byte=0xC3)
        self.irq(RBNE, byte=0x3C)
        self.irq(STOP)
        self.irq(ADDR | TBE, stat1=4)
        for _ in range(10):
            self.irq(TBE, stat1=4)
        self.assertEqual(self.sent, [])
        self.assertEqual(bytes(self.cpu.mem_read(ADDR_COUNT, 2)), b"\x01\x02")


if __name__ == "__main__":
    unittest.main()
