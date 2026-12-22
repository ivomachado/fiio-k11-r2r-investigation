"""Offline tests for exact 0..99 local volume over the custom HID tunnel."""

import struct
import unittest

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4, UC_ARM_REG_SP

from test_gd32_i2c_direction_experiment import DirectionExperimentTest
from test_gd32_i2c_nack_experiment import NackExperimentTest, NackGuardRegression
from test_m79_lo_se import BASE, MENU, UI, USB_STATE, make_test_image
from test_m79_remote_output import PARSER_SITES, RX
from test_m79_remote_steps import RealKnobStepTest, RemoteStepsTest


def exact_image():
    return make_test_image(absolute=True, fix_po=True, macos_curve=True,
                           remote_output=True, remote_toggle=True, remote_steps=True,
                           readback_prototype=True, readback_direction_experiment=True,
                           readback_guard_experiment=True, readback_nack_experiment=True,
                           remote_absolute_exact=True)


class ExactVolumeTest(RemoteStepsTest):
    @classmethod
    def setUpClass(cls):
        cls.image = exact_image()

    def test_all_levels_on_both_outputs_and_parser_paths(self):
        for site in PARSER_SITES:
            for output, offset, other, base in ((0x0C, 1, 3, 0x84), (0x02, 3, 1, 0x20)):
                self.cpu.mem_write(UI + 7, bytes([output]))
                self.cpu.mem_write(UI + other, b"\x37")
                for level in range(100):
                    self.events.clear()
                    self.calls.clear()
                    self.parse(site, bytes([3, 0x7F, level]))
                    self.assertEqual(self.events, [base + level])
                    self.assertEqual(bytes(self.cpu.mem_read(RX, 3)), b"\x03\x00\x00")
                    self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R4), 2)
                    self.dispatch(self.events[0])
                    self.assertEqual(self.cpu.mem_read(UI + offset, 1)[0], level)
                    self.assertEqual(self.cpu.mem_read(UI + other, 1)[0], 55)

    def test_out_of_range_and_fixed_output_never_queue(self):
        for packet in (b"\x03\x7f\x64", b"\x03\x7f\xa0", b"\x03\x7f\xff"):
            self.events.clear()
            self.parse(PARSER_SITES[0], packet)
            self.assertEqual(self.events, [])
        self.cpu.mem_write(UI + 7, b"\x01")
        self.parse(PARSER_SITES[0], b"\x03\x7f\x32")
        self.assertEqual(self.events, [])

    def test_real_parser_loops_accept_representative_exact_levels(self):
        for start, end in ((0x08013136, 0x0801325A), (0x080132C4, 0x080134DA)):
            for level in (0, 16, 17, 30, 32, 33, 34, 48, 99):
                self.events.clear()
                self.cpu.mem_write(UI + 7, b"\x0c")
                self.cpu.mem_write(RX, bytes([3, 0x7F, level]))
                self.cpu.reg_write(UC_ARM_REG_R4, 1)
                self.cpu.reg_write(UC_ARM_REG_SP, 0x20003000)
                self.cpu.emu_start(start | 1, end, count=1000)
                self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), end)
                self.assertEqual(self.events, [0x84 + level])

    def test_exact_event_dropped_after_output_change(self):
        self.cpu.mem_write(UI + 7, b"\x0c")
        self.parse(PARSER_SITES[0], b"\x03\x7f\x17")
        event = self.events[-1]
        self.cpu.mem_write(UI + 7, b"\x02")
        self.calls.clear()
        self.dispatch(event)
        self.assertEqual(bytes(self.cpu.mem_read(UI + 1, 1)), b"\x1c")
        self.assertEqual(bytes(self.cpu.mem_read(UI + 3, 1)), b"\x31")
        self.assertEqual(self.calls, [("dispatch", 0)])

    def test_non_usb_input_and_open_menu_drop_exact_event(self):
        self.cpu.mem_write(UI + 7, b"\x0c")
        self.parse(PARSER_SITES[0], b"\x03\x7f\x17")
        event = self.events[-1]
        self.cpu.mem_write(UI + 6, b"\x03")
        self.dispatch(event)
        self.assertEqual(bytes(self.cpu.mem_read(UI + 1, 1)), b"\x1c")
        self.cpu.mem_write(UI + 6, b"\x02")
        self.cpu.mem_write(MENU, b"\x01\x01")
        self.dispatch(event)
        self.assertEqual(bytes(self.cpu.mem_read(UI + 1, 1)), b"\x1c")

    def test_full_queue_consumes_without_mutating_local_volume(self):
        self.queue_ok = False
        self.cpu.mem_write(UI + 7, b"\x0c")
        self.parse(PARSER_SITES[0], b"\x03\x7f\x17")
        self.assertEqual(self.events, [])
        self.assertEqual(bytes(self.cpu.mem_read(UI + 1, 1)), b"\x1c")

    def test_exact_level_does_not_write_pc_volume_state(self):
        self.cpu.mem_write(UI + 7, b"\x0c")
        self.cpu.mem_write(USB_STATE + 7, b"\x13\x55\x13")
        self.parse(PARSER_SITES[0], b"\x03\x7f\x17")
        self.dispatch(self.events[-1])
        self.assertEqual(self.cpu.mem_read(UI + 1, 1)[0], 23)
        self.assertEqual(bytes(self.cpu.mem_read(USB_STATE + 7, 3)), b"\x13\x55\x13")


class ExactNackRegression(NackExperimentTest):
    @classmethod
    def setUpClass(cls):
        cls.image = exact_image()
        cls.vector = struct.unpack_from("<I", cls.image, (16 + 34) * 4)[0]


class ExactGuardRegression(NackGuardRegression):
    @classmethod
    def setUpClass(cls):
        cls.image = exact_image()


class ExactDirectionRegression(DirectionExperimentTest):
    @classmethod
    def setUpClass(cls):
        cls.image = exact_image()


class ExactKnobRegression(RealKnobStepTest):
    @classmethod
    def setUpClass(cls):
        cls.image = exact_image()


class ExactReceiverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = exact_image()

    def test_all_values_route_to_normal_parser_queue(self):
        cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        cpu.mem_map(BASE, 0x30000)
        cpu.mem_map(0x20000000, 0x10000)
        cpu.mem_write(BASE, self.image)
        raw = 0x20004000
        cpu.mem_write(0x20000670, struct.pack("<I", raw))
        cpu.mem_write(0x20000628, struct.pack("<I", 0x20004200))
        cpu.mem_write(0x2000062C, struct.pack("<I", 0x20004300))
        calls = []

        def stub(machine, address, size, _):
            if address == 0x08020470:
                calls.append((machine.reg_read(UC_ARM_REG_R0),
                              bytes(machine.mem_read(machine.reg_read(UC_ARM_REG_R1), 3))))
                machine.reg_write(UC_ARM_REG_R0, 1)
            machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

        for address in (0x08020470, 0x08020A38, 0x0801CCFC):
            cpu.hook_add(UC_HOOK_CODE, stub, begin=address, end=address)
        for level in range(100):
            calls.clear()
            cpu.mem_write(raw, bytes([3, 0x7F, level]) + bytes(6))
            cpu.reg_write(UC_ARM_REG_SP, 0x20003000)
            cpu.reg_write(UC_ARM_REG_LR, 0x0802F001)
            cpu.emu_start(0x08017C69, 0x0802F000, count=3000)
            self.assertEqual(cpu.reg_read(UC_ARM_REG_PC), 0x0802F000)
            self.assertEqual(calls, [(0x20004300, bytes([3, 0x7F, level]))])


if __name__ == "__main__":
    unittest.main()
