"""Offline tests for exact HID volume and non-acting UAC volume."""

import struct
import unittest

from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R3, UC_ARM_REG_R6, UC_ARM_REG_R10

from test_m79_exact_volume import (
    ExactDirectionRegression, ExactGuardRegression, ExactKnobRegression,
    ExactNackRegression, ExactReceiverTest, ExactVolumeTest,
)
from test_m79_lo_se import GAIN_SITE, STACK, UI, USB_STATE, VOLUME_SITES, make_test_image


def hid_only_image():
    return make_test_image(absolute=True, fix_po=True, macos_curve=True,
                           remote_output=True, remote_toggle=True, remote_steps=True,
                           readback_prototype=True, readback_direction_experiment=True,
                           readback_guard_experiment=True, readback_nack_experiment=True,
                           remote_absolute_exact=True, hid_only_volume=True)


class HIDOnlyVolumeTest(ExactVolumeTest):
    @classmethod
    def setUpClass(cls):
        cls.image = hid_only_image()

    def test_existing_knob_and_volume_paths(self):
        self.dispatch(0x0C)
        self.assertEqual(self.calls, [("dispatch", 0x0C)])
        self.events.clear()
        self.cpu.reg_write(UC_ARM_REG_R0, USB_STATE)
        self.cpu.reg_write(UC_ARM_REG_R1, 48)
        self.execute_site(0x0801319C, 6)
        self.assertEqual(self.events, [])

    def test_all_uac_volumes_are_recorded_but_never_change_local_output(self):
        for output in (0x0C, 0x02):
            self.cpu.mem_write(UI + 7, bytes([output]))
            for site in VOLUME_SITES:
                for attenuation in range(121):
                    self.events.clear()
                    self.cpu.reg_write(UC_ARM_REG_R0, USB_STATE)
                    self.cpu.reg_write(UC_ARM_REG_R1, attenuation)
                    self.execute_site(site, 6)
                    self.assertEqual(self.events, [])
                    self.assertEqual(self.cpu.mem_read(USB_STATE + 7, 1)[0], attenuation)
                    self.assertEqual(self.cpu.mem_read(USB_STATE + 9, 1)[0], attenuation)
                    self.assertEqual(bytes(self.cpu.mem_read(UI + 1, 1)), b"\x1c")
                    self.assertEqual(bytes(self.cpu.mem_read(UI + 3, 1)), b"\x31")

    def test_uac_gain_is_neutralized_on_both_usb_outputs(self):
        for input_mode in (1, 2):
            for output in (0x00, 0x04, 0x08, 0x0C, 0x02, 0x12):
                self.cpu.mem_write(UI + 6, bytes([input_mode, output]))
                self.cpu.mem_write(STACK + 0x190, struct.pack("<II", 48, 1))
                self.cpu.reg_write(UC_ARM_REG_R3, 48)
                self.execute_site(GAIN_SITE, 6)
                self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R6), 0)
                self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R10), 0)
                # Preserve original mute argument; its behavior is unverified.
                self.assertEqual(bytes(self.cpu.mem_read(STACK + 0x194, 4)), struct.pack("<I", 1))


class HIDOnlyReceiverTest(ExactReceiverTest):
    @classmethod
    def setUpClass(cls):
        cls.image = hid_only_image()


class HIDOnlyNackRegression(ExactNackRegression):
    @classmethod
    def setUpClass(cls):
        cls.image = hid_only_image()
        cls.vector = struct.unpack_from("<I", cls.image, (16 + 34) * 4)[0]


class HIDOnlyGuardRegression(ExactGuardRegression):
    @classmethod
    def setUpClass(cls):
        cls.image = hid_only_image()


class HIDOnlyDirectionRegression(ExactDirectionRegression):
    @classmethod
    def setUpClass(cls):
        cls.image = hid_only_image()


class HIDOnlyKnobRegression(ExactKnobRegression):
    @classmethod
    def setUpClass(cls):
        cls.image = hid_only_image()


if __name__ == "__main__":
    unittest.main()
