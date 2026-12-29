# FiiO K11 R2R firmware and controls investigation

This repository investigates the M79 GD32 application firmware and the
SA9312L USB bridge to control the K11 R2R's local output and volume from macOS,
without additional hardware. The separate
[FiioController](https://github.com/ivomachado/fiio-controller) app uses the
experimental protocol; it does not install or verify firmware.

> **Experimental and potentially unsafe:** Device freezes have been observed,
> including with the controller closed. Independent flash readback and
> recovery from a failed boot have not been established. Suspend further
> device reads and writes pending investigation. The controller's EEPROM
> preflight also performs a read, even with automatic polling disabled.
> A bootloader acknowledgement does not verify the flash contents.

Some modified images may disable USB volume attenuation; a command can set
the active output to **99**. Zero has not been confirmed as silence and mute
has not been validated end to end. Disconnect or mute headphones and
amplifiers during initial testing; use an independent amplifier power switch
or mute, not device or macOS mute. Flashing any image requires explicit
authorization for that exact image.

## Current evidence

- The latest image added to the repository and **sent**, on December 23, was
  `M79-HID-ONLY-LATE-IRQ-OFFLINE-UNVERIFIED.hex`. The bootloader acknowledged
  erase and transfer of 95 pages, but there was no independent flash readback.
  On December 29, 2026, the owner reported daily use of the latest generated
  image and no freezes in the preceding few days; this does not establish
  recovery from a failed boot.
- After flashing, physical polling tests included malformed responses in two
  runs; the owner confirmed the buttons still worked after the second run. A
  later run completed 3,999 valid reads over approximately 2 hours 14 minutes.
  The script could not detect a physical freeze if HID responses continued;
  button operation was confirmed at intermediate points. These observations
  do not prove long-term stability.
- The earlier `M79-HID-ONLY-EXACT-VOLUME-OFFLINE-UNVERIFIED.hex` was exercised
  and repeatedly froze, including with the app open and closed. A reboot
  restored operation in those observations. This does not prove recovery from
  an image that fails to boot.
- Earlier variants demonstrated remote output selection and local-volume
  changes; not every capability or analog output was verified on every image.
- Only the GD32 application was modified. No modified SA9312L image was
  generated or written. The stock bridge forwarded selected HID-derived I²C
  messages to the GD32; this does not establish support for arbitrary HID
  reports or stable operation under all playback conditions.

## Files and further details

- Official M79 package: `K11 R2R M79 Firmware.zip`; original GD32 application:
  `K11 R2R M79 Firmware/k11R2R_app1_m79.hex`. The `.bin` beside it is derived
  for analysis. The application image is **not** a bootloader backup.
- [HID control notes](CONTROLE-HID.md) and
  [detailed investigation](fiio-k11-r2r.md) contain historical evidence.
  Their historical status summaries predate the latest image and should not
  be treated as current.
- [Agent notes](AGENTS.md) contain additional safety constraints and records.
  External `kflasher` checkouts are not part of this repository.
