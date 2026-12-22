"""Offline-only tests for the experimental remote-output extension."""

import struct
import unittest

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4, UC_ARM_REG_SP

from test_m79_lo_se import BASE, DISPATCH_SITE, KNOB_HANDLE, MENU, QUEUE, QUEUE_SEND, STACK, UI, make_test_image

RX = 0x20000D98
SIGNAL, SAVE_QUEUE, TIMER = 0x2000033C, 0x200005E8, 0x200005EC
SIGNAL_CALL, TIMER_CALL, REDRAW = 0x0802061C, 0x0801F8B0, 0x080150B8
PARSER_SITES = (0x08013240, 0x080134C0)


class RemoteOutputTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = make_test_image(absolute=True, fix_po=True, macos_curve=True, remote_output=True)

    def setUp(self):
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.cpu.mem_map(BASE, 0x30000)
        self.cpu.mem_map(0x20000000, 0x10000)
        self.cpu.mem_write(BASE, self.image)
        self.cpu.mem_write(UI + 1, b"\x1c")
        self.cpu.mem_write(UI + 3, b"\x31")
        self.cpu.mem_write(UI + 6, b"\x02\x0c")
        self.cpu.mem_write(MENU, b"\x00\x01")
        for address, handle in ((QUEUE, 0x20004000), (SIGNAL, 0x20004100),
                                (SAVE_QUEUE, 0x20004200), (TIMER, 0x20004300)):
            self.cpu.mem_write(address, struct.pack("<I", handle))
        self.events, self.calls = [], []
        self.queue_ok = True

        def stub(cpu, address, size, _):
            self.assertEqual(cpu.reg_read(UC_ARM_REG_SP) % 8, 0)
            if address == QUEUE_SEND:
                handle = cpu.reg_read(UC_ARM_REG_R0)
                item = bytes(cpu.mem_read(cpu.reg_read(UC_ARM_REG_R1), 1))[0]
                if handle == 0x20004000:
                    if self.queue_ok:
                        self.events.append(item)
                else:
                    self.assertEqual(handle, 0x20004200)
                    self.calls.append(("save", item))
                cpu.reg_write(UC_ARM_REG_R0, int(self.queue_ok))
            elif address == KNOB_HANDLE:
                self.calls.append(("dispatch", cpu.reg_read(UC_ARM_REG_R0)))
            else:
                self.calls.append(({SIGNAL_CALL: "signal", TIMER_CALL: "timer", REDRAW: "redraw"}[address],
                                   cpu.reg_read(UC_ARM_REG_R0)))
            cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

        for address in (QUEUE_SEND, KNOB_HANDLE, SIGNAL_CALL, TIMER_CALL, REDRAW):
            self.cpu.hook_add(UC_HOOK_CODE, stub, begin=address, end=address)

    def execute_site(self, site, span):
        self.cpu.reg_write(UC_ARM_REG_SP, STACK)
        self.cpu.emu_start(site | 1, site + span, count=1000)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), site + span)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_SP), STACK)

    def parse(self, site, packet, index=1):
        self.cpu.mem_write(RX, packet)
        self.cpu.reg_write(UC_ARM_REG_R4, index)
        self.execute_site(site, 6)

    def dispatch(self, event):
        self.cpu.reg_write(UC_ARM_REG_R0, event)
        self.execute_site(DISPATCH_SITE, 4)

    def test_both_parser_paths_accept_only_exact_messages(self):
        for site in PARSER_SITES:
            for value, event in ((0xA1, 0xE8), (0xA2, 0xE9)):
                self.events.clear()
                self.parse(site, bytes((3, 0x7F, value)))
                self.assertEqual(self.events, [event])
                self.assertEqual(bytes(self.cpu.mem_read(RX, 3)), b"\x03\x00\x00")
                self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R4), 2)
        for packet in (b"\x03\x7f\xff", b"\x03\x7e\xa2", b"\x04\x7f\xa2\x00",
                       b"\x02\x7f\xa2"):
            self.events.clear()
            self.parse(PARSER_SITES[0], packet)
            self.assertEqual(self.events, [])

    def test_real_parser_loop_reaches_extension_on_both_paths(self):
        for start, end in ((0x08013136, 0x0801325A), (0x080132C4, 0x080134DA)):
            self.events.clear()
            self.cpu.mem_write(RX, b"\x03\x7f\xa2")
            self.cpu.reg_write(UC_ARM_REG_R4, 1)
            self.cpu.reg_write(UC_ARM_REG_SP, STACK)
            self.cpu.emu_start(start | 1, end, count=1000)
            self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), end)
            self.assertEqual(self.events, [0xE9])
            self.assertEqual(bytes(self.cpu.mem_read(RX, 3)), b"\x03\x00\x00")

    def test_queue_failure_does_not_fall_through_as_command(self):
        self.queue_ok = False
        self.parse(PARSER_SITES[0], b"\x03\x7f\xa2")
        self.assertEqual(self.events, [])
        self.assertEqual(bytes(self.cpu.mem_read(RX, 3)), b"\x03\x00\x00")

    def test_explicit_switch_keeps_independent_volumes_and_side_effects(self):
        self.parse(PARSER_SITES[0], b"\x03\x7f\xa2")
        self.dispatch(self.events.pop())
        self.assertEqual(bytes(self.cpu.mem_read(UI + 7, 1)), b"\x02")
        self.assertEqual(bytes(self.cpu.mem_read(UI + 1, 1)), b"\x1c")
        self.assertEqual(bytes(self.cpu.mem_read(UI + 3, 1)), b"\x31")
        self.assertEqual([c[0] for c in self.calls], ["redraw", "signal", "save", "timer", "dispatch"])
        self.assertEqual(self.calls[1], ("signal", 0x20004100))
        self.assertEqual(self.calls[2], ("save", 0))
        self.assertEqual(self.calls[3], ("timer", 0x20004300))
        self.calls.clear()
        self.dispatch(0xE9)
        self.assertEqual([c[0] for c in self.calls], ["dispatch"])
        self.calls.clear()
        self.dispatch(0xE8)
        self.assertEqual(bytes(self.cpu.mem_read(UI + 7, 1)), b"\x04")
        self.assertEqual([c[0] for c in self.calls], ["redraw", "signal", "save", "timer", "dispatch"])

    def test_flags_menu_and_fixed_output(self):
        self.cpu.mem_write(UI + 7, b"\x1c")
        self.dispatch(0xE9)
        self.assertEqual(bytes(self.cpu.mem_read(UI + 7, 1)), b"\x12")
        for menu, output in ((b"\x01\x01", 0x04), (b"\x00\x03", 0x04), (b"\x00\x01", 0x01)):
            self.calls.clear()
            self.cpu.mem_write(MENU, menu)
            self.cpu.mem_write(UI + 7, bytes([output]))
            self.dispatch(0xE9)
            self.assertEqual(bytes(self.cpu.mem_read(UI + 7, 1)), bytes([output]))
            self.assertEqual([c[0] for c in self.calls], ["dispatch"])

    def test_existing_knob_and_volume_paths(self):
        self.dispatch(0x0C)
        self.assertEqual(self.calls, [("dispatch", 0x0C)])
        self.cpu.reg_write(UC_ARM_REG_R0, 0x20000678)
        self.cpu.reg_write(UC_ARM_REG_R1, 48)
        self.execute_site(0x0801319C, 6)
        self.assertEqual(self.events, [0x84 + 6])


if __name__ == "__main__":
    unittest.main()
