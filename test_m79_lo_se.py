"""Build and exercise the Thumb hooks; optionally export an offline HEX candidate."""

import argparse
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R6, UC_ARM_REG_R10, UC_ARM_REG_SP,
)

BASE = 0x08008000
UI = 0x20000398
MENU = 0x20000408
QUEUE = 0x20000390
QUEUE_SEND = 0x08020328
KNOB_HANDLE = 0x08009DB0
KNOB_VOLUME_BRANCH = 0x0800A30A
KNOB_VOLUME_BRANCH_END = 0x0800A40E
REFRESH_DISPLAY = 0x080150B8
USB_STATE = 0x20000678
STACK = 0x20003000
SHA256 = "9e57219906df6cc5008d376dfa3c4119322495efbe901e059db711cf5e300e5b"
HEX_SHA256 = "ee72f45a9afa37c126722acbb3248e3be5ca83f2b1e27af29b040db03c973c2e"
LAST_APP_PAGE_END = 0x08037800
ROOT = Path(__file__).resolve().parent
VOLUME_SITES = {
    0x0801319C: "c171c1794172",
    0x080131E0: "4172417ac171",
    0x08013364: "c171c1794172",
    0x080133AE: "4172417ac171",
}
GAIN_SITE = 0x0801FB00
DISPATCH_SITE = 0x08014520
RESTORE_OUTPUT_SITE = 0x0800F8D0
MENU_OUTPUT = 0x0800AFDC
OUTPUT_PATCHES = {
    0x0800A050: ("40f00100", "40f00400"),  # Double press: PRE -> PO
    0x0800AED6: ("40f00100", "40f00400"),  # Settings forward: PRE -> PO
    0x0800AF12: ("40f00100", "40f00200"),  # Settings backward: PO -> PRE
}


def thumb_bl(address, target):
    offset = target - (address + 4)
    if offset & 1 or not -(1 << 24) <= offset < 1 << 24:
        raise ValueError("target outside Thumb BL range")
    s = (offset >> 24) & 1
    j1 = 1 ^ s ^ ((offset >> 23) & 1)
    j2 = 1 ^ s ^ ((offset >> 22) & 1)
    return struct.pack(
        "<HH",
        0xF000 | (s << 10) | ((offset >> 12) & 0x3FF),
        0xD000 | (j1 << 13) | (j2 << 11) | ((offset >> 1) & 0x7FF),
    )


def make_test_image(*, diagnostic=False, volume_trace=False, absolute=False, absolute_trace=False, fix_po=False, macos_curve=False, remote_output=False, remote_toggle=False, remote_steps=False, readback_prototype=False, readback_direction_experiment=False, readback_guard_experiment=False, readback_nack_experiment=False, remote_absolute_exact=False, hid_only_volume=False, readback_late_irq_experiment=False):
    if absolute_trace and not absolute:
        raise ValueError("absolute trace requires absolute mode")
    if fix_po and not absolute:
        raise ValueError("PO fix requires absolute mode")
    if macos_curve and (not absolute or not fix_po):
        raise ValueError("macOS curve requires absolute mode and PO fix")
    if remote_output and (not absolute or not fix_po or not macos_curve or absolute_trace):
        raise ValueError("remote output requires the non-trace macOS curve variant")
    if remote_toggle and not remote_output:
        raise ValueError("remote toggle requires remote output")
    if remote_steps and not remote_toggle:
        raise ValueError("remote steps require remote toggle")
    if readback_prototype and not remote_steps:
        raise ValueError("readback prototype requires remote steps")
    if readback_direction_experiment and not readback_prototype:
        raise ValueError("direction experiment requires readback prototype")
    if readback_guard_experiment and not readback_direction_experiment:
        raise ValueError("guard experiment requires direction experiment")
    if readback_nack_experiment and not readback_guard_experiment:
        raise ValueError("NACK experiment requires guard experiment")
    if remote_absolute_exact and not readback_nack_experiment:
        raise ValueError("exact absolute control requires the readback NACK variant")
    if hid_only_volume and not remote_absolute_exact:
        raise ValueError("HID-only volume requires exact absolute control")
    if readback_late_irq_experiment and not hid_only_volume:
        raise ValueError("late IRQ experiment requires HID-only volume")
    if sum((diagnostic, volume_trace, absolute)) > 1:
        raise ValueError("diagnostic modes are mutually exclusive")
    original = ROOT / "K11 R2R M79 Firmware" / "k11R2R_app1_m79.bin"
    image = bytearray(original.read_bytes())
    if hashlib.sha256(image).hexdigest() != SHA256:
        raise ValueError("unexpected M79 binary")

    llvm = Path(os.environ.get("LLVM_BIN", "/opt/homebrew/opt/llvm/bin"))
    with tempfile.TemporaryDirectory() as temporary:
        obj = Path(temporary) / "hooks.o"
        raw = Path(temporary) / "hooks.bin"
        defines = (["--defsym", "I2C_DIAGNOSTIC=1"] if diagnostic else
                   ["--defsym", "TRACE_VOLUME=1"] if volume_trace else
                   ["--defsym", "ABSOLUTE_VOLUME=1"] if absolute else [])
        if absolute_trace:
            defines += ["--defsym", "TRACE_ABSOLUTE=1"]
        if fix_po:
            defines += ["--defsym", "FIX_PO=1"]
        if macos_curve:
            defines += ["--defsym", "MACOS_CURVE=1"]
        if remote_output:
            defines += ["--defsym", "REMOTE_OUTPUT=1"]
        if remote_toggle:
            defines += ["--defsym", "REMOTE_TOGGLE=1"]
        if remote_steps:
            defines += ["--defsym", "REMOTE_STEPS=1"]
        if readback_prototype:
            defines += ["--defsym", "READBACK_PROTOTYPE=1"]
        if readback_direction_experiment:
            defines += ["--defsym", "READBACK_DIRECTION_EXPERIMENT=1"]
        if readback_guard_experiment:
            defines += ["--defsym", "READBACK_GUARD_EXPERIMENT=1"]
        if readback_nack_experiment:
            defines += ["--defsym", "READBACK_NACK_EXPERIMENT=1"]
        if remote_absolute_exact:
            defines += ["--defsym", "REMOTE_ABSOLUTE_EXACT=1"]
        if hid_only_volume:
            defines += ["--defsym", "HID_ONLY_VOLUME=1"]
        if readback_late_irq_experiment:
            defines += ["--defsym", "READBACK_LATE_IRQ_EXPERIMENT=1"]
        subprocess.run([
            llvm / "llvm-mc", "-triple=thumbv7em-none-eabi", "-filetype=obj",
            "-I", ROOT, *defines, "-o", obj, ROOT / "m79-lo-se-hooks.s",
        ], check=True)
        subprocess.run([
            llvm / "llvm-objcopy", "-O", "binary", "-j", ".text", obj, raw,
        ], check=True)
        symbols = {}
        for line in subprocess.check_output([llvm / "llvm-nm", obj], text=True).splitlines():
            offset, kind, name = line.split()
            if kind == "T":
                symbols[name] = int(offset, 16) & ~1
        hooks = raw.read_bytes()

    # Keep the candidate inside the last 2 KiB page already occupied by M79.
    # This does not prove the updater or the installed bootloader use the tail.
    hook_base = BASE + len(image)
    if hook_base % 4:
        raise ValueError("hook base must be word-aligned")
    if not hook_base < hook_base + len(hooks) <= LAST_APP_PAGE_END:
        raise ValueError("hooks do not fit in the last M79 page")

    def replace(address, expected, replacement):
        offset = address - BASE
        span = len(replacement)
        if image[offset:offset + span] != bytes.fromhex(expected):
            raise ValueError(f"preimage mismatch at {address:#010x}")
        image[offset:offset + span] = replacement

    def install(address, expected, handler, *, prefix=b""):
        span = len(expected) // 2
        branch = thumb_bl(address + len(prefix), hook_base + symbols[handler])
        replace(
            address, expected,
            prefix + branch + b"\x00\xbf" * ((span - len(prefix) - 4) // 2)
        )

    if diagnostic:
        # Extend the startup zero-fill region past the original MSP (0x2000B410).
        # The stack still starts at its original address and grows down.
        replace(0x08036F00, "c4a60000", bytes.fromhex("cca60000"))
        install(0x08017C78, "04462678", "record_i2c_write")
        install(0x080147EE, "0af0a9ff", "display_diagnostic_then_delay")
        for index, (address, expected) in enumerate(VOLUME_SITES.items()):
            # Keep the first channel write; the hook replays the readback and
            # copy to the other channel in the original order.
            written_channel = bytes.fromhex(expected[:4])
            handler = "record_left_volume" if index % 2 == 0 else "record_right_volume"
            install(address, expected, handler, prefix=written_channel)
    else:
        for address, expected in VOLUME_SITES.items():
            install(address, expected, "on_pc_volume")
        install(GAIN_SITE, "1e46ddf890a1", "load_pc_attenuation")
        install(DISPATCH_SITE, "f5f746fc", "handle_knob_event")
        if volume_trace or absolute_trace:
            replace(0x08036F00, "c4a60000", bytes.fromhex("cca60000"))
            install(0x080147EE, "0af0a9ff", "display_volume_trace")
    install(RESTORE_OUTPUT_SITE, "7e49c871", "restore_output_without_fixed_lo")
    if remote_output:
        install(0x08013240, "002088490855", "parse_remote_output")
        install(0x080134C0, "002036490855", "parse_remote_output")
    if readback_prototype:
        # Experimental candidate; no device is written by image generation.
        install(0x0800D894, "09f09efb", "readback_irq_prototype")
    if readback_direction_experiment:
        # Offline generation only; hardware use needs image-specific authorization.
        install(0x08016FF8, "00f06efa", "readback_direction_experiment")
    if readback_guard_experiment:
        # Existing diagnostic convention: reserve eight initialized bytes
        # immediately above the original downward-growing stack.
        replace(0x08036F00, "c4a60000", bytes.fromhex("cca60000"))
    if readback_nack_experiment:
        # Redirect only I2C1_ER; the original handler remains intact.
        replace(0x080080C8, "05d80008",
                struct.pack("<I", (hook_base + symbols["readback_error_experiment"]) | 1))
    for address, (expected, replacement) in OUTPUT_PATCHES.items():
        replace(address, expected, bytes.fromhex(replacement))
    return bytes(image) + hooks


def hex_record(address, kind, payload):
    data = struct.pack(">BHB", len(payload), address, kind) + payload
    return b":" + (data + bytes([-sum(data) & 0xFF])).hex().upper().encode("ascii")


def export_candidate(path, image):
    official = ROOT / "K11 R2R M79 Firmware" / "k11R2R_app1_m79.hex"
    source = official.read_bytes()
    if hashlib.sha256(source).hexdigest() != HEX_SHA256:
        raise ValueError("unexpected official Intel HEX")
    start_record, eof = source.splitlines()[-2:]
    lines = []
    for offset in range(0, len(image), 16):
        address = BASE + offset
        if offset == 0 or address & 0xFFFF == 0:
            lines.append(hex_record(0, 4, struct.pack(">H", address >> 16)))
        lines.append(hex_record(address & 0xFFFF, 0, image[offset:offset + 16]))
    encoded = b"\r\n".join([*lines, start_record, eof, b""])
    llvm = Path(os.environ.get("LLVM_BIN", "/opt/homebrew/opt/llvm/bin"))
    with tempfile.TemporaryDirectory() as temporary:
        staged = Path(temporary) / "candidate.hex"
        roundtrip = Path(temporary) / "candidate.bin"
        staged.write_bytes(encoded)
        subprocess.run([
            llvm / "llvm-objcopy", "-I", "ihex", "-O", "binary", staged, roundtrip,
        ], check=True)
        if roundtrip.read_bytes() != image:
            raise ValueError("Intel HEX round trip did not preserve the image")
    with path.open("xb") as output:
        output.write(encoded)
    print(f"{path}: {len(image)} bytes at {BASE:#010x}–{BASE + len(image) - 1:#010x}")
    print(f"SHA-256: {hashlib.sha256(encoded).hexdigest()}")


class HooksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = make_test_image()

    def setUp(self):
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.cpu.mem_map(BASE, 0x30000)
        self.cpu.mem_map(0x20000000, 0x10000)
        self.cpu.mem_write(BASE, self.image)
        self.cpu.mem_write(UI + 6, b"\x02\x02")
        self.cpu.mem_write(USB_STATE + 7, b"\x08\x00\x08")
        self.cpu.mem_write(QUEUE, struct.pack("<I", 0x20004000))
        self.events = []
        self.dispatched = []
        self.queue_ok = True
        self.cpu.hook_add(UC_HOOK_CODE, self.queue_send, begin=QUEUE_SEND, end=QUEUE_SEND)
        self.cpu.hook_add(UC_HOOK_CODE, self.knob_handle, begin=KNOB_HANDLE, end=KNOB_HANDLE)

    def queue_send(self, cpu, address, size, data):
        self.assertEqual(cpu.reg_read(UC_ARM_REG_R0), 0x20004000)
        self.assertEqual(cpu.reg_read(UC_ARM_REG_SP) % 8, 0)
        self.assertEqual(cpu.reg_read(UC_ARM_REG_R2), 0)
        self.assertEqual(cpu.reg_read(UC_ARM_REG_R3), 0)
        item = cpu.reg_read(UC_ARM_REG_R1)
        if self.queue_ok:
            self.events.append(cpu.mem_read(item, 1)[0])
        cpu.reg_write(UC_ARM_REG_R0, int(self.queue_ok))
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def knob_handle(self, cpu, address, size, data):
        self.dispatched.append(cpu.reg_read(UC_ARM_REG_R0))
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def run_site(self, address, span=6):
        self.cpu.reg_write(UC_ARM_REG_SP, STACK)
        self.cpu.emu_start(address | 1, address + span, count=120)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), address + span)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_SP), STACK)

    def change(self, address, attenuation):
        self.cpu.reg_write(UC_ARM_REG_R0, USB_STATE)
        self.cpu.reg_write(UC_ARM_REG_R1, attenuation)
        self.run_site(address)

    def test_both_channels_and_both_parser_paths(self):
        first_left, first_right, next_left, next_right = VOLUME_SITES
        self.change(first_left, 10)
        self.change(first_right, 10)
        self.change(next_right, 12)
        self.change(next_left, 12)
        self.change(next_left, 11)
        self.assertEqual(self.events, [0x8C, 0x8C, 0x8D])

    def test_other_outputs_keep_usb_volume_without_knob_events(self):
        for mode in (0, 1, 3):
            self.cpu.mem_write(UI + 7, bytes([mode]))
            self.change(next(iter(VOLUME_SITES)), 20)
            self.assertEqual(self.cpu.mem_read(USB_STATE + 7, 3), b"\x14\x00\x14")
        self.assertEqual(self.events, [])

    def test_optical_and_coax_do_not_send_or_consume_remote_steps(self):
        self.cpu.mem_write(MENU, b"\x00\x01")
        for input_mode in (3, 4):
            self.cpu.mem_write(UI + 6, bytes([input_mode]))
            self.change(next(iter(VOLUME_SITES)), 20)
            self.cpu.reg_write(UC_ARM_REG_R0, 0x8C)
            self.run_site(DISPATCH_SITE, 4)
        self.assertEqual(self.events, [])
        self.assertEqual(self.dispatched, [0, 0])

    def test_queue_failure_does_not_consume_the_change(self):
        address = next(iter(VOLUME_SITES))
        self.queue_ok = False
        self.change(address, 10)
        self.assertEqual(self.cpu.mem_read(USB_STATE + 7, 3), b"\x08\x00\x08")
        self.queue_ok = True
        self.change(address, 10)
        self.assertEqual(self.events, [0x8C])

    def test_observed_two_db_stereo_step_queues_only_one_knob_event(self):
        """The prototype encodes direction, not the size of a UAC delta."""
        self.cpu.mem_write(USB_STATE + 7, b"\x00\x00\x00")
        first_left, first_right, *_ = VOLUME_SITES
        self.change(first_left, 2)
        self.change(first_right, 2)
        self.assertEqual(self.cpu.mem_read(USB_STATE + 7, 3), b"\x02\x00\x02")
        self.assertEqual(self.events, [0x8C])

    def test_input_selection_screen_discards_remote_event(self):
        """Original firmware accepts a knob event on screen 0; the hook drops it."""
        self.cpu.mem_write(MENU, b"\x00\x00")
        self.change(next(iter(VOLUME_SITES)), 10)
        self.assertEqual(self.events, [0x8C])
        self.cpu.reg_write(UC_ARM_REG_R0, self.events[0])
        self.run_site(DISPATCH_SITE, 4)
        self.assertEqual(self.dispatched, [0])

    def test_remote_step_maps_to_original_knob_and_wakes_screen(self):
        self.cpu.mem_write(MENU, b"\x00\x01")
        self.change(next(iter(VOLUME_SITES)), 10)
        self.cpu.reg_write(UC_ARM_REG_R0, self.events[0])
        self.run_site(DISPATCH_SITE, 4)
        self.assertEqual(self.dispatched, [0x0C])
        self.assertEqual(self.cpu.mem_read(UI + 0x13, 1), b"\x01")

    def test_one_stereo_reduction_reaches_59_via_original_volume_branch(self):
        self.cpu.mem_write(MENU, b"\x00\x01")
        self.cpu.mem_write(UI + 3, bytes([60]))
        first_left, first_right, *_ = VOLUME_SITES
        self.change(first_left, 10)
        self.change(first_right, 10)
        for event in self.events:
            self.cpu.reg_write(UC_ARM_REG_R0, event)
            self.run_site(DISPATCH_SITE, 4)
        self.assertEqual(self.dispatched, [0x0C])

        display_requests = []

        def refresh_display(cpu, address, size, data):
            display_requests.append(cpu.mem_read(UI + 3, 1)[0])
            cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

        self.cpu.hook_add(
            UC_HOOK_CODE, refresh_display, begin=REFRESH_DISPLAY, end=REFRESH_DISPLAY,
        )
        self.cpu.reg_write(UC_ARM_REG_SP, STACK)
        self.cpu.mem_write(STACK + 0x18, struct.pack("<I", self.dispatched[0]))
        self.cpu.emu_start(KNOB_VOLUME_BRANCH | 1, KNOB_VOLUME_BRANCH_END, count=120)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), KNOB_VOLUME_BRANCH_END)
        self.assertEqual(self.cpu.mem_read(UI + 3, 1)[0], 59)
        self.assertEqual(display_requests, [59])

    def test_dispatch_drops_remote_steps_in_menu_or_after_output_switch(self):
        self.cpu.mem_write(MENU, b"\x01\x01")
        self.cpu.reg_write(UC_ARM_REG_R0, 0x8C)
        self.run_site(DISPATCH_SITE, 4)
        self.cpu.mem_write(MENU, b"\x00\x01")
        self.cpu.mem_write(UI + 7, b"\x01")
        self.cpu.reg_write(UC_ARM_REG_R0, 0x8D)
        self.run_site(DISPATCH_SITE, 4)
        self.assertEqual(self.dispatched, [0, 0])

    def test_real_knob_event_passes_through_in_menu(self):
        self.cpu.mem_write(MENU, b"\x01\x01")
        self.cpu.reg_write(UC_ARM_REG_R0, 0x0D)
        self.run_site(DISPATCH_SITE, 4)
        self.assertEqual(self.dispatched, [0x0D])

    def test_uninitialized_queue_does_not_consume_the_change(self):
        self.cpu.mem_write(QUEUE, bytes(4))
        self.change(next(iter(VOLUME_SITES)), 10)
        self.assertEqual(self.cpu.mem_read(USB_STATE + 7, 3), b"\x08\x00\x08")
        self.assertEqual(self.events, [])

    def test_pc_attenuation_skipped_only_in_lo_se(self):
        self.cpu.mem_write(STACK + 0x190, struct.pack("<II", 8, 1))
        self.cpu.reg_write(UC_ARM_REG_R3, 8)
        for input_mode, output_mode, gain in (
            (1, 2, 0), (2, 2, 0), (2, 0, 8), (2, 1, 8), (2, 3, 8), (3, 2, 8), (4, 2, 8),
        ):
            self.cpu.mem_write(UI + 6, bytes([input_mode, output_mode]))
            self.run_site(GAIN_SITE)
            self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R6), gain)
            self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R10), gain)
            self.assertEqual(self.cpu.mem_read(STACK + 0x194, 4), struct.pack("<I", 1))

    def test_stored_fixed_lo_is_migrated_to_adjustable_output(self):
        for stored, restored in ((1, 2), (0x11, 0x12), (2, 2), (0x14, 0x14)):
            self.cpu.reg_write(UC_ARM_REG_R0, stored)
            self.run_site(RESTORE_OUTPUT_SITE, 4)
            self.assertEqual(self.cpu.mem_read(UI + 7, 1)[0], restored)

    def test_double_press_toggles_between_po_and_pre(self):
        for current, expected in ((4, 2), (2, 4), (1, 4), (0x12, 0x14)):
            self.cpu.mem_write(UI + 7, bytes([current]))
            self.cpu.emu_start(0x0800A017, 0x0800A058, count=60)
            self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), 0x0800A058)
            self.assertEqual(self.cpu.mem_read(UI + 7, 1)[0], expected)

    def test_settings_both_directions_skip_fixed_lo(self):
        def ram_literal(address):
            return struct.unpack("<I", self.cpu.mem_read(address, 4))[0]

        selection = ram_literal(MENU_OUTPUT)
        editing = ram_literal(0x0800AF94)
        self.cpu.mem_write(editing, b"\x01")
        self.cpu.mem_write(UI + 7, b"\x14")
        self.cpu.reg_write(UC_ARM_REG_SP, STACK)
        for start, end, event in ((0x0800AE96, 0x0800AEF0, 0x0D), (0x0800AEF0, 0x0800AF4A, 0x0C)):
            for current, expected in ((0x14, 0x12), (0x12, 0x14)):
                self.cpu.mem_write(selection, struct.pack("<I", current))
                self.cpu.mem_write(STACK + 0x18, struct.pack("<I", event))
                self.cpu.emu_start(start | 1, end, count=60)
                self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), end)
                self.assertEqual(self.cpu.mem_read(selection, 1)[0], expected)


class AbsoluteVolumeHooksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = make_test_image(absolute=True)

    def setUp(self):
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.cpu.mem_map(BASE, 0x30000)
        self.cpu.mem_map(0x20000000, 0x10000)
        self.cpu.mem_write(BASE, self.image)
        self.cpu.mem_write(UI + 3, b"\x3c")
        self.cpu.mem_write(UI + 6, b"\x02\x02")
        self.cpu.mem_write(MENU, b"\x00\x01")
        self.cpu.mem_write(QUEUE, struct.pack("<I", 0x20004000))
        self.events, self.redraws, self.dispatches = [], [], []
        self.queue_ok = True

        def send(cpu, address, size, data):
            self.assertEqual(cpu.reg_read(UC_ARM_REG_SP) % 8, 0)
            self.assertEqual(cpu.reg_read(UC_ARM_REG_R0), 0x20004000)
            if self.queue_ok:
                self.events.append(cpu.mem_read(cpu.reg_read(UC_ARM_REG_R1), 1)[0])
            cpu.reg_write(UC_ARM_REG_R0, int(self.queue_ok))
            cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

        def redraw(cpu, address, size, data):
            self.assertEqual(cpu.reg_read(UC_ARM_REG_SP) % 8, 0)
            self.redraws.append(cpu.mem_read(UI + 3, 1)[0])
            cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

        def dispatch(cpu, address, size, data):
            self.dispatches.append(cpu.reg_read(UC_ARM_REG_R0))
            cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

        for address, fn in ((QUEUE_SEND, send), (REFRESH_DISPLAY, redraw), (KNOB_HANDLE, dispatch)):
            self.cpu.hook_add(UC_HOOK_CODE, fn, begin=address, end=address)

    def run_site(self, address, span):
        self.cpu.reg_write(UC_ARM_REG_SP, STACK)
        self.cpu.emu_start(address | 1, address + span, count=300)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), address + span)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_SP), STACK)

    def change(self, address, attenuation):
        self.cpu.reg_write(UC_ARM_REG_R0, USB_STATE)
        self.cpu.reg_write(UC_ARM_REG_R1, attenuation)
        self.run_site(address, 6)

    def dispatch(self, event):
        self.cpu.reg_write(UC_ARM_REG_R0, event)
        self.run_site(DISPATCH_SITE, 4)

    def test_all_measured_values_match_offline_model(self):
        from absolute_volume_model import lo_level_for_attenuation
        for attenuation in range(64):
            self.change(next(iter(VOLUME_SITES)), attenuation)
            self.assertEqual(self.events[-1], 0x20 + lo_level_for_attenuation(-attenuation))
            self.dispatch(self.events[-1])
            self.assertEqual(self.cpu.mem_read(UI + 3, 1)[0], lo_level_for_attenuation(-attenuation))

    def test_stereo_and_duplicate_messages_do_not_increment_level(self):
        left, right, *_ = VOLUME_SITES
        for site in (left, right, right):
            self.change(site, 2)
            self.dispatch(self.events[-1])
        self.assertEqual(self.cpu.mem_read(UI + 3, 1)[0], 96)
        self.assertEqual(self.redraws, [96])

    def test_physical_knob_events_remain_untouched(self):
        self.dispatch(0x0C)
        self.dispatch(0x0D)
        self.assertEqual(self.dispatches, [0x0C, 0x0D])
        self.assertEqual(self.cpu.mem_read(UI + 3, 1)[0], 60)

    def test_excluded_states_drop_absolute_event(self):
        for menu, screen, source, output in ((1, 1, 2, 2), (0, 0, 2, 2), (0, 1, 3, 2), (0, 1, 2, 4)):
            self.cpu.mem_write(MENU, bytes([menu, screen]))
            self.cpu.mem_write(UI + 6, bytes([source, output]))
            self.dispatch(0x20 + 99)
            self.assertEqual(self.cpu.mem_read(UI + 3, 1)[0], 60)
        self.assertEqual(self.redraws, [])

    def test_queue_failure_preserves_usb_state(self):
        self.queue_ok = False
        self.cpu.mem_write(USB_STATE + 7, b"\x08\x00\x08")
        self.change(next(iter(VOLUME_SITES)), 2)
        self.assertEqual(self.cpu.mem_read(USB_STATE + 7, 3), b"\x08\x00\x08")
        self.assertEqual(self.events, [])

    def test_only_lo_volume_changes_and_po_volume_is_preserved(self):
        self.cpu.mem_write(UI + 1, b"\x37")
        self.change(next(iter(VOLUME_SITES)), 2)
        self.dispatch(self.events[-1])
        self.assertEqual(self.cpu.mem_read(UI + 1, 1)[0], 55)
        self.assertEqual(self.cpu.mem_read(UI + 3, 1)[0], 96)

    def test_switch_to_po_before_dispatch_drops_pending_lo_update(self):
        self.change(next(iter(VOLUME_SITES)), 2)
        self.cpu.mem_write(UI + 7, b"\x04")
        self.dispatch(self.events[-1])
        self.assertEqual(self.cpu.mem_read(UI + 3, 1)[0], 60)
        self.assertEqual(self.redraws, [])

    def test_switch_to_lo_before_dispatch_drops_pending_po_update(self):
        self.cpu.mem_write(UI + 1, b"\x37")
        self.cpu.mem_write(UI + 7, b"\x14")
        self.change(next(iter(VOLUME_SITES)), 2)
        self.assertEqual(self.events, [0x84 + 96])
        self.cpu.mem_write(UI + 7, b"\x12")
        self.dispatch(self.events[-1])
        self.assertEqual(self.cpu.mem_read(UI + 1, 1)[0], 55)
        self.assertEqual(self.cpu.mem_read(UI + 3, 1)[0], 60)

    def test_pc_attenuation_neutralized_for_both_usb_outputs_only(self):
        self.cpu.mem_write(STACK + 0x190, struct.pack("<II", 8, 1))
        self.cpu.reg_write(UC_ARM_REG_R3, 8)
        for source, output, expected in ((2, 0x12, 0), (2, 0x14, 0), (3, 0x12, 8), (2, 1, 8)):
            self.cpu.mem_write(UI + 6, bytes([source, output]))
            self.run_site(GAIN_SITE, 6)
            self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R6), expected)
            self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R10), expected)
            self.assertEqual(self.cpu.mem_read(STACK + 0x194, 4), struct.pack("<I", 1))

    def test_usb_volume_in_po_changes_only_po(self):
        self.cpu.mem_write(UI + 7, b"\x04")
        self.cpu.mem_write(UI + 1, b"\x37")
        self.change(next(iter(VOLUME_SITES)), 2)
        self.assertEqual(self.events, [0x84 + 96])
        self.dispatch(self.events[-1])
        self.assertEqual(self.cpu.mem_read(UI + 1, 1)[0], 96)
        self.assertEqual(self.cpu.mem_read(UI + 3, 1)[0], 60)
        self.assertEqual(self.cpu.mem_read(USB_STATE + 7, 3), b"\x02\x00\x02")

    def test_attenuation_outside_range_clamps_without_changing_raw_parser_value(self):
        self.change(next(iter(VOLUME_SITES)), 120)
        self.assertEqual(self.events, [0x20])
        self.assertEqual(self.cpu.mem_read(USB_STATE + 7, 3), b"\x78\x00\x78")


class MacOSCurveTest(unittest.TestCase):
    setUp = AbsoluteVolumeHooksTest.setUp
    run_site = AbsoluteVolumeHooksTest.run_site
    change = AbsoluteVolumeHooksTest.change
    dispatch = AbsoluteVolumeHooksTest.dispatch

    @classmethod
    def setUpClass(cls):
        cls.image = make_test_image(absolute=True, fix_po=True, macos_curve=True)

    def test_all_observed_db_values_on_both_outputs(self):
        from absolute_volume_model import macos_scalar_level_for_attenuation
        for output, event_base, offset in ((2, 0x20, 3), (0x0c, 0x84, 1)):
            self.cpu.mem_write(UI + 7, bytes([output]))
            for attenuation in range(64):
                self.change(next(iter(VOLUME_SITES)), attenuation)
                expected = macos_scalar_level_for_attenuation(-attenuation)
                self.assertEqual(self.events[-1], event_base + expected)
                self.dispatch(self.events[-1])
                self.assertEqual(self.cpu.mem_read(UI + offset, 1)[0], expected)

    def test_observed_percentages_and_endpoint(self):
        from absolute_volume_model import macos_scalar_level_for_attenuation
        self.assertEqual(macos_scalar_level_for_attenuation(-31), 26)
        self.assertEqual(macos_scalar_level_for_attenuation(-18), 51)
        self.assertEqual(macos_scalar_level_for_attenuation(-8), 75)
        self.assertEqual(macos_scalar_level_for_attenuation(-63), 0)
        self.assertEqual(macos_scalar_level_for_attenuation(0), 99)

    def test_physical_knob_and_cross_output_isolation(self):
        self.cpu.mem_write(UI + 7, b"\x0c")
        self.change(next(iter(VOLUME_SITES)), 8)
        event = self.events[-1]
        self.cpu.mem_write(UI + 7, b"\x02")
        self.dispatch(event)
        self.assertEqual(self.cpu.mem_read(UI + 1, 1)[0], 0)
        self.assertEqual(self.cpu.mem_read(UI + 3, 1)[0], 60)
        self.dispatch(0x0c)
        self.assertEqual(self.dispatches[-1], 0x0c)

    def test_screen_zero_and_flagged_po(self):
        self.cpu.mem_write(MENU, b"\x00\x00")
        self.cpu.mem_write(UI + 7, b"\x1c")
        self.change(next(iter(VOLUME_SITES)), 31)
        self.dispatch(self.events[-1])
        self.assertEqual(self.cpu.mem_read(UI + 1, 1)[0], 26)
        self.assertEqual(self.cpu.mem_read(MENU + 1, 1), b"\x01")

    def test_duplicate_stereo_message_redraws_once(self):
        left, right, *_ = VOLUME_SITES
        for site in (left, right):
            self.change(site, 18)
            self.dispatch(self.events[-1])
        self.assertEqual(self.cpu.mem_read(UI + 3, 1)[0], 51)
        self.assertEqual(self.redraws, [51])

    def test_failure_to_queue_does_not_change_usb_state(self):
        self.queue_ok = False
        self.cpu.mem_write(USB_STATE + 7, b"\x08\x00\x08")
        self.change(next(iter(VOLUME_SITES)), 18)
        self.assertEqual(self.cpu.mem_read(USB_STATE + 7, 3), b"\x08\x00\x08")
        self.assertEqual(self.events, [])


class AbsolutePOFixedTest(AbsoluteVolumeHooksTest):
    @classmethod
    def setUpClass(cls):
        cls.image = make_test_image(absolute=True, fix_po=True)

    def test_excluded_states_drop_absolute_event(self):
        for menu, screen, source, output in ((1, 1, 2, 2), (0, 3, 2, 2), (0, 1, 3, 2), (0, 1, 2, 4)):
            self.cpu.mem_write(MENU, bytes([menu, screen]))
            self.cpu.mem_write(UI + 6, bytes([source, output]))
            self.dispatch(0x20 + 99)
            self.assertEqual(self.cpu.mem_read(UI + 3, 1)[0], 60)
        self.assertEqual(self.redraws, [])

    def test_po_observed_c_and_all_headphone_flags(self):
        for mode in (0, 4, 8, 12, 0x1c):
            self.cpu.mem_write(UI + 7, bytes([mode]))
            self.cpu.mem_write(UI + 1, b"\x37")
            self.change(next(iter(VOLUME_SITES)), 2)
            self.assertEqual(self.events[-1], 0x84 + 96)
            self.dispatch(self.events[-1])
            self.assertEqual(self.cpu.mem_read(UI + 1, 1)[0], 96)

    def test_screen_zero_displays_volume_and_updates_po(self):
        self.cpu.mem_write(MENU, b"\x00\x00")
        self.cpu.mem_write(UI + 7, b"\x0c")
        self.change(next(iter(VOLUME_SITES)), 2)
        self.dispatch(self.events[-1])
        self.assertEqual(self.cpu.mem_read(UI + 1, 1)[0], 96)
        self.assertEqual(self.cpu.mem_read(MENU + 1, 1), b"\x01")
        self.assertEqual(self.redraws, [60])

    def test_headphone_flags_can_change_without_switching_output(self):
        self.cpu.mem_write(UI + 7, b"\x04")
        self.change(next(iter(VOLUME_SITES)), 2)
        self.cpu.mem_write(UI + 7, b"\x0c")
        self.dispatch(self.events[-1])
        self.assertEqual(self.cpu.mem_read(UI + 1, 1)[0], 96)

    def test_uac_gain_neutralized_for_observed_po_flags(self):
        self.cpu.mem_write(STACK + 0x190, struct.pack("<II", 8, 1))
        self.cpu.reg_write(UC_ARM_REG_R3, 8)
        for mode in (0x04, 0x08, 0x0c, 0x1c):
            self.cpu.mem_write(UI + 6, bytes([2, mode]))
            self.run_site(GAIN_SITE, 6)
            self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R6), 0)
            self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R10), 0)
            self.assertEqual(self.cpu.mem_read(STACK + 0x194, 4), struct.pack("<I", 1))


class AbsoluteTraceHooksTest(AbsoluteVolumeHooksTest):
    @classmethod
    def setUpClass(cls):
        cls.image = make_test_image(absolute=True, absolute_trace=True)

    def test_po_event_traces_through_queue_and_dispatch(self):
        self.cpu.mem_write(UI + 7, b"\x04")
        self.change(next(iter(VOLUME_SITES)), 2)
        self.assertEqual(self.cpu.mem_read(0x2000B410, 3), b"\x01\x01\x00")
        self.dispatch(self.events[-1])
        self.assertEqual(self.cpu.mem_read(0x2000B410, 7), b"\x01\x01\x01\x05\x02\x04\x01")
        self.assertEqual(self.cpu.mem_read(UI + 1, 1)[0], 96)

    def test_po_event_after_switch_traces_output_mismatch(self):
        self.cpu.mem_write(UI + 7, b"\x04")
        self.change(next(iter(VOLUME_SITES)), 2)
        self.cpu.mem_write(UI + 7, b"\x02")
        self.dispatch(self.events[-1])
        self.assertEqual(self.cpu.mem_read(0x2000B413, 1), b"\x04")

    def test_same_value_has_distinct_trace_reason(self):
        self.cpu.mem_write(UI + 7, b"\x04")
        self.cpu.mem_write(UI + 1, b"\x60")
        self.change(next(iter(VOLUME_SITES)), 2)
        self.dispatch(self.events[-1])
        self.assertEqual(self.cpu.mem_read(0x2000B413, 1), b"\x06")
        self.assertEqual(self.redraws, [])


class OriginalDispatchIntegrationTest(unittest.TestCase):
    """Execute the real knob handler; stub its clock and display functions only."""

    @classmethod
    def setUpClass(cls):
        cls.image = make_test_image()

    def setUp(self):
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.cpu.mem_map(BASE, 0x30000)
        self.cpu.mem_map(0x20000000, 0x10000)
        self.cpu.mem_write(BASE, self.image)
        self.cpu.mem_write(UI + 3, bytes([60, 0, 0, 2, 2]))
        self.cpu.mem_write(UI + 0x13, b"\x01")
        self.calls = []
        self.cpu.hook_add(UC_HOOK_CODE, self.external)

    def external(self, cpu, address, size, data):
        if address in (0x0802079C, 0x080150B8, 0x0801496C, 0x08014884):
            self.calls.append(address)
            cpu.reg_write(UC_ARM_REG_R0, 1000)
            cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def dispatch(self, event):
        self.cpu.reg_write(UC_ARM_REG_SP, STACK)
        self.cpu.reg_write(UC_ARM_REG_R0, event)
        self.cpu.emu_start(DISPATCH_SITE | 1, DISPATCH_SITE + 4, count=5000)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), DISPATCH_SITE + 4)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_SP), STACK)

    def test_screen_one_executes_original_handler_and_decreases_volume(self):
        self.cpu.mem_write(MENU, b"\x00\x01")
        self.dispatch(0x8C)
        self.assertEqual(self.cpu.mem_read(UI + 3, 1), b"\x3b")
        self.assertIn(0x080150B8, self.calls)

    def test_screen_two_defers_volume_event_to_next_handler_call(self):
        self.cpu.mem_write(MENU, b"\x00\x02")
        self.dispatch(0x8C)
        self.assertEqual(self.cpu.mem_read(UI + 3, 1), b"\x3c")
        self.assertEqual(self.cpu.mem_read(MENU, 2), b"\x00\x01")
        self.dispatch(0)
        self.assertEqual(self.cpu.mem_read(UI + 3, 1), b"\x3b")


class VolumeTraceTest(HooksTest):
    @classmethod
    def setUpClass(cls):
        cls.image = make_test_image(volume_trace=True)

    def test_trace_records_queue_and_dispatch(self):
        self.cpu.mem_write(MENU, b"\x00\x01")
        self.change(next(iter(VOLUME_SITES)), 10)
        self.assertEqual(self.cpu.mem_read(0x2000B410, 3), b"\x01\x01\x00")
        self.cpu.reg_write(UC_ARM_REG_R0, self.events[0])
        self.run_site(DISPATCH_SITE, 4)
        self.assertEqual(self.dispatched, [0x0C])
        self.assertEqual(self.cpu.mem_read(0x2000B410, 7), b"\x01\x01\x01\x05\x02\x02\x01")

    def test_trace_distinguishes_each_dispatch_rejection(self):
        for menu, screen, input_mode, output, reason in (
            (1, 1, 2, 2, 1), (0, 0, 2, 2, 2),
            (0, 1, 3, 2, 3), (0, 1, 2, 4, 4),
        ):
            self.cpu.mem_write(MENU, bytes([menu, screen]))
            self.cpu.mem_write(UI + 6, bytes([input_mode, output]))
            self.cpu.reg_write(UC_ARM_REG_R0, 0x8C)
            self.run_site(DISPATCH_SITE, 4)
            self.assertEqual(self.cpu.mem_read(0x2000B413, 1)[0], reason)
        self.assertEqual(self.dispatched, [0, 0, 0, 0])

    def test_trace_records_attempt_without_queue(self):
        self.cpu.mem_write(QUEUE, bytes(4))
        self.change(next(iter(VOLUME_SITES)), 10)
        self.assertEqual(self.cpu.mem_read(0x2000B410, 3), b"\x01\x00\x00")

    def test_trace_display_formats_and_retains_delay(self):
        self.cpu.mem_write(MENU, b"\x00\x01")
        self.cpu.mem_write(0x2000B410, b"\x01\x02\x03\x05\x02\x02\x01\x18")
        display = BASE + 4
        self.cpu.mem_write(UI + 0x48, struct.pack("<I", display | 1))
        calls = []

        def draw(cpu, address, size, data):
            self.assertEqual(cpu.reg_read(UC_ARM_REG_SP) % 8, 0)
            calls.append(bytes(cpu.mem_read(cpu.reg_read(UC_ARM_REG_R0), 8)))
            cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

        def sleep(cpu, address, size, data):
            calls.append(cpu.reg_read(UC_ARM_REG_R0))
            cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

        self.cpu.hook_add(UC_HOOK_CODE, draw, begin=display, end=display)
        self.cpu.hook_add(UC_HOOK_CODE, sleep, begin=0x0801F744, end=0x0801F744)
        self.cpu.reg_write(UC_ARM_REG_R0, 10)
        self.run_site(0x080147EE, 4)
        self.assertEqual(calls, [b"1235221\x00", 10])


class DiagnosticTest(unittest.TestCase):
    STATE = 0x2000B410
    RX_SITE = 0x08017C78
    DISPLAY_SITE = 0x080147EE
    DISPLAY_BUSY = 0x2000038C
    DELAY = 0x0801F744
    BUFFER = 0x2000138B
    LCD = BASE + 4

    @classmethod
    def setUpClass(cls):
        cls.image = make_test_image(diagnostic=True)

    def setUp(self):
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.cpu.mem_map(BASE, 0x30000)
        self.cpu.mem_map(0x20000000, 0x10000)
        self.cpu.mem_write(BASE, self.image)
        self.cpu.mem_write(UI + 0x48, struct.pack("<I", self.LCD | 1))
        self.cpu.mem_write(MENU, b"\x00\x01")
        self.displayed = []
        self.delays = []
        self.cpu.hook_add(UC_HOOK_CODE, self.draw, begin=self.LCD, end=self.LCD)
        self.cpu.hook_add(UC_HOOK_CODE, self.sleep, begin=self.DELAY, end=self.DELAY)

    def draw(self, cpu, address, size, data):
        self.assertEqual(cpu.reg_read(UC_ARM_REG_SP) % 8, 0)
        self.displayed.append(bytes(cpu.mem_read(cpu.reg_read(UC_ARM_REG_R0), 8)))
        cpu.reg_write(UC_ARM_REG_R0, 0)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def sleep(self, cpu, address, size, data):
        self.delays.append(cpu.reg_read(UC_ARM_REG_R0))
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def run_code(self, address, end, r0=0, r1=0, r2=0):
        self.cpu.reg_write(UC_ARM_REG_SP, STACK)
        self.cpu.reg_write(UC_ARM_REG_R0, r0)
        self.cpu.reg_write(UC_ARM_REG_R1, r1)
        self.cpu.reg_write(UC_ARM_REG_R2, r2)
        self.cpu.reg_write(UC_ARM_REG_LR, end | 1)
        self.cpu.emu_start(address | 1, end, count=200)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), end)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_SP), STACK)

    def receive(self, payload):
        self.cpu.mem_write(self.BUFFER, payload)
        self.run_code(self.RX_SITE, self.RX_SITE + 4, self.BUFFER)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R6), payload[0])
        self.assertEqual(self.cpu.mem_read(self.BUFFER, len(payload)), payload)

    def test_extended_startup_zero_fill_preserves_stack_top(self):
        self.assertEqual(struct.unpack_from("<I", self.image)[0], self.STATE)
        _, start, size, function = struct.unpack_from("<IIII", self.image, 0x08036EF8 - BASE)
        self.assertEqual(start + size, self.STATE + 8)
        self.cpu.mem_write(self.STATE, b"\xff" * 9)
        self.run_code(function, BASE, r1=self.STATE, r2=8)
        self.assertEqual(self.cpu.mem_read(self.STATE, 9), bytes(8) + b"\xff")

    def test_i2c_receiver_captures_raw_bytes_without_counting_empty_writes(self):
        self.receive(b"\x01\xfe\xee")
        self.assertEqual(self.cpu.mem_read(self.STATE, 4), bytes(4))
        self.receive(b"\x03\x20\xff")
        self.assertEqual(self.cpu.mem_read(self.STATE, 4), b"\x01\x20\xff\x00")
        self.cpu.mem_write(self.STATE, b"\x63")
        self.receive(b"\x02\x11\xfe")
        self.assertEqual(self.cpu.mem_read(self.STATE, 4), b"\x00\x11\x00\x00")

    def test_each_volume_site_preserves_stock_volume_and_counts_parser_entry(self):
        for count, address in enumerate(VOLUME_SITES, start=1):
            self.cpu.mem_write(USB_STATE + 7, b"\x00\x55\x00")
            self.run_code(address, address + 6, r0=USB_STATE, r1=17)
            self.assertEqual(self.cpu.mem_read(USB_STATE + 7, 3), b"\x11\x55\x11")
            self.assertEqual(self.cpu.mem_read(self.STATE + 4, 1), bytes([count]))
        self.cpu.mem_write(self.STATE + 4, b"\x09")
        self.run_code(address, address + 6, r0=USB_STATE, r1=17)
        self.assertEqual(self.cpu.mem_read(self.STATE + 4, 1), b"\x00")

    def test_diagnostic_display_preserves_delay_and_skips_menu_and_busy_lcd(self):
        self.cpu.mem_write(self.STATE, b"\x0c\x20\xff\x00\x03")
        for menu, busy, expected in (
            (b"\x00\x01", 0, [b"12320FF\x00"]),
            (b"\x01\x01", 0, []),
            (b"\x00\x03", 0, []),
            (b"\x00\x02", 1, []),
        ):
            self.displayed.clear()
            self.cpu.mem_write(MENU, menu)
            self.cpu.mem_write(self.DISPLAY_BUSY, bytes([busy]))
            self.cpu.mem_write(self.STATE + 5, b"\x17")
            self.run_code(self.DISPLAY_SITE, self.DISPLAY_SITE + 4, r0=10)
            self.assertEqual(self.displayed, [])
            self.run_code(self.DISPLAY_SITE, self.DISPLAY_SITE + 4, r0=10)
            self.assertEqual(self.displayed, expected)
        self.assertEqual(self.delays, [10] * 8)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    exports = parser.add_mutually_exclusive_group()
    exports.add_argument("--emit-candidate", type=Path)
    exports.add_argument("--emit-diagnostic", type=Path)
    exports.add_argument("--emit-volume-trace", type=Path)
    exports.add_argument("--emit-absolute", type=Path)
    exports.add_argument("--emit-absolute-trace", type=Path)
    exports.add_argument("--emit-absolute-po-fix", type=Path)
    exports.add_argument("--emit-macos-curve", type=Path)
    exports.add_argument("--emit-remote-output", type=Path)
    exports.add_argument("--emit-remote-toggle", type=Path)
    exports.add_argument("--emit-remote-steps", type=Path)
    exports.add_argument("--emit-readback-candidate", type=Path)
    exports.add_argument("--emit-readback-guard", type=Path)
    exports.add_argument("--emit-readback-nack", type=Path)
    exports.add_argument("--emit-exact-volume", type=Path)
    exports.add_argument("--emit-hid-only-volume", type=Path)
    exports.add_argument("--emit-late-irq", type=Path)
    args, test_args = parser.parse_known_args()
    run = unittest.main(argv=[sys.argv[0], *test_args], exit=False)
    if not run.result.wasSuccessful():
        sys.exit(1)
    if args.emit_candidate is not None:
        export_candidate(args.emit_candidate, HooksTest.image)
    if args.emit_diagnostic is not None:
        export_candidate(args.emit_diagnostic, DiagnosticTest.image)
    if args.emit_volume_trace is not None:
        export_candidate(args.emit_volume_trace, VolumeTraceTest.image)
    if args.emit_absolute is not None:
        export_candidate(args.emit_absolute, AbsoluteVolumeHooksTest.image)
    if args.emit_absolute_trace is not None:
        export_candidate(args.emit_absolute_trace, AbsoluteTraceHooksTest.image)
    if args.emit_absolute_po_fix is not None:
        export_candidate(args.emit_absolute_po_fix, AbsolutePOFixedTest.image)
    if args.emit_macos_curve is not None:
        export_candidate(args.emit_macos_curve, MacOSCurveTest.image)
    if args.emit_remote_output is not None:
        from test_m79_remote_output import RemoteOutputTest
        remote_suite = unittest.defaultTestLoader.loadTestsFromTestCase(RemoteOutputTest)
        if not unittest.TextTestRunner(verbosity=2).run(remote_suite).wasSuccessful():
            sys.exit(1)
        export_candidate(args.emit_remote_output, RemoteOutputTest.image)
    if args.emit_remote_toggle is not None:
        from test_m79_remote_toggle import RemoteToggleTest
        toggle_suite = unittest.defaultTestLoader.loadTestsFromTestCase(RemoteToggleTest)
        if not unittest.TextTestRunner(verbosity=2).run(toggle_suite).wasSuccessful():
            sys.exit(1)
        export_candidate(args.emit_remote_toggle, RemoteToggleTest.image)
    if args.emit_remote_steps is not None:
        from test_m79_remote_steps import RealKnobStepTest, RemoteStepsTest
        step_suite = unittest.TestSuite(
            unittest.defaultTestLoader.loadTestsFromTestCase(cls)
            for cls in (RemoteStepsTest, RealKnobStepTest)
        )
        if not unittest.TextTestRunner(verbosity=2).run(step_suite).wasSuccessful():
            sys.exit(1)
        export_candidate(args.emit_remote_steps, RemoteStepsTest.image)
    if args.emit_readback_candidate is not None:
        from test_m79_readback_prototype import (
            ReadbackControlRegressionTest, ReadbackKnobRegressionTest, ReadbackPrototypeTest,
        )
        readback_suite = unittest.TestSuite(
            unittest.defaultTestLoader.loadTestsFromTestCase(cls)
            for cls in (ReadbackPrototypeTest, ReadbackControlRegressionTest, ReadbackKnobRegressionTest)
        )
        if not unittest.TextTestRunner(verbosity=2).run(readback_suite).wasSuccessful():
            sys.exit(1)
        export_candidate(args.emit_readback_candidate, ReadbackPrototypeTest.image)
    if args.emit_readback_guard is not None:
        from test_gd32_i2c_guard_experiment import (
            GuardExperimentTest, GuardedControlsRegression, GuardedDirectionRegression,
            GuardedKnobRegression,
        )
        from test_k11_readback_model import StatusDecoderTest
        guard_suite = unittest.TestSuite(
            unittest.defaultTestLoader.loadTestsFromTestCase(cls)
            for cls in (GuardExperimentTest, GuardedDirectionRegression,
                        GuardedControlsRegression, GuardedKnobRegression, StatusDecoderTest)
        )
        if not unittest.TextTestRunner(verbosity=2).run(guard_suite).wasSuccessful():
            sys.exit(1)
        export_candidate(args.emit_readback_guard, GuardExperimentTest.image)
    if args.emit_readback_nack is not None:
        from test_gd32_i2c_error_irq import I2CErrorIRQTest
        from test_gd32_i2c_nack_experiment import (
            NackControlsRegression, NackDirectionRegression, NackExperimentTest,
            NackGuardRegression, NackKnobRegression,
        )
        from test_k11_readback_model import StatusDecoderTest
        nack_suite = unittest.TestSuite(
            unittest.defaultTestLoader.loadTestsFromTestCase(cls)
            for cls in (I2CErrorIRQTest, NackExperimentTest, NackGuardRegression,
                        NackDirectionRegression, NackControlsRegression,
                        NackKnobRegression, StatusDecoderTest)
        )
        if not unittest.TextTestRunner(verbosity=2).run(nack_suite).wasSuccessful():
            sys.exit(1)
        export_candidate(args.emit_readback_nack, NackExperimentTest.image)
    if args.emit_exact_volume is not None:
        from test_gd32_i2c_error_irq import I2CErrorIRQTest
        from test_k11_readback_model import StatusDecoderTest
        from test_m79_exact_volume import (
            ExactDirectionRegression, ExactGuardRegression, ExactKnobRegression,
            ExactNackRegression, ExactReceiverTest, ExactVolumeTest,
        )
        exact_suite = unittest.TestSuite(
            unittest.defaultTestLoader.loadTestsFromTestCase(cls)
            for cls in (I2CErrorIRQTest, ExactVolumeTest, ExactReceiverTest,
                        ExactNackRegression, ExactGuardRegression,
                        ExactDirectionRegression, ExactKnobRegression, StatusDecoderTest)
        )
        if not unittest.TextTestRunner(verbosity=2).run(exact_suite).wasSuccessful():
            sys.exit(1)
        export_candidate(args.emit_exact_volume, ExactVolumeTest.image)
    if args.emit_hid_only_volume is not None:
        from test_gd32_i2c_error_irq import I2CErrorIRQTest
        from test_k11_readback_model import StatusDecoderTest
        from test_m79_hid_only_volume import (
            HIDOnlyDirectionRegression, HIDOnlyGuardRegression, HIDOnlyKnobRegression,
            HIDOnlyNackRegression, HIDOnlyReceiverTest, HIDOnlyVolumeTest,
        )
        hid_suite = unittest.TestSuite(
            unittest.defaultTestLoader.loadTestsFromTestCase(cls)
            for cls in (I2CErrorIRQTest, HIDOnlyVolumeTest, HIDOnlyReceiverTest,
                        HIDOnlyNackRegression, HIDOnlyGuardRegression,
                        HIDOnlyDirectionRegression, HIDOnlyKnobRegression, StatusDecoderTest)
        )
        if not unittest.TextTestRunner(verbosity=2).run(hid_suite).wasSuccessful():
            sys.exit(1)
        export_candidate(args.emit_hid_only_volume, HIDOnlyVolumeTest.image)
    if args.emit_late_irq is not None:
        from test_gd32_i2c_error_irq import I2CErrorIRQTest
        from test_hid_only_late_irq_experiment import (
            ExperimentalDirectionRegression, ExperimentalGuardRegression,
            ExperimentalKnobRegression, ExperimentalReceiverRegression,
            ExperimentalVolumeRegression, LateIRQExperiment,
        )
        from test_k11_readback_model import StatusDecoderTest
        late_suite = unittest.TestSuite(
            unittest.defaultTestLoader.loadTestsFromTestCase(cls)
            for cls in (I2CErrorIRQTest, LateIRQExperiment, ExperimentalVolumeRegression,
                        ExperimentalReceiverRegression, ExperimentalGuardRegression,
                        ExperimentalDirectionRegression, ExperimentalKnobRegression,
                        StatusDecoderTest)
        )
        if not unittest.TextTestRunner(verbosity=2).run(late_suite).wasSuccessful():
            sys.exit(1)
        export_candidate(args.emit_late_irq, LateIRQExperiment.image)
