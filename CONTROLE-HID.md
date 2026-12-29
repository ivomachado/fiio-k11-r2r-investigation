# Controlling the FiiO K11 R2R from a Mac

> **Historical document:** The status below is outdated. The later
> `M79-HID-ONLY-LATE-IRQ-OFFLINE-UNVERIFIED.hex` was sent without independent
> readback and subsequently tested. The earlier exact-volume image repeatedly
> froze. All references below to the "latest" image and pending tests describe
> that earlier point in time. Commands are historical examples: suspend device
> reads and writes pending investigation; do not run them in the meantime.
> See the [current English overview](README.md).

## Status and limitations

The most recently sent image is
`M79-HID-ONLY-EXACT-VOLUME-OFFLINE-UNVERIFIED.hex`. The bootloader confirmed
erasure and transfer, but the flash was not read back; restart and device tests
are still pending. In the previous image, selection, toggle, and steps were
exercised and the results checked through state readings; the display was not
independently observed at every step. The user tested volume in the PO audio;
LO SE is considered likely to work, but was not tested. Mute is outside the
current scope.

Control works through normal HID `2972:0099`, without changing the Mac's UAC
slider. The SA9312L receives the report and forwards bytes over I²C to the
GD32. The modified GD32 firmware interprets these bytes and executes the action
in the UI task.

In the previous image, the Mac was able to read the active output and local
volumes; this readback was preserved in the new variant, which has not yet been
physically tested. An HID response to a write command alone does not confirm
that the GD32 executed the action; the state must be queried or the device
observed.

## Available commands

In the latest variant, the helper accepts:

```sh
swift sa9312-select-output.swift --installed-exact-volume-candidate po
swift sa9312-select-output.swift --installed-exact-volume-candidate lo-se
swift sa9312-select-output.swift --installed-exact-volume-candidate toggle
swift sa9312-select-output.swift --installed-exact-volume-candidate up
swift sa9312-select-output.swift --installed-exact-volume-candidate down
swift sa9312-select-output.swift --installed-exact-volume-candidate set 23
```

| Command | Intended action | Repetition |
| --- | --- | --- |
| `po` | Select PO | Idempotent: if PO is already active, it remains on PO |
| `lo-se` | Select LO SE (PRE) | Idempotent: if LO SE is already active, it remains on LO SE |
| `toggle` | Toggle between PO and LO SE | Each execution toggles again |
| `up` | Raise the active output by one knob step | Each execution adds one step |
| `down` | Lower the active output by one knob step | Each execution subtracts one step |
| `set N` | Set the exact local level `0..99` | Repeating the same level does not change it again |

The helper **does not identify which image is installed**. Use the
`--installed-exact-volume-candidate` option only after installing the
corresponding image. It sends an EEPROM read as a positive control before the
command, validates the descriptor and the response sequence, and does not
retry commands automatically. In the event of a timeout, the command may have
been executed: repeating `toggle`, `up`, or `down` may produce a second action.

Remote events are discarded when the menu is open, the screen is outside
`0..2`, or the output state is unrecognized. On screen 2, the original knob
logic may defer a step until the next UI iteration. The two outputs maintain
separate local volumes; preservation was observed in readings during output
switches and steps on the device.

## Querying the output and volume

```sh
swift sa9312-readback-probe.swift --installed-exact-volume-candidate --active-only
```

The `--active-only` option shows only the active output and its volume. Without
it, the helper also shows both local volumes, the input, and the flags. The
frame transmitted by the device always contains both volumes; the option only
filters what is displayed. The helper validates sequence, size, signature,
version, bounds, and XOR, and does not retry the read automatically.

## Report protocol

Each line below is an Output report ID `1` with **16 bytes including the ID**.
`SS` is a nonzero sequence number chosen by the client; the helper uses `72`
for the command. The fixed fields observed for this write are
`11 98 D6 7F 00 01`. The final significant byte is forwarded after `7F` as a
two-byte I²C frame to the GD32.

| Action | HID report |
| --- | --- |
| PO | `01 SS 11 98 D6 7F 00 01 A1 00 00 00 00 00 00 00` |
| LO SE | `01 SS 11 98 D6 7F 00 01 A2 00 00 00 00 00 00 00` |
| Toggle | `01 SS 11 98 D6 7F 00 01 A3 00 00 00 00 00 00 00` |
| One step up | `01 SS 11 98 D6 7F 00 01 A4 00 00 00 00 00 00 00` |
| One step down | `01 SS 11 98 D6 7F 00 01 A5 00 00 00 00 00 00 00` |
| Exact volume | `01 SS 11 98 D6 7F 00 01 NN 00 00 00 00 00 00 00` (`NN` from `00` to `63` hexadecimal) |

In the latest variant, the GD32 recognizes complete messages `7F A1` through
`7F A5` and `7F NN` with level `0..99`. It queues a specific event for the UI
task. The selection commands reproduce the identified effects of a double
click; the step commands are converted into the original knob events, `0D` for
up and `0C` for down. These numbers are internal GD32 events, not independent
HID reports.

The helper expects a 32-byte Input report ID `1`, with `SS` at position 7 and
zero size at position 8, using zero-based indices. Reports with another
sequence are ignored. The response indicates that the bridge responded, not
that the queue accepted the request or that the output/volume changed.

## Absolute volume via UAC in earlier variants

In the previous variant, an absolute volume command over the same transport
was tested on the display, using the existing UAC parser:

```text
01 SS 11 98 D6 20 00 01 VV 00 00 00 00 00 00 00
```

`VV` is a signed two's-complement UAC value: `D0`, for example, represents
−48 dB and brought the PO display to 6 in the previous Mac curve image. The
GD32 transforms attenuation `a` using the curve
`round(99 × ((63 − min(a, 63)) / 63)²)`, respecting the UI conditions and the
active output. There are 64 attenuation values in this range, not 100
independent positions. The `up`/`down` commands, on the other hand, use one
local knob step.

The new image sent offers all 100 levels directly over HID and was designed to
make UAC volume have no effect on PO/LO SE with USB input. Physical testing is
still pending. In this variant, `NN` is the integer level from 0 to 99, not
attenuation in dB:

```text
01 SS 11 98 D6 7F 00 01 NN 00 00 00 00 00 00 00
```

After restarting into the image sent, the helper accepts, for example:

```sh
swift sa9312-select-output.swift --installed-exact-volume-candidate set 23
```

This variant does not remove the macOS slider: the USB descriptors are
presented by the SA9312L bridge and were not modified.

In the previous variant, the UAC value `00` corresponded to the top of the
range and could bring the active output to **99**. In the new `7F NN` command,
`NN=00` means local level 0 and `NN=63` hexadecimal means 99. Level zero as
silence and the mute path have not been validated end to end.

## References

- `sa9312-select-output.swift`: macOS helper for selection, toggling, and
  steps; it does not read state or retry requests automatically.
- `sa9312-readback-probe.swift`: experimental output and volume readback.
- `exercise_k11_controls.py`: physical exercise limited to three cycles,
  run only when explicitly requested.
- `m79-remote-output.s`: command recognition and remote dispatch.
- `m79-absolute-hooks.s`: absolute volume mapping and integration with the UI
  queue.
- `test_m79_remote_steps.py` and `test_m79_lo_se.py`: offline tests.
- `fiio-k11-r2r.md`: hashes, flashing history, evidence, and limitations.
