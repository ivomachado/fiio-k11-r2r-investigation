"""Offline tests for adding a non-idempotent remote toggle."""

import unittest

from test_m79_lo_se import MENU, UI, make_test_image
from test_m79_remote_output import PARSER_SITES, RemoteOutputTest


class RemoteToggleTest(RemoteOutputTest):
    @classmethod
    def setUpClass(cls):
        cls.image = make_test_image(absolute=True, fix_po=True, macos_curve=True,
                                    remote_output=True, remote_toggle=True)

    def test_toggle_from_po_to_lo_and_back(self):
        for site, expected in ((PARSER_SITES[0], 2), (PARSER_SITES[1], 4)):
            self.events.clear()
            self.parse(site, b"\x03\x7f\xa3")
            self.assertEqual(self.events, [0xEA])
            self.dispatch(self.events[0])
            self.assertEqual(self.cpu.mem_read(UI + 7, 1)[0], expected)
            self.assertEqual(bytes(self.cpu.mem_read(UI + 1, 1)), b"\x1c")
            self.assertEqual(bytes(self.cpu.mem_read(UI + 3, 1)), b"\x31")

    def test_toggle_twice_is_not_idempotent(self):
        self.dispatch(0xEA)
        self.assertEqual(self.cpu.mem_read(UI + 7, 1)[0], 2)
        self.dispatch(0xEA)
        self.assertEqual(self.cpu.mem_read(UI + 7, 1)[0], 4)

    def test_toggle_dropped_in_menu_and_unknown_output(self):
        for menu, output in ((b"\x01\x01", 4), (b"\x00\x03", 4), (b"\x00\x01", 1)):
            self.cpu.mem_write(MENU, menu)
            self.cpu.mem_write(UI + 7, bytes([output]))
            self.dispatch(0xEA)
            self.assertEqual(self.cpu.mem_read(UI + 7, 1)[0], output)


if __name__ == "__main__":
    unittest.main()
