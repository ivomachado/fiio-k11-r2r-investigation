"""Offline tests for HID-origin toggle and single-step volume controls."""

import unittest

from test_m79_lo_se import MENU, UI, OriginalDispatchIntegrationTest, make_test_image
from test_m79_remote_output import PARSER_SITES
from test_m79_remote_toggle import RemoteToggleTest


def image():
    return make_test_image(absolute=True, fix_po=True, macos_curve=True,
                           remote_output=True, remote_toggle=True, remote_steps=True)


class RemoteStepsTest(RemoteToggleTest):
    @classmethod
    def setUpClass(cls):
        cls.image = image()

    def test_step_frames_reach_parser_and_original_events(self):
        for site in PARSER_SITES:
            for value, queued, physical in ((0xA4, 0xEB, 0x0D), (0xA5, 0xEC, 0x0C)):
                self.events.clear()
                self.calls.clear()
                self.parse(site, bytes((3, 0x7F, value)))
                self.assertEqual(self.events, [queued])
                self.dispatch(queued)
                self.assertEqual(self.calls, [("dispatch", physical)])

    def test_steps_drop_on_menu_or_invalid_output(self):
        for menu, output in ((b"\x01\x01", 4), (b"\x00\x03", 4), (b"\x00\x01", 1)):
            self.calls.clear()
            self.cpu.mem_write(MENU, menu)
            self.cpu.mem_write(UI + 7, bytes([output]))
            self.dispatch(0xEB)
            self.assertEqual(self.calls, [("dispatch", 0)])

    def test_step_wakes_screen_zero(self):
        self.cpu.mem_write(MENU, b"\x00\x00")
        self.cpu.mem_write(UI + 0x13, b"\x00")
        self.dispatch(0xEB)
        self.assertEqual(bytes(self.cpu.mem_read(MENU, 2)), b"\x00\x01")
        self.assertEqual(bytes(self.cpu.mem_read(UI + 0x13, 1)), b"\x01")
        self.assertEqual(self.calls, [("dispatch", 0x0D)])


class RealKnobStepTest(unittest.TestCase):
    setUp = OriginalDispatchIntegrationTest.setUp
    external = OriginalDispatchIntegrationTest.external
    dispatch = OriginalDispatchIntegrationTest.dispatch

    @classmethod
    def setUpClass(cls):
        cls.image = image()

    def test_step_up_down_both_outputs_and_saturation(self):
        self.cpu.mem_write(MENU, b"\x00\x01")
        self.cpu.mem_write(UI + 1, b"\x1c")
        for mode, offset in ((4, 1), (2, 3)):
            self.cpu.mem_write(UI + 7, bytes([mode]))
            self.cpu.mem_write(UI + offset, b"\x32")
            self.dispatch(0xEB)
            self.assertEqual(self.cpu.mem_read(UI + offset, 1)[0], 51)
            self.dispatch(0xEC)
            self.assertEqual(self.cpu.mem_read(UI + offset, 1)[0], 50)
            self.cpu.mem_write(UI + offset, b"\x00")
            self.dispatch(0xEC)
            self.assertEqual(self.cpu.mem_read(UI + offset, 1)[0], 0)
            self.cpu.mem_write(UI + offset, b"\x63")
            self.dispatch(0xEB)
            self.assertEqual(self.cpu.mem_read(UI + offset, 1)[0], 99)

    def test_screen_two_uses_original_deferred_step(self):
        self.cpu.mem_write(MENU, b"\x00\x02")
        self.dispatch(0xEC)
        self.assertEqual(self.cpu.mem_read(UI + 3, 1)[0], 60)
        self.assertEqual(bytes(self.cpu.mem_read(MENU, 2)), b"\x00\x01")
        self.dispatch(0)
        self.assertEqual(self.cpu.mem_read(UI + 3, 1)[0], 59)


if __name__ == "__main__":
    unittest.main()
