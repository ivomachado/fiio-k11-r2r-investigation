"""Offline GD32 IRQ experiment; not a simulation of the I²C peripheral."""

import hashlib
import unittest
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP

BASE = 0x08008000
IRQ = 0x08016FD4
FLAG_GET, FLAG_CLEAR, READ_DATA, WRITE_DATA = 0x080174FC, 0x080174D8, 0x080173F8, 0x08017400
ADDR, TBE, AERR, RBNE, STOP = 0x05010109, 0x05070109, 0x050A0108, 0x05060109, 0x05040109
ADDR_COUNT, MODE, RX_COUNT, TX_COUNT = 0x20000A68, 0x20000A69, 0x20000A6A, 0x20000A6B
RX_CB, TX_CB = 0x20000A60, 0x20000A5C
RX, TX = 0x2000138B, 0x2000063C
RETURN = 0x0802F000


class RepeatedStartTest(unittest.TestCase):
    def setUp(self):
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.cpu.mem_map(BASE, 0x30000)
        self.cpu.mem_map(0x20000000, 0x10000)
        # The handler reads and writes the peripheral base even with callbacks disabled.
        self.cpu.mem_map(0x40005000, 0x1000)
        image = Path(__file__).parent / "K11 R2R M79 Firmware/k11R2R_app1_m79.bin"
        image_bytes = image.read_bytes()
        self.assertEqual(hashlib.sha256(image_bytes).hexdigest(),
                         "9e57219906df6cc5008d376dfa3c4119322495efbe901e059db711cf5e300e5b")
        self.cpu.mem_write(BASE, image_bytes)
        self.cpu.mem_write(MODE, b"\x02")
        self.cpu.mem_write(RX_CB, b"\x00" * 4)
        self.cpu.mem_write(TX_CB, b"\x00" * 4)
        self.cpu.mem_write(TX, b"\xa5\x5a")
        self.flags = set()
        self.received = []
        self.sent = []

        def stub(cpu, address, size, _):
            if address == FLAG_GET:
                cpu.reg_write(UC_ARM_REG_R0, int(cpu.reg_read(UC_ARM_REG_R1) in self.flags))
            elif address == READ_DATA:
                cpu.reg_write(UC_ARM_REG_R0, self.received.pop(0))
            elif address == WRITE_DATA:
                self.sent.append(cpu.reg_read(UC_ARM_REG_R1))
            cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

        for address in (FLAG_GET, FLAG_CLEAR, READ_DATA, WRITE_DATA):
            self.cpu.hook_add(UC_HOOK_CODE, stub, begin=address, end=address)

    def irq(self, *flags, received=None):
        self.flags = set(flags)
        if received is not None:
            self.received.append(received)
        self.cpu.reg_write(UC_ARM_REG_R0, TX)
        self.cpu.reg_write(UC_ARM_REG_R1, RX)
        self.cpu.reg_write(UC_ARM_REG_SP, 0x20003000)
        self.cpu.reg_write(UC_ARM_REG_LR, RETURN | 1)
        self.cpu.emu_start(IRQ | 1, RETURN, count=2000)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), RETURN)

    def test_write_then_repeated_start_leaves_receive_bytes_pending(self):
        self.irq(ADDR, RBNE)
        self.irq(RBNE, received=0)
        self.irq(RBNE, received=0)
        self.assertEqual(bytes(self.cpu.mem_read(RX_COUNT, 1)), b"\x02")
        self.irq(ADDR, TBE)
        self.irq(TBE)
        self.assertEqual(self.sent, [0xA5])
        self.irq(AERR)
        self.assertEqual(bytes(self.cpu.mem_read(ADDR_COUNT, 1)), b"\x00")
        self.assertEqual(bytes(self.cpu.mem_read(TX_COUNT, 1)), b"\x00")
        self.assertEqual(bytes(self.cpu.mem_read(RX_COUNT, 1)), b"\x02")
        self.assertEqual(bytes(self.cpu.mem_read(RX + 1, 2)), b"\x00\x00")
        # If another write subsequently reaches STOP, the old bytes are still
        # in the handler's receive buffer and precede the new message.
        self.irq(ADDR, RBNE)
        self.irq(RBNE, received=0x20)
        self.irq(RBNE, received=0xD0)
        self.irq(STOP)
        self.assertEqual(bytes(self.cpu.mem_read(RX, 5)), b"\x05\x00\x00\x20\xd0")

    def test_normal_stop_resets_receive_counter(self):
        self.irq(ADDR, RBNE)
        self.irq(RBNE, received=0x20)
        self.irq(RBNE, received=0xD0)
        self.irq(STOP)
        self.assertEqual(bytes(self.cpu.mem_read(RX, 3)), b"\x03\x20\xd0")
        self.assertEqual(bytes(self.cpu.mem_read(RX_COUNT, 1)), b"\x00")

    def test_direct_read_does_not_enter_transmit_mode(self):
        # Simulated address match and transmit-ready with no preceding write.
        self.irq(ADDR, TBE)
        self.irq(TBE)
        self.assertEqual(self.sent, [])
        self.assertEqual(bytes(self.cpu.mem_read(ADDR_COUNT, 1)), b"\x01")
        self.assertEqual(bytes(self.cpu.mem_read(MODE, 1)), b"\x02")

    def test_repeated_reads_can_push_following_command_past_callback_limit(self):
        # The RX callback 0x08017c68 copies at most nine bytes, including the
        # leading length byte. This is an assumed sequence of peripheral flags,
        # not evidence that the physical SA9312L produces these events.
        for _ in range(4):
            self.irq(ADDR, RBNE)
            self.irq(RBNE, received=0)
            self.irq(RBNE, received=0)
            self.irq(ADDR, TBE)
            self.irq(TBE)
            self.irq(AERR)
        self.irq(ADDR, RBNE)
        self.irq(RBNE, received=0x20)
        self.irq(RBNE, received=0xD0)
        self.irq(STOP)
        self.assertEqual(bytes(self.cpu.mem_read(RX, 11)), b"\x0b" + b"\x00" * 8 + b"\x20\xd0")
        self.assertEqual(bytes(self.cpu.mem_read(RX, 9)), b"\x0b" + b"\x00" * 8)

    def test_hypothetical_discard_before_second_address(self):
        # A model intervention, NOT a patch to the firmware. Exact recognition
        # of a read request and timing on the peripheral are still unresolved.
        self.irq(ADDR, RBNE)
        self.irq(RBNE, received=0)
        self.irq(RBNE, received=0)
        self.cpu.mem_write(RX_COUNT, b"\x00")
        self.irq(ADDR, TBE)
        self.irq(TBE)
        self.irq(AERR)
        self.irq(ADDR, RBNE)
        self.irq(RBNE, received=0x20)
        self.irq(RBNE, received=0xD0)
        self.irq(STOP)
        self.assertEqual(bytes(self.cpu.mem_read(RX, 3)), b"\x03\x20\xd0")


if __name__ == "__main__":
    unittest.main()
