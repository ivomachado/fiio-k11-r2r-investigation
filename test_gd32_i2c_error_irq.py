"""Offline investigation of the original I2C1 error interrupt.

The peripheral flags are supplied manually; this does not emulate NVIC
arbitration, hardware flag delivery, clock stretching, or the physical bus.
"""

import hashlib
import struct
import unittest

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP

from test_m79_lo_se import BASE, make_test_image

I2C, ERROR_IRQ, LOG, FATAL = 0x40005800, 0x0800D804, 0x0800EC9C, 0x0800E31C
RETURN = 0x0802F000


def cstring(cpu, address):
    data = bytes(cpu.mem_read(address, 64))
    return data.split(b"\0", 1)[0]


class I2CErrorIRQTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = make_test_image(absolute=True, fix_po=True, macos_curve=True,
                                    remote_output=True, remote_toggle=True, remote_steps=True,
                                    readback_prototype=True, readback_direction_experiment=True,
                                    readback_guard_experiment=True)
        if hashlib.sha256(cls.image).hexdigest() != "9195d6a89a57cf2f3164d55dff0fdb6b7cd8e1483ccdf04c8e531c44e4744ba9":
            raise ValueError("image differs from the guarded candidate sent to the device")

    def test_error_vector_and_e23_handler(self):
        # External IRQ34 is I2C1_ER; Thumb bit is set in the vector table.
        self.assertEqual(struct.unpack_from("<I", self.image, (16 + 34) * 4)[0], ERROR_IRQ | 1)
        for flag in (0x400, 0x100, 0x800):  # AERR, BERR, OUERR
            with self.subTest(flag=flag):
                cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
                cpu.mem_map(BASE, 0x30000)
                cpu.mem_map(0x20000000, 0x10000)
                cpu.mem_map(0x40005000, 0x1000)
                cpu.mem_write(BASE, self.image)
                cpu.mem_write(I2C, struct.pack("<I", 1))
                cpu.mem_write(I2C + 4, struct.pack("<I", 0x700))
                cpu.mem_write(I2C + 0x14, struct.pack("<I", flag))
                seen = []

                def hook(machine, address, size, data):
                    if address == LOG:
                        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))
                    elif address == FATAL:
                        seen.append((cstring(machine, machine.reg_read(UC_ARM_REG_R0)),
                                     cstring(machine, machine.reg_read(UC_ARM_REG_R1))))
                        machine.emu_stop()

                cpu.hook_add(UC_HOOK_CODE, hook)
                cpu.reg_write(UC_ARM_REG_SP, 0x20003000)
                cpu.reg_write(UC_ARM_REG_LR, RETURN | 1)
                cpu.emu_start(ERROR_IRQ | 1, RETURN, count=3000)
                self.assertEqual(seen, [(b"E ", b"I2C1_ER_IRQHandler")])
                self.assertEqual(struct.unpack("<I", cpu.mem_read(I2C, 4))[0] & 1, 0)
                self.assertEqual(struct.unpack("<I", cpu.mem_read(I2C + 4, 4))[0] & 0x700, 0)

    def test_error_formatter_generates_e23(self):
        cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        cpu.mem_map(BASE, 0x30000)
        cpu.mem_map(0x20000000, 0x10000)
        cpu.mem_write(BASE, self.image)
        displayed = []

        def hook(machine, address, size, data):
            if address == 0x0800F814:
                displayed.append(cstring(machine, machine.reg_read(UC_ARM_REG_R0)))
                machine.emu_stop()

        cpu.hook_add(UC_HOOK_CODE, hook)
        cpu.reg_write(UC_ARM_REG_SP, 0x20003000)
        cpu.reg_write(UC_ARM_REG_LR, RETURN | 1)
        cpu.reg_write(UC_ARM_REG_R0, 0x0800D888)  # "E "
        cpu.reg_write(UC_ARM_REG_R1, 0x08021364)  # "I2C1_ER_IRQHandler"
        cpu.emu_start(FATAL | 1, RETURN, count=30000)
        self.assertEqual(displayed, [b"E 23"])


if __name__ == "__main__":
    unittest.main()
