# FiiO K11 R2R — M79

> **Historical status notice:** The opening summary below predates
> `M79-HID-ONLY-LATE-IRQ-OFFLINE-UNVERIFIED.hex`, the latest image sent.
> Its transfer was acknowledged but not independently read back; subsequent
> physical polling tests are documented below. The earlier exact-volume image
> repeatedly froze. Status statements throughout this document describe the
> point in the investigation at which they were recorded, not necessarily the
> current state. Commands and tests are historical examples; offline generation
> is distinct from device operations. Suspend device reads and writes pending
> investigation. See the [current overview](README.md).

[HID control commands](CONTROLE-HID.md): helper usage, frames,
selection, toggle and step behavior, and limitations.

**Current criterion:** control the local volume of the active output, **PO or LO SE (PRE)**, from the Mac, with changes on the display and at the analog output, keeping the two volumes independent and skipping fixed LO. USB attenuation without a local change is insufficient. The environment is native macOS, without an ESP32 or logic analyzer. Each new flash requires specific authorization.

## Current status

The previous absolute candidate was tested on the device: the user confirmed
a local volume change on the display in **LO SE** and, after the correction,
in **PO**. With the Mac curve, the HID volume command changed the PO display to 6.
The latest firmware `M79-HID-ONLY-EXACT-VOLUME-OFFLINE-UNVERIFIED.hex`
was sent with ACKs `02 01`/`02 02`, without readback; restart and testing
are pending. In the previous image, selection, toggle and steps were exercised
and checked by reading state. The user tested the volume in PO audio;
the user considers the analog effect in LO SE likely, but it was not
tested. Mute is outside the current scope.
The accounts and figures from older tests below
are part of the history and do not supersede this status.

## Artifact analyzed

- [Official FiiO M79 package](https://forum.fiio.com/note/showNoteContent.do?id=202507021516543962607), saved as `K11 R2R M79 Firmware.zip`, SHA-256 `9b015a34d3efccdc1d46d493f7acb6d05f3233cd56463a3ae473acc8dd16f3fe`.
- Member `k11R2R_app1_m79.hex`, SHA-256 `ee72f45a9afa37c126722acbb3248e3be5ca83f2b1e27af29b040db03c973c2e`. This is the GD32 application, not a bootloader backup.
- Derived image `k11R2R_app1_m79.bin`, SHA-256 `9e57219906df6cc5008d376dfa3c4119322495efbe901e059db711cf5e300e5b`. In REA: `format: "raw-binary"`, `architecture: "arm"`, `architecture_variant: "armv7e-m"`, `base_address: "0x08008000"`, `provider_id: "ghidra"`. Reset code at `0x080081E0`.

## Evidence obtained so far

| Path | Result |
| --- | --- |
| UAC 2.0 at `2972:0099` | Per-channel volume; CoreAudio exposes a writable virtual master. On the original firmware, it lowered the sound without changing local volume. Diagnostics later confirmed UAC messages in the GD32 parser. |
| HID in normal mode | Output ID `1`, payload `20 FF`, was accepted by macOS, but no I²C reception was detected in the diagnostic test with a positive control. This does not rule out other HID reports. |
| I²C on M79 | Receiver `0x08017C68`; parser `0x0801302C`; `0x20` and `0x21` update the PC volume state, `0x22` handles mute. I²C1 configured at 100 kHz, 7-bit address `0x6B`. |
| Knob on M79 | `0x0C` decreases and `0x0D` increases. The task reads the queue whose handle is at `0x20000390` and calls `0x08009DB0`; `0x08014974` composes the display. These are internal events, not verified USB commands. |
| [UniDesk](https://github.com/ivomachado/unidesk/blob/main/firmware/main/fiio_control.cpp) | The ESP32 simulated the quadrature encoder. It is the reference for the expected effect on the device. |

## Investigation of the SA9312L HID and EEPROM

- The Q11 updater's read protocol, analyzed offline, uses a fixed I²C address
  `0xA0`. A read on the K11 through the normal HID `2972:0099` returned
  a valid response beginning with `WTC`. 32 KiB were read twice, without
  write or erase commands: `sa9312-k11-eeprom-read1.bin` and
  `sa9312-k11-eeprom-read2.bin` are identical, SHA-256
  `71c0fd882d40cafd5435a0c08438bd420f09264c81c37fb82660c799dacb4605`.
  This does not establish the physical capacity of the EEPROM or prove that
  a read at another I²C address is safe.
- Further investigation, read-only on the same target `0xA0`: two complete
  reads of `0x8000..0xffff` and a new read of `0x0000..0x7fff` are
  identical, byte for byte, to the two previous reads; all have 32,768
  bytes and the SHA-256 above. The 16 KiB halves of the lower dump differ.
  `sa9312-k11-eeprom-address-space-64k.bin` concatenates one lower read and
  one upper read, SHA-256
  `0e13912ffab448508280fc567c801ecb5416771b84f34504af54b2d7a60ccb05`.
  The upper files are `sa9312-k11-eeprom-upper-read1.bin` and
  `sa9312-k11-eeprom-upper-read2.bin`; the additional lower read is
  `sa9312-k11-eeprom-lower-current.bin`.
  The observed mirroring is consistent with address truncation or
  mirroring in the device, but does not identify where it occurs or demonstrate
  physical capacity, content beyond the addressed space, or restoration.
  Random reads use I²C pointer-positioning traffic,
  not data write or erase commands.
- Subsequently, the user reported a freeze they believe occurred
  during an EEPROM read; the device worked again after
  being turned off and on. The cause and exact operation were not confirmed.
  Suspend further reads and writes until the freeze is investigated.
- Later clarification from the user: the freeze apparently occurred
  on its own, the buttons stopped responding, but audio continued working.
  There is insufficient evidence to relate the time of the freeze to a
  specific command or prove that it occurred during a read.
- During the investigation with the device frozen, macOS still listed the K11 as
  the default USB output and the `FiioController` process was open. The
  controller's local source code schedules a state query every two seconds
  while the output is active; each action creates a new transport, whose preflight
  reads eight bytes from the EEPROM at `0xA0`, followed by a GD32 state read
  at `0xD6`. After a failure the code stops automatic queries. Therefore,
  the absence of read traffic cannot be assumed while the app is
  open. The installed version had a different hash from the executable in
  `.build/release`, and its behavior was not verified by capture;
  nor is there evidence of which operation, if any, caused the freeze.
  The user closed the app before a reference test without queries.
  The installed executable's symbols include `Model.refresh`,
  `FiioHID.prepare`, `FiioProtocol.preflight` and `FiioProtocol.readState`;
  the presence of symbols, by itself, does not demonstrate the frequency, the bytes
  sent or the execution of those routines during the incident.
- The user subsequently reported that, with the app closed, the device did not freeze
  during the observed period; the duration was not recorded. This is a useful reference,
  but not proof of stability or that the app caused the freeze.
  The offline tests `test_gd32_i2c_error_irq`,
  `test_gd32_i2c_nack_experiment` and `test_m79_hid_only_volume` passed:
  155 tests counted, including inherited/repeated scenarios. They do not
  simulate physical timing or all possible orders of interrupts.
- Defect proven offline in the HID-only variant's guard: if the transmit
  pointer is null and 16 transmitter interrupts occur without
  progress in the modeled scenario, the guard disables `BUFIE`; a
  subsequently injected STOP interrupt does not re-enable it. The test
  `test_hid_only_guard_latch.py` characterizes this in the image generated with the
  same options as the variant, without simulating actual interrupt delivery.
  It is not known whether the pointer became null on the device, whether the guard fired, or
  whether this defect explains the buttons freezing. Simply removing the
  guard could bring back the original interrupt storm;
  no physical fix or new image has been validated.
- With the app closed, the `--state-only` option was added to the helper, which
  sends a single state read to the GD32 without the EEPROM preflight, without
  automatic repetition. One call returned a valid frame
  `4B 31 01 1C 2D 18 02 50`: PO, PO volume 45, LO SE 24, input 2. The
  result confirms only that response; button functionality after
  the call was confirmed by the user. A subsequent sequence of ten
  isolated GD32 reads, separated by two seconds and without EEPROM
  preflight, returned ten identical valid frames; button functionality after
  this sequence and prolonged stability still await confirmation. The helper
  checks the descriptor but does not verify which image is installed.
- At the user's request, `exercise_fiiocontroller_pattern.py` ran 20
  cycles in PO alternating 46 and 45. Each cycle used an EEPROM read
  preflight before the volume command and before the GD32 read, waited
  150 ms between command and query and about two seconds between cycles.
  All responses and read volumes were as expected; it ended at 46.
  The sequence approximates the FiioController source code, but does not necessarily
  reproduce the installed binary or its scheduling. Button functionality
  after this test was confirmed by the user.
- Subsequently, `exercise_fiiocontroller_poll.py` made 120 queries with
  EEPROM preflight and GD32 read, approximately every two seconds
  (about four minutes), without volume commands. All returned PO 38;
  this result does not demonstrate that the display and buttons remained active,
  nor does it perfectly reproduce the execution of the installed app.
- The user confirmed that the buttons remained functional after the 120
  queries and opened FiioController. Later they requested a volume
  change: the EEPROM preflight timed out (sequence `0x71`), so the
  helper did not send the volume command. At the user's request the application
  was closed and the process was no longer present; a new single attempt
  had the same preflight timeout, again without sending the volume
  command. This does not distinguish a frozen device state from a failure
  in the HID/I²C path; there is no contemporaneous physical confirmation.
  The user later confirmed that the buttons were frozen and
  restarted the device. At their request, FiioController itself was opened
  again, without running concurrent helpers, to observe reproduction.
  The user reported another button freeze with the app open; no
  helper queries were executed in parallel during this observation. The app was
  opened at 16:39:19 and had been running for approximately 3h53 when
  a two-second sample was collected; this does not indicate when the failure occurred
  or how long the Mac/device had been active. macOS still enumerated
  USB audio as the default output. The process sample did not show an active HID
  query at that moment; it is only a sample, not a history. The logs show
  a display wake notification before the inspection, without establishing
  a causal relationship. The app was then closed without restarting the K11; no further
  query was sent after it was closed.
- On 23/12, with the app closed and at the user's request, a series of
  queries was started approximately every 2 s, with volume/output commands at
  least 30 s apart. A first run ended after 60 readings
  due to the process's 120 s timeout, with no error observed; the output was
  LO SE. In the next run, after 86 complete readings and five
  validated actions, the next query received a `WTC` response to the EEPROM
  preflight `0xA0`, but the GD32 state read `0xD6`, sequence `0x72`, timed out.
  The process ended without retrying or sending restoration commands.
  Last valid state: LO SE, PO 43, LO SE 39. This is not confirmation that
  the physical controls had locked up; the preceding EEPROM response proves
  only that preflight, not the subsequent state of the bridge or bus.
  The user subsequently confirmed that the buttons were locked up. The physical
  display and audio at that moment were not recorded. The failure occurred with
  FiioController closed; therefore the app is not necessary to reproduce it.
  In an additional offline test (`test_hid_only_delayed_nack.py`), an AERR delivered
  to the error IRQ after more than ten transmitter load events follows
  the original fatal path, even though the experimental read had eight bytes.
  These events were injected manually; there is no capture showing that this
  order can occur or occurred on the device, and the previously observed fatal
  path displayed `E 23`. Do not confuse this hypothesis with a diagnosis of the failure.
  Another offline test (`test_hid_only_irq_order.py`) injects AERR handled in the
  event IRQ, STOP and then an empty error IRQ: the variant forwards
  the latter to the fatal handler, since the marker has already been cleared by STOP.
  It has not been demonstrated that the NVIC delivers this order on the device; the test
  identifies a gap in the state machine, not the proven cause.
  Analysis of the original initialization at `0x08016d84` shows calls to the
  NVIC configuration routine for IRQ 33 with arguments `(33,1,0)` and
  IRQ 34 with `(34,2,0)`. The exact interpretation of priority/preemption at
  the time of the failure depends on the grouping and on later changes that have not
  been verified. In the model, 32 additional TBE events during transmission
  cause the counter to exceed ten without triggering the guard designed for
  idle mode; the test passes, but does not prove that the physical peripheral can
  generate such a sequence or that an interrupt storm exists on the K11.
  Static evidence: `rea-i2c-irq-priority-evidence.json`.
  Further review of the original initialization `0x080110a0` shows a call
  to configure AIRCR to `0x300` before I²C1 initialization; for that
  grouping, the NVIC routine generates priorities `0x10` for IRQ 33 (events)
  and `0x20` for IRQ 34 (error). This gives the event IRQ precedence, if
  that configuration remains in effect; it is not evidence of reentry or
  of the flags at the time of the lockup. The reference search is subject to
  gaps in Ghidra. Evidence: `rea-nvic-startup-evidence.json`.
  In the modeled ideal path of 500 reads, AERR in the event IRQ followed
  by STOP returns the four driver state bytes to the same value on each
  cycle. This does not rule out accumulation in other resources, other sequences,
  actual peripheral behavior, or corruption elsewhere.
- **Pending STOP starvation hypothesis:** when running the
  HID-only image in Unicorn, after arming and transmitting the state, twenty
  artificial entries into the event IRQ with `STOP` and without `AERR` do not execute the
  STOP clearing sequence; address remains 1, transmitter mode 0,
  marker `0xa6`, and interrupts enabled. An additional model injects one hundred
  identical entries and then supplies `AERR|STOP` to the event IRQ; in that case
  it handles AERR itself and returns to the idle state. Thus, the higher
  priority of the event IRQ **does not demonstrate permanent starvation**: it is enough for
  AERR to become visible for that path to handle it. The hypothesis would depend
  on STOP remaining pending without visible AERR or on another condition not yet
  demonstrated. STOP alone has not been observed to occur or remain
  pending after an actual read.
  Important counterexample: in the same model, when `STOP|AERR|TBE` appear
  together in the event IRQ, the handler clears STOP and returns to the idle state.
  The [GD32F30x manual rev. 3.5](https://download.gigadevice.com/User_Manual/GD32F30x_User_Manual_Rev3.5.pdf),
  §§18.3.7 and 18.4, describes AERR at transmission completion, STPDET in
  slave mode and the STOP clearing sequence. The transmission diagram does not
  establish the fine-grained ordering of the flags observed by this device's CPU. Therefore,
  this is an offline-tested hypothesis, not the established cause.
  The fatal path calls `0x0800f814` to display the text, but that function
  does not draw if `0x200003f0` is already nonzero. In the fatal handler,
  that same flag is set after the display attempt. Therefore, a
  display showing normal volume does not absolutely rule out the fatal path; the flag
  was not observed during the incident and there is no evidence that it was active.
  Evidence: `rea-fatal-display-evidence.json`.
- **Offline candidate for an already pending error IRQ:** the variant
  `M79-HID-ONLY-LATE-IRQ-OFFLINE-UNVERIFIED.hex` modifies only the
  status path in the HID-only image. When the event IRQ handles `AERR|STOP` and the
  IRQ 34 pending bit in `NVIC_ISPR1` (`0xE000E204`, bit 2) is already
  active, it leaves the marker `0xa8`; a subsequent error IRQ with `STAT0` showing
  no error consumes this marker and returns once. If any
  error is present, or there is a pending IRQ without the marker, it follows the original fatal handler.
  File of 194,172 bytes at `0x08008000`–`0x0803767B`; HEX SHA-256
  `243c4b547e103d850112f25dc9886b85098e3570a897ba64a02b36a643a9eefd`,
  binary `db94c39396d192dd102b6cd4126d18d38368cd7e139980b30e999575aee5866f`.
  Generation tests: 86 core tests and 55 from the suite including new scenarios,
  all passed; `test_original_hid_only_binary_is_unchanged` confirms that
  the previously sent image still has hash `c4d9e854…`.
  `test_hid_only_late_irq_experiment.py` now permits simulated `NVIC_ISPR1`
  and covers an empty pending error, no pending IRQ, BERR,
  recovery of the next read, and volume/control regressions.
  **Limits:** the pending bit and registers are injected; this is not
  a model of NVIC, timing, or physical I²C. The hypothesis has not yet been
  observed on the device. The defect in the guard that disables `BUFIE` remains in the
  image and is not fixed by this delta.
  **Flashing:** after explicit authorization for this image, the binary was
  decoded from the HEX (matching the binary SHA-256 above) and flashed using `fiio-iap.swift`, whose
  whitelist was adjusted for 194,172 bytes and hash `db94c393…`. The bootloader
  `28e9:028b` confirmed minimum address `0x08008000`, reports 64/17 and 95
  pages; erase returned `02 01` and complete upload `02 02`, without independent
  readback. The subsequent physical tests are recorded below.
  **First physical test after flashing:** after restart, with FiioController
  closed, the read-only series completed 1,180 valid queries at PO 30,
  approximately 2 s between queries, and stopped on the 1,181st with
  `invalid-status-frame`: there was a response with sequence `0x72` and eight bytes, but
  the contents did not pass signature/checksum/range validation. The helper
  did not print the invalid bytes in that mode; it now includes the frame in the
  error message, and the test stopped on the 874th with the eight bytes
  `57 57 57 57 57 57 57 57`. The value `0x57` matches the character `W` in the
  EEPROM `WTC` header, but it has not been established whether the bytes came from
  the previous read's buffer or from another state. The user confirmed that the
  buttons were still responding after this second stop.
  **Subsequent long run:** with the app closed, a new series of reads at
  ~2 s ran from 20:57:44 to 23:11:20 (2h13m36s), completing 3,999 valid reads
  without timeout or malformed frame; it was terminated by the user with
  SIGTERM. The reported state varied during the test (PO 33/35/32/34/35,
  then LO SE 20), consistent with external changes, not with commands from the
  script. The script does not detect physical lockup if HID responses
  continue to arrive; physical confirmation was provided by the user at
  intermediate points. This result is encouraging evidence for the delayed
  IRQ hypothesis, but does not prove future absence of the problem or replace a
  complete characterization of the physical I²C peripheral.
- After restart and with FiioController closed, a read-only test
  was run every two seconds, without volume/output commands: 70 complete
  queries returned LO SE 36; the 71st timed out at the GD32, sequence `0x72`.
  The EEPROM preflight `0x71` succeeded in that same query, according to the
  helper's flow, although `--active-only` mode does not print the raw frame.
  The test ended without a retry. This shows that remote volume or
  output commands are not necessary to reproduce the timeout; it does not rule out
  physical actions or other internal activity and still requires confirmation of the state
  of the buttons.
- A later limited test completed 70 reads; the user confirmed
  the buttons were functional. In the next continuous sequence, 304 reads passed
  and the 305th timed out at the GD32 after a successful EEPROM preflight. The script did not
  send volume or output commands, but the reported volume changed during
  the test (38 → 32 → 27 → 24 → 25); the source of the changes is unknown.
  Therefore this run cannot be classified as having no physical or
  external volume changes, and the state of the buttons after the failure remains pending.
  After the second timeout, with no new HID reports, macOS still listed
  the K11 as the default USB audio device at 48 kHz and the USB registry as
  active; this does not prove audible playback or button functionality.
  The app log records a screen sleep notification at 16:13:51
  and its end at 16:22:27, but does not record the transactions or the
  time of the failure; causality cannot be inferred.
- Offline reanalysis of the original handler `0x08016FD4` was exported to
  `rea-i2c-handler-evidence.json`. In transmitter mode it advances the
  transmission index on buffer events and resets it when handling AERR; this does not
  record which flags occurred during the physical lockup.
- Public Fosi DS2 notes report a 32 KiB EEPROM and addressing
  wrapping at `0x8000` on that product, and recommend physical access for
  independent recovery; this does not identify the K11 component or
  prove that this procedure works on it. No K11 recovery has been
  demonstrated and no programming command was sent.
- `sa9312-eeprom-probe.swift` and `sa9312-eeprom-read.swift` reproduce the
  reads restricted to `0xA0`; the reader ignores unsolicited reports with
  sequence zero and checks sequence and size. The analysis image
  `sa9312-k11-code-offset5.bin`, without the first five bytes of the wrapper,
  has SHA-256 `42e0fc7403d9d62bea8ea2c75a0c4e81b95ce82fa28e5ce259d50dd429a5fa5e`.
  It is not an image authorized for flashing.
- **Unsolicited HID event (initial analysis):** the HID descriptor exposes an
  interrupt input endpoint `0x81` (32 bytes, 4 ms interval);
  host commands arrive via `SET_REPORT` on the control endpoint. In the 8051 binary, the
  `0x11`/`0x12` handlers copy the request to `D140`–`D155`, trigger
  I²C to the GD32, and the main loop (`0x25DC` onward) only prepares the
  response buffer/`D107`–`D108` when a pending operation finishes, packing the
  sequence and request size. I did not identify a spontaneous path for the
  bridge to read the GD32 or queue an input report without a host request;
  the search is not proof of absence. Since the GD32 is an I²C slave and does not speak USB
  directly, an unsolicited event would require an SA9312 mechanism
  (GD32 IRQ/GPIO or periodic polling) absent or undocumented in
  what was analyzed, or altering the bridge EEPROM, without proven restoration.
  On the Mac side, the input reports callback already exists; the limitation lies in the
  bridge and the GD32. Therefore, it is possible in principle in HID, but not demonstrated
  in this firmware; polling remains necessary.
- In the 8051 analysis of this image, the code configures I²C transactions for
  `0xD6`, consistent with the 7-bit GD32 address `0x6B`. This does not prove
  that the host can choose this address or read the local state.
- To explore the interrupt at `0x0036`, a temporary copy had only
  the reset vector redirected to that position; SHA-256
  `8d7fb5ad78e4d80a4d43a58db03c14bf278ce7c45c38ca013cec56054dd9effa`.
  The modified copy is for analysis only.
- **HID dispatch found offline:** at `0x07f4`–`0x0821`, selector `0x12`
  copies the next five bytes, without an explicit comparison with `0xA0`, to
  registers `D140`–`D144`, starts the operation with `D155=0x80` and marks
  a read pending. The main loop at `0x1057` waits for `D155` to clear and
  copies bytes from `D145` to the HID response, with sequence and size. This
  explains the observed EEPROM read; the exact semantics of the controller and
  operations on other targets have not yet been physically verified.
- Selector `0x11`, at `0x079c`–`0x07f1`, copies the same five fields,
  feeds `D145` with the following bytes and starts the operation. There is a
  comparison of the target byte with the value in code `0x1135` (`0xFF`), not
  a comparison with `0xA0`; do not infer that any combination is
  safe. The firmware itself uses `D140=0x98`, `D141=0xD6`, `D142=0x20`
  and `D144=1` to write a value associated with UAC volume to the GD32. This
  suggests an HID write command for the GD32, but the complete path through the
  host and the effect on the installed variant require physical observation;
  I²C concurrency has not been demonstrated either.
- With headphones and amplifier disconnected, the fixed report
  `01 72 11 98 D6 20 00 01 30 00 00 00 00 00 00 00` was sent exactly once via
  `sa9312-gd32-volume-probe.swift`. Before it, the EEPROM read positive
  control `0xA0` returned `WTC` and sequence `0x71`.
  The test was accepted by IOHID and returned sequence `0x72`, size zero.
  This confirms a protocol response, **not** an I²C ACK, execution on the GD32,
  a display change or an analog effect. The initial prediction of level 6 for
  `0x30` was wrong: the GD32 parser first negates the byte modulo 256 and limits
  the result. Thus `0x30` results in limited attenuation, and the absolute hook
  limits it again to 63, predicting level 0. For attenuation 48, the byte is `0xD0`
  (−48 in two's complement), whose prediction with the curve is level 6.
  The user later reported that the display did not change and the output was set to PO;
  the display level was 0. On subsequently raising the volume via the Mac, the user confirmed
  that the display reacted, as a positive control for the UAC path. A second
  identical attempt was sent after this control, with another HID response
  sequence `0x72`/size zero; the user confirmed that the display returned to 0.
  This supports the HID→I²C→GD32→display path, although the analog effect was not
  measured. A third attempt used `0xD0`, with valid EEPROM control and
  HID response; the user confirmed that the PO display changed to **6**,
  the predicted value. The script is now limited to this new fixed value, without
  an arbitrary parameter. HID control did not change the Mac's UAC control
  by means of a script call; the slider's visual independence and the
  analog effect remain without specific confirmation.
  An HID response does not demonstrate that an I²C transaction took place.
- The GD32 driver `0x08016fd4` has transmission and reception modes;
  reception delivers bytes to callback `0x08017c68`. An EEPROM read
  may include an address write phase, so replacing `0xA0` with
  `0xD6` is not proven to be a harmless read of local state.
  Nor is there evidence that the transmit buffer exposes that state.
- Tracing the original initialization `0x080110a0` → `0x08017e34` →
  `0x08016ec0`, the buffer passed for I²C transmission is `0x2000063c`, not the
  interface state `0x20000398`. The IRQ routine `0x08016fd4` sends bytes
  from this buffer; a search for the literal address in the original image
  found its reference in initialization. This does not rule out indirect access
  or access via other addresses, nor does it demonstrate that it contains volume or output.
  The EEPROM read described in the datasheet involves a *dummy write*, so
  the GD32 read test still requires characterization of the operation.
- Further driver investigation: the flag values used by
  `0x08016fd4` correspond to address recognized, receive buffer not empty (RBNE),
  transmit buffer empty (TBE), STOP and ACK error (AERR). In the
  Unicorn model in `test_gd32_i2c_repeated_start.py`, an **assumed** sequence
  of a write with two bytes, repeated START, read and NACK sent the bytes from the
  transmit buffer, but left the receive counter with the two bytes
  pending; a subsequent write with STOP included them before the new command.
  A normal STOP reset the counter. Both tests passed, but the flags
  were injected manually, callbacks were disabled, and the I²C/SA9312L peripheral
  was not emulated: we do not know whether the real sequence is this one.
  This is a reason not to simply replace `0xA0` with `0xD6` in the EEPROM
  read and treat the operation as harmless.
- New scenarios with the same model: a simulated direct read
  (address recognized and TBE, without a prior write) did not enter
  transmission mode; the address counter remained at 1. Four simulated reads,
  each with two write bytes, left eight bytes pending:
  afterward, the command `20 D0` was beyond the nine bytes that `0x08017c68` copies.
  A fifth test cleared the counter manually before the second address and
  kept the following command intact in the model. This is a mitigation
  hypothesis, not a patch: a read still needs to be reliably identified and
  the right timing on the peripheral determined. The five tests in this file
  passed, but depend on the flags and order
  supplied by the test: they do not demonstrate that the device actually exhibits
  these sequences. If they occur, using repeated reads without correcting the
  counter can cause subsequent messages to be lost.
- **Offline readback prototype:** `m79-readback-prototype.s` wraps the
  call to the I²C driver at `0x0800D894`. If, after the original handling, the
  driver is at the second address, transmitting, with no byte transmitted,
  and there are exactly two received bytes `C3 3C`, it discards only
  those bytes and prepares an eight-byte snapshot in the existing TX buffer:
  `4B 31 01 flags_saida volume_PO volume_LO entrada XOR`. The XOR covers the
  preceding seven bytes. The hypothesis is to request the read via HID selector
  `12`, operation `E4`, target `D6`, address `C3 3C` and eight bytes; it is not known
  whether the bridge will generate on the device the sequence of flags used by the test.
  The intervention point is in an interrupt, so timing, concurrency,
  clock stretching and failures can affect normal communication.
- `test_m79_readback_prototype.py` ran 11 read/driver scenarios and
  14 control regression scenarios with injected I²C flags; all passed.
  The model includes cases of the final byte and second address in the same IRQ,
  repeated reads, state changes and a subsequent normal write. External
  callbacks and SA9312L hardware are not emulated. The experimental decoder
  `k11_readback_model.py` passed three tests with synthetic reports,
  including sequence, signature, version, limits and XOR.
- Candidate subsequently authorized and sent:
  `M79-READBACK-PROTOTYPE-OFFLINE-UNVERIFIED.hex`, SHA-256 HEX
  `4b6af19d06bff8beaa988c1f355477fe9318e1429866f43aac5a9dd8704b1965`,
  binary `df3a70db7585645791ea5582cbc860c45d48e31bc5e56009112c86d86235d973`,
  193,684 bytes at `0x08008000`–`0x08037493`, 95 pages. Intel HEX
  round-trip, 86 previous tests and the 25 prototype tests passed offline.
  `sa9312-readback-probe.swift` was only checked by the compiler; it performs
  at most one attempted read and does not confirm the installed image.
  Physical readback remains unproven. After authorization, bootloader
  `28e9:028b` confirmed base `0x08008000`; the hashes, range and 95 pages
  were checked. The erase returned ACK `02 01` and sending the 193,684
  bytes returned ACK `02 02`, without readback. Restart and test pending.
- After the user reported a restart, the EEPROM control returned a valid
  `WTC`/sequence `71` response. The sole GD32 read attempt
  `01 72 12 E4 D6 C3 3C 08 00 00 00 00 00 00 00 00` timed out after three
  seconds without a corresponding report. There was no retry. The K11 remained
  enumerated and active in IORegistry after the timeout; this does not establish that the
  I²C bus or the GD32 interface are functional. If any transaction occurred,
  what happened on the bus and the contents read are unknown.
  The user then reported that the device was **frozen** and confirmed
  that it worked again after switching it off and on. Do not repeat the read without
  understanding the cause and planning a safe test.
- **Offline investigation of the hang:** at `0x08016FD4`, the original driver
  only switches from idle mode (`2`) to transmitter mode (`0`) upon observing the second
  address (`counter == 2`) and `TBE`. If a read starts while
  the mode is `2`, with only one address acknowledged, the code does not feed
  the data register. In the model of the installed firmware, 100 simulated
  TBE interrupts in this condition produced neither a byte nor progress. A STOP
  between the address write and the read also left the same state
  in the model. A TBE arriving *after* the second address, in turn,
  worked in the simulated repeated START scenario.
- This identifies **one possible mechanism**, not the proven cause:
  we did not observe whether the `E4` operation performed a direct read, repeated START or
  an intermediate STOP, nor the driver's actual initial state. In another
  simulated test, starting in transmitter mode (`0`), a direct read
  transmitted old bytes from the buffer instead of hanging; therefore, the result
  also depends on the previous state. The GD32 may hold SCL low while waiting for
  data and/or remain in interrupts, but we did not measure clock stretching or
  priorities during the hang. The flag query/clear functions
  and interrupt arrivals were replaced by stubs in the
  tests; the actual assembly at `0x080174D8` was checked and reads STAT0/STAT1 when
  clearing ADDSEND, something the pseudocode omits.
- `test_m79_readback_prototype.py` now covers 15 driver scenarios,
  including the alternatives above; they passed offline. There was no new read
  on the device. Before another physical test, a diagnostic plan
  with timing/recovery control and a new image
  specifically authorized are necessary, should it be decided to modify the interrupt.
- **Offline continuation:** `test_gd32_i2c_mmio.py` also executes the actual
  flag read/clear helpers instead of replacing them with stubs. With
  registers and interrupts still supplied manually, three scenarios
  passed: direct read without progress, intermediate STOP without progress, and
  repeated START with snapshot. There is no emulation of register side effects,
  automatic interrupt generation, timing, or I²C lines.
- The separate experiment `m79-readback-direction-experiment.s` intercepts
  ADDSEND clearing at `0x08016FF8`, reproduces the STAT0/STAT1 reads and
  examines the TRS direction bit. When the simulated scenario is a direct
  read, it prepares the snapshot before the driver transmits, instead of
  waiting for a second addressing. `test_gd32_i2c_direction_experiment.py`
  passed nine offline tests, including direct read, delayed TBE,
  missing pointer, normal write, STOP followed by read, repeated START
  and two reads with different state. With the three previous MMIO
  tests, there are twelve scenarios.
  Register values remain injected: this does not reproduce
  physical operation or identify what caused the hang.
- This hypothesis, at that stage, **was not ready for the device**: it modifies a
  shared interrupt path, changes its timing and would respond with
  state to any corresponding direct read, not just the
  experimental request. There is no proven watchdog/recovery nor knowledge of the
  actual SA9312L sequence. No new command was sent to the device.
- **Later candidate with experimental safeguard:**
  `M79-READBACK-DIRECTION-GUARD-OFFLINE-UNVERIFIED.hex`, SHA-256 HEX
  `d1dccb7172f099e4d0aa2e6b2e78d416f32ecc638efd82f8c7af63013ca063b8`,
  binary `9195d6a89a57cf2f3164d55dff0fdb6b7cd8e1483ccdf04c8e531c44e4744ba9`,
  193,884 bytes at `0x08008000`–`0x0803755B`, 95 pages. It includes the
  TRS experiment and, in the specific case of 16 buffer interrupts
  without progress with transmit direction, disables BUFIE and records the
  event in RAM. This **does not guarantee recovery or prevent every hang**:
  it may leave I²C unavailable until restart, does not handle blocking without
  interrupts and depends on actual peripheral behavior.
- Generation of this image passed an Intel HEX round-trip and 86
  existing tests and 30 guard, direction, controls and decoder tests;
  registers and interrupts are still simulated.
  Subsequently the user authorized the image and one read: the
  `28e9:028b` bootloader confirmed base `0x08008000`, the hashes and 95 pages were
  checked, and erase and upload returned `02 01`/`02 02`. No readback.
  After the reported restart, the single authorized read returned
  sequence `72`, length `08` and frame
  `4B 31 01 1C 63 63 02 65`, with valid signature and XOR. The proposed
  interpretation is PO active, PO 99, LO SE 99 and input 2. The user reported that
  the display literally shows `E 23` and that the device was **hung**.
  The response does not prove reliable reading or success of the safeguard.
- Later, the user clarified that the volume was indeed at **99** and reported
  that the device recovered after being powered back on. Thus, the value 99 in the frame is
  consistent with the volume observed at that moment; changes in volume and output
  still need to be tested. The post-read hang remains real and
  without an established cause; do not infer that the safeguard worked.
- **Identification of `E 23`:** IRQ 34 vector points to `0x0800D804`, the
  `I2C1_ER_IRQHandler` handler. It disables I²C1 interrupts and the
  peripheral, calls fatal handling with prefix `E ` and the name
  `I2C1_ER_IRQHandler`; routine `0x0800E31C` maps this name to `23`,
  displays `E 23` and enters the fatal path. The test
  `test_gd32_i2c_error_irq.py` executes the actual vector and formatter in Unicorn
  and confirmed the effects with injected flags; it did not observe the device's
  actual flag. This explains the code and why the original handling hangs,
  but does not prove which I²C flag caused the physical interrupt.
- A strong hypothesis is `AERR` at the end of transmission: the
  [GD32F30x manual, section 18.3.7](https://www.gd32mcu.com/data/documents/userManual/GD32F30x_User_Manual_Rev3.0.pdf)
  describes how the master's normal NACK on the last byte of a read generates
  this flag on the slave. The original implementation also checks for `AERR` in the
  event handler, but the separate error vector leads to the fatal routine.
  The previous test injected `AERR` directly into the event handler and did not
  model the separate error interrupt — an important gap.
  `AERR` is a hypothesis, not a measurement; other error flags remain possible.
- **Offline selective-handling candidate:**
  `M79-READBACK-NACK-OFFLINE-UNVERIFIED.hex`, SHA-256 HEX
  `b783f01a81223b06b68b311464f512a0c479dbcdab39aadf43652d8f4f0a045a`,
  binary `94bb417c1ede2eaafa7cd70158cca8c5fe07ac5e436f09b35cebbb02e7ab0f9a`,
  194,096 bytes at `0x08008000`–`0x0803762F`, 95 pages. Redirects only
  the `I2C1_ER` vector; the original handler remains intact. Initialization
  at `0x08019012`–`0x08019018` configures VTOR to `0x08008000`, where
  the modified vector resides. For isolated `AERR` during a marked snapshot transmission
  with a limited byte count, it clears the flag and restores the counters;
  it retains the original fatal handling for other flags or unexpected states.
  There is specific handling for a simultaneous or subsequent STOP and a pending
  empty error IRQ. We do not know whether the physical flag was actually AERR.
- The 86 existing tests and 40 original vector,
  NACK, STOP, other faults, controls, direction and decoder tests passed offline. The simulation
  injects registers and only partially models `write-zero-to-clear`; it does not
  model NVIC arbitration, timing, I²C lines or USB hardware. The image
  was generated and passed an Intel HEX round-trip. After authorization, the
  `28e9:028b` bootloader confirmed base `0x08008000`; hashes and 95 pages checked,
  erase ACK `02 01` and upload of 194,096 bytes ACK `02 02`. No readback.
  After the reported restart, one attempt returned
  `4B 31 01 1C 63 63 02 65` with valid sequence and checksum: interpretation
  PO active, PO 99, LO SE 99, input 2. The user reported that the knob
  continued responding. At their request, a second read returned
  `4B 31 01 1C 21 63 02 27`, interpreted as PO active, PO 33, LO SE 99,
  input 2. Then, at the user's request, a third read with
  only the active output displayed returned LO SE, volume 65. The option
  `--active-only` only filters the presentation on the Mac: the protocol still
  transports both volumes. The user then confirmed that it was
  working and requested another read, which returned LO SE, volume 40.
  `sa9312-readback-probe.swift` explicitly accepts only
  `--installed-readback-nack-candidate` to avoid accidentally repeating the
  experiment that hung; the tool does not detect the actual image.
- **Authorized physical exercise:** initial read LO SE 40; steps
  `40 → 41 → 40`; toggle to PO 33; steps `33 → 34 → 33`; another toggle
  to LO SE 40. Explicit selection of PO twice remained at PO 33;
  explicit selection of LO SE returned to LO SE 40. Then,
  `exercise_k11_controls.py --run-3-cycles` executed three cycles of
  explicit PO selection, step up/down, explicit LO SE selection,
  step up/down, with a read after each action. In all three iterations the
  results were PO `33 → 34 → 33` and LO SE `40 → 41 → 40`; it ended at
  LO SE 40. Across these exercises, 29 state reads and 27 commands
  were completed without timeout or retry. This verifies consistency between
  commands and reported state, not the analog effect or mute; the display was not
  independently observed at each step.
- The UAC volume observed on the Mac did not directly track the knob: local
  levels 18, 25 and 99 remained at −36 dB/18.4%; at 0,
  −37 dB/17% was observed, for a reason still unknown.

## Firmware changes and variants

All variants are built from the original M79, checking the binary's SHA-256
and the expected bytes before applying each modification. Hooks are added
starting at `0x08037190`, within the last 2 KiB page already occupied by the
original application. Addresses below refer to the GD32 application, not the
SA9312L USB firmware.

### macOS slider: USB bridge investigation

The USB descriptors are in the 8051 image obtained from the SA9312L EEPROM,
not in the GD32 application. In the analysis file `sa9312-k11-code-offset5.bin`,
the descriptor handler at `0x20AD` points to configurations `0x116C`
(UAC2) and `0x142E` (UAC1). These offsets are in the image without the
five-byte wrapper, not offsets in the raw EEPROM.

- The UAC2 Feature Unit at `0x11CD`, ID `0x0A`, advertises master/L/R
  controls `0x03 / 0x0C / 0x0C`: master mute and writable volume on
  L/R channels. UAC1 at `0x1477` advertises `0x01 / 0x02 / 0x02`, also
  with master mute and L/R volume. `inspect_sa9312_audio_descriptors.py`
  reproduces the offline inspection; three tests passed, including an altered
  image and an invalid descriptor.
- Removing the volume advertisements from these descriptors is a hypothesis
  for making macOS stop displaying the hardware control. It is not known
  whether macOS would create a virtual control or whether USB would re-enumerate
  and play correctly after the change.
- The SA9312L image in EEPROM would have to be changed to alter these
  descriptors; **this is not a GD32 flash**. The physical EEPROM capacity
  has not been established, and neither restoration nor independent recovery
  has been demonstrated. The two identical 32 KiB reads do not prove a full
  backup. No EEPROM was written and no modified SA9312L image was generated.

### GD32 candidate: HID only and exact volume

`M79-HID-ONLY-EXACT-VOLUME-OFFLINE-UNVERIFIED.hex` is a separate GD32
modification. It retains USB Audio for playback, output selection, toggle,
steps and readback, but makes UAC volume request processing only save the
original state, without generating a local volume event. With USB input
on PO/LO SE, UAC attenuation remains neutralized in the gain calculation.
Mute control remains on the original path and has not been validated.

The new `7F NN` frame uses `NN` directly as a decimal level from 0 to 99,
with the event associated with the output active when it is received. Values
above 99 are not levels; `A1`–`A5` remain separate commands. The queue
discards the event if the output changes before it is applied. As with the
previous absolute hook, the event is discarded in an incompatible menu/screen
or if the selected input is not USB. The change **does not remove** the macOS
slider: the bridge descriptor was not changed.

- HEX SHA-256 `35f591429a9a06cde6d45ead2fe1cdea23c8b46d623d6bc006a83bf261921666`;
  binary SHA-256 `c4d9e854e020f9651e701d33e510de603f3e04c150ecdd5203f8aa71f4cdc0dd`.
- 194,140 bytes, `0x08008000`–`0x0803765B`, 95 pages; Intel HEX round-trip
  confirmed. After authorization, bootloader `28e9:028b` confirmed base
  `0x08008000`, hashes and pages were checked, and erase and transfer returned
  ACKs `02 01` and `02 02`. No independent flash readback;
  restart and physical testing pending.
- 86 existing tests and 50 variant tests passed, including all 100 levels
  on each output and in both parsers, all values passing through the I²C
  callback in emulation, 121 UAC values without a local event, neutralized
  UAC gain, selection, steps and readback/NACK regressions. They do not
  reproduce USB, analog audio, real scheduling or simultaneous device use.
- The helper has the option `--installed-exact-volume-candidate set 0..99`,
  still **not tested on the device**; it cannot verify which image is actually
  installed. Every additional flash requires explicit authorization for the
  specific image.

### Historical implementation: output and volume

The transport is normal HID `2972:0099`, Output report ID `1`, 16 bytes
including the ID. Selector `0x11` on the SA9312L configures an I²C operation;
in this use, `0x98` is the observed write format and `0xD6` the shifted GD32
address (`0x6B` in 7-bit form). HID acknowledgment indicates only that the
bridge responded, not that the interface executed the request.

**Select an output:**

| Destination | Report, with sequence `0x72` |
| --- | --- |
| PO | `01 72 11 98 D6 7F 00 01 A1 00 00 00 00 00 00 00` |
| LO SE | `01 72 11 98 D6 7F 00 01 A2 00 00 00 00 00 00 00` |

The SA9312L forwards `7F A1` and `7F A2`, respectively. The two new GD32
parser hooks require a complete message of exactly two bytes and enqueue a
specific event for the interface. The handler selects the requested
destination, redraws and reproduces the signals used by double-click.
**This is not a toggle:** requesting the already active output does not change
the state, making repetition idempotent. The request is discarded if a menu
is open, the screen is not normal or the output state is unexpected; the HID
response does not confirm execution. `sa9312-select-output.swift` implements
both requests and the user confirmed both on the display, PO → LO SE → PO.

**Volume:** the same write format, with I²C bytes `20 VV`, feeds the existing
volume parser. `VV` is the signed UAC value in two's complement; for example,
`D0` represents −48 dB and produced local level 6 on PO in the test. The four
`on_pc_volume` hooks convert attenuation `a` to
`round(99 × ((63 − min(a,63))/63)²)` and enqueue an event encoding the
source output and absolute level. The interface task discards the event if
the output changes before it is consumed and changes only that output's
volume; the gain code avoids double USB attenuation on the intended outputs.
The knob remains independent. The local level change was confirmed on the
display; the analog effect and mute were not verified. There are 64 distinct
UAC values, not 100 levels accessible through this absolute path.

| Address(es) | Modification | Variants |
| --- | --- | --- |
| `0x0800A050`, `0x0800AED6`, `0x0800AF12` | Replaces the double-click and both OUT menu direction transitions to skip fixed LO. | Combined, diagnostics and absolute. The user confirmed only double-click in the combined variant. |
| `0x0800F8D0` | Hook that converts saved fixed LO to LO SE when loading configuration, preserving the existing flag. | Combined, diagnostics and absolute; offline coverage, without physical confirmation of migration. |
| `0x0801319C`, `0x080131E0`, `0x08013364`, `0x080133AE` | Replaces instructions in the branches receiving left/right volume with calls to the hooks. | Relative, absolute and traces; the I²C diagnostic uses its own counting hooks. |
| `0x08014520` | Intercepts delivery of the queued event to interface handler `0x08009DB0`. | Relative, absolute and their traces. |
| `0x0801FB00` | Intercepts loading PC attenuation parameters in the gain calculation, avoiding double attenuation for the outputs covered by the variant. | Relative: LO SE; absolute: PO and LO SE. Mute remains on the original path, not validated end to end. |
| `0x08017C78`, `0x080147EE`, `0x08036F00` | Instruments reception or display and reserves eight initialized bytes at `0x2000B410`–`0x2000B417`. | Diagnostics only; points used vary by version. The initial stack remains at `0x2000B410` and grows downward. |

`m79-lo-se-hooks.s` contains the common and relative hooks;
`m79-absolute-hooks.s`, the absolute logic; `m79-i2c-diagnostic.s` and
`m79-volume-trace.s`, the instrumentation. `test_m79_lo_se.py` builds these
variants according to the selected option; the original HEX files must not be edited.

| Image | Final range | HEX SHA-256 | Status |
| --- | --- | --- | --- |
| `M79-LO-SE-PO-ONLY-OFFLINE-UNVERIFIED.hex` | `0x0803725F` | `fd05fc6af281cdf5cd3c24f69f111050f1291d3236811e35663c1c09a5ea9983` | Flashed; user confirmed PO/LO SE toggling. |
| `M79-I2C-DIAGNOSTIC-OFFLINE-UNVERIFIED.hex` | `0x0803728F` | `9b8c641450fdbd7d1fea441a65c58864115ce96657761e7293746589dd5b1b5b` | Flashed; observed UAC on I²C. |
| `M79-VOLUME-TRACE-OFFLINE-UNVERIFIED.hex` | `0x0803733F` | `4c1c9c23feced6c517261c1ced5b75bcbf15f067005d04e7592710b8470a79b5` | Flashed; user confirmed display change in LO SE. |
| `M79-ABSOLUTE-PO-LO-OFFLINE-UNVERIFIED.hex` | `0x080372BB` | `4fa7cc0303ada12bd6171f026a20ef46b4d8201fe60c76d028c4d169613c8bbd` | Flashed and tested; LO SE works on the display, PO does not. |
| `M79-ABSOLUTE-TRACE-PO-LO-OFFLINE-UNVERIFIED.hex` | `0x080373A3` | `af59f893afaef77acbede4ecd2f8ab232551579226ad744f51a91e99308c2aa3` | Last sent at that point; restart and testing were pending. |

All start at `0x08008000`, span 95 pages of 2 KiB and were verified by an
Intel HEX round-trip during generation. All five were reproduced byte for
byte from the current sources during the documentation review. The status
column records reports and ACKs, not readback.

### Relative prototype

`m79-lo-se-hooks.s` intercepts the four writes to `0x20`/`0x21`, forwards
UAC volume changes to the knob queue in USB IN / LO SE, and neutralizes the
second attenuation in that mode's gain calculation. The consumer distinguishes
remote from physical events and discards remote events when a menu is open or
the input or output has changed. Mute logic remains in the original code.

`test_m79_lo_se.py` assembles the code with LLVM and tests the instructions
in Unicorn. With LLVM installed through Homebrew and `unicorn` installed in
a Python environment, run `python test_m79_lo_se.py -v`. The tests check the
binary identity, replaced bytes and event path through to the original code
that changes local volume from `60` to `59` and requests a display update.
The queue and physical display update are simulated. With
`--emit-candidate <new-file.hex>`, the script exports an Intel HEX after the tests
and confirms with `llvm-objcopy` that rereading the file recovers the same bytes.

`M79-LO-SE-OFFLINE-UNVERIFIED.hex` is the oldest experimental candidate,
which was not flashed. The hooks occupy `0x08037190`–`0x0803724B`, within
the last 2 KiB page already occupied by M79 (`0x08037000`–`0x080377FF`),
without requiring an additional page. The contents of this region were not
read from the device.

The volume variant without exclusive PO/LO SE was not flashed.

## PO / LO SE variant without fixed LO

`M79-LO-SE-PO-ONLY-OFFLINE-UNVERIFIED.hex` adds three transition changes to
the volume patch: double-click (`0x0800A050`) and both directions of the OUT
menu (`0x0800AED6`, `0x0800AF12`). The
[fire1ce project](https://github.com/fire1ce/fiio-k11-r2r-double-press-skips-fixed-line-output)
is a reference for the first change and leaves LO in the menu. The variant
also converts saved fixed LO to LO SE when loading configuration
(`0x0800F8D0`). The tests execute all three firmware paths offline and check
conversion of the saved state. See below for flashing and testing on the device.

## Protocol observed in the official Windows updater

Static analysis of `GD32_MCU_HID_IAP_Programmer.exe`, an x86 PE from the M79
ZIP, SHA-256 `a6d8a4c9478a7c7260f3f668266e75e720c26af51e7dfa434ef288d4c433e5cc`.
The flow at `0x00403F90` obtains the size and address of the HEX, calculates
the sectors covered and follows the sequence below. Transport functions
`0x0042E740` and `0x0042E790` call `WriteFile` and `ReadFile`.

| Normal step | Evidence in the executable |
| --- | --- |
| Query minimum application address | `0x0042EAB0`: sends Output ID `1`, command `05`, remainder zeroed. Reads Input ID `2`, followed by a four-byte little-endian address. Aborts if the image begins before it. |
| Prepare and erase | `0x0042EC60`: Output ID `1`, command `02`, LE32 address, **one-byte sector count**, LE32 size, zero padding. Waits for `02 01`. |
| Send the image | The `+4` slot of the tables at `0x005DDA1C`, `0x005DDA54` and `0x005DDA8C` points to `0x004164D0`. `0x0042EE20` sends `01 03` reports followed by data, without an address per block. Payload size is the OUT report size minus two (62 bytes with the observed descriptor). The executable sends the remainder block with zero padding. |
| Check completion | `0x0042EF00`: waits for `02 02`. This path checks status; it does not read the image back or compare hashes. |

The [USBD example published by GigaDevice](https://github.com/GigaDevice-GD32-MCU/GD32F30x_Firmware_Library/blob/main/Firmware/GD32F30x_usbd_library/class/device/iap/Source/usb_iap_core.c)
uses the same VID/PID and read-only `05` query, but **is not FiiO's
implementation**: in the example, `03` carries an address per block and `02`
places the length at another offset. For normal packets, the reference is the
executable supplied in the M79 ZIP. The statically derived sequence was
confirmed on the device by the statuses recorded below, without independent
flash verification or a recovery test from the Mac.

**Query validated on the device:** in `UPDATE` mode (`28e9:028b`), macOS
IOHID sent only `01 05` with zero padding (64 bytes) and received
`02 00 80 00 08` with zero padding (17 bytes). The returned address,
`0x08008000`, matches the base of the original M79 and the experimental HEX.
No erase, write or bootloader-exit commands were sent.

**First flash from the Mac:** after explicit authorization, `28e9:028b`
again confirmed `0x08008000`, responded `02 01` to erasure of the 95 pages
and `02 02` after transfer of 193,120 bytes from
`M79-LO-SE-PO-ONLY-OFFLINE-UNVERIFIED.hex`
(HEX SHA-256 `fd05fc6af281cdf5cd3c24f69f111050f1291d3236811e35663c1c09a5ea9983`).
After flashing, the device remained in `UPDATE` until manually restarted by
the user. The status does not verify the written bytes by independent readback.

**Test after restart:** the user confirmed that the selector toggles only
between PO and LO SE. In normal mode, the Mac confirmed that the same SA9312L
HID descriptor remains exposed. One UAC step reduced both channel values from
0 dB to −2 dB, but the user confirmed that the number on the display did not
decrease. The volume portion of the patch therefore did not work in this test.
At the time we did not know whether the GD32 received the message; later
diagnostic tests confirmed UAC reception.

## I²C diagnostic on the display

`M79-I2C-DIAGNOSTIC-OFFLINE-UNVERIFIED.hex` retains PO ↔ LO SE selection and
uses the original UAC volume behavior. The code in `m79-i2c-diagnostic.s`
instruments I²C reception before the queue and the four entries into the
`0x20`/`0x21` branches. The display shows `RRVHHHH`: `RR` is the decimal
counter of messages with data (modulo 100), `V` is the counter of entries into
the volume branch (modulo 10), and `HHHH` is the first two bytes of the most
recent message in hexadecimal (second byte `00` if absent). The display may
not show an intermediate message if another arrives before the update.

- Generate: `python test_m79_lo_se.py -v --emit-diagnostic <new-file.hex>`.
- Validated offline: 17 tests, Intel HEX round-trip and byte-for-byte reproduction.
  The image occupies `0x08008000`–`0x0803728F` (193,168 bytes, in the same 95 pages).
  SHA-256: `9b8c641450fdbd7d1fea441a65c58864115ce96657761e7293746589dd5b1b5b`.
  At that time, the physical LCD and USB/I²C communication had not yet been tested.
- Plan defined at the time: first confirm that `RR` changes with a sampling
  rate change while using USB input. Then, with the display stable, compare
  before and after one UAC step and HID Output ID `1` with `20 FF`,
  separately. A reproducible change in `RR` without a change in `V` points to
  reception without entry into the volume branch. If `RR` does not react,
  with a valid positive control, no reception was detected for that stimulus
  under the tested conditions.

## Flashing tool found

The user pointed to [kflasher](https://github.com/ishmaildev/kflasher); the code
was cloned into `kflasher/`, commit `fd8c5a33b8491a754a33557e35b5baec85fc3e33`.
The project documents and implements the IAP protocol for the K11 R2R via WebHID.
Its documentation reports a USB capture of the official updater, but that is
project evidence, not a capture we verified. The interface calls status `02 02`
verification, although it does not read the flash back; it also only starts
waiting for the final status after sending the last block, potentially
missing an early response. It was not used to flash this image.

The script used in the first flashing was not preserved in the project. Searches
of local history did not recover it; do not confuse the protocol documentation
with an executable copy of that tool.

### This project's local flasher

`fiio-flasher.html` and `fiio-flasher.js` are a custom WebHID implementation,
based on the official updater's protocol and kflasher. At the project root,
`python3 -m http.server 8765 --bind 127.0.0.1` serves the interface at
`http://127.0.0.1:8765/fiio-flasher.html` for Chrome or Edge. The user must
select the device and the HEX in the browser; the tool accepts only the
hash of the diagnostic mentioned above. The final status does not read back.
`node test_fiio_flasher.js` validates hash, parsing, vectors and frames offline.
The page was opened in the browser and WebHID appeared available, but the
implementation was not tested with the device or used to flash it.

### Native flashing of the diagnostic

At the user's request, `fiio-iap.swift` implements the native IOHID
transport; it compiles with `swiftc fiio-iap.swift -o fiio-iap`. The `--query` query
confirmed `28e9:028b`, 64/17 reports and minimum address `0x08008000`. After
authorization, `--flash` sent the binary image of 193,168 bytes (SHA-256
`4bd84536b839343b423e6ad5000a0dfeb733b6a1b734608a3d47502c05686484`):
the bootloader responded `02 01` to erasing the 95 pages and `02 02` after
transmission. There was no independent flash readback. The display test is described
below.

**On-device test:** after restarting, the user read `08421FE`. When changing the
sample rate, they read `11621FE`: reception advanced from 08 to 11 and the
volume counter from 4 to 6, a positive control for the instrumentation.
Then, the Mac sent once to the normal HID `2972:0099` Output ID `1`,
payload `20 FF` with padding; IOHID returned success and the user confirmed that
the display remained `11621FE`. This indicates no reception detected for
that specific stimulus, not the absence of all possible HID commands.
Initially, the user reported that changing the volume did not change the code;
the later test below observed a change.

**Isolated UAC step:** at maximum, the user observed `1802100`; after reducing one
step they observed `23221FE`. Thus, the I²C counter went from 18 to 23 and the
volume entry counter from 0 to 2 (modulo 10); the last pair was `21 FE`. This
shows that volume messages reach the parser in this test, but does not explain,
by itself, why the previous patch did not change the local volume.

**Offline investigation of the previous patch:** `test_m79_lo_se.py` now executes
the complete original knob handler (with simulated clock and drawing) after
remote dispatch. On the volume screen (`0x20000409 = 1`), event `0x8C`
reduces the level from 60 to 59; on screen `2`, the reduction occurs on the next call.
This does not reproduce the I²C flow, the real queue or the device's scheduling.

Two independent limitations were reproduced: a 2 dB change generates
only one knob event, because the hook uses only the direction; and the dispatcher
discards remote events on the input screen (`0x20000409 = 0`), although the
original firmware accepts a physical event there to change to the volume screen.
There is no evidence that the input screen was active in the failed test;
the user reported that the display remained on volume. The cause of that failure
remained undetermined at that time; the tracing below confirmed forwarding in
LO SE. The 21 tests then in existence passed offline.

### Volume patch diagnostic

`M79-VOLUME-TRACE-OFFLINE-UNVERIFIED.hex` combines the previous volume and
PO/LO SE patch with instrumentation of the hook and dispatcher. The display shows `HQDRIOS`: hook calls,
successful queue submissions, remote events consumed (each counter modulo
10), result of the last dispatch (`1` menu, `2` screen, `3` input, `4`
output, `5` forwarded), input, output and screen observed at dispatch.
Counters are independent and can change at different times; the result
and states are from the last remote event consumed, not necessarily from the
last hook. The physical display and scheduling are not emulated.

The candidate occupies `0x08008000`–`0x0803733F`, 193,344 bytes, 95 pages;
SHA-256 of the HEX `4c1c9c23feced6c517261c1ced5b75bcbf15f067005d04e7592710b8470a79b5`.
Generate in a new file with `--emit-volume-trace`. Forty offline tests
pass, including repeated scenarios with and without instrumentation, validation of
discarding and display formatting; the generator checks the Intel HEX round-trip.
**Audio safety:** as in the previous patch, this variant removes
UAC attenuation in LO SE; output may be louder than the Mac's volume
suggests. Disconnect the amplifier/headphones or keep external equipment muted
during the test. A new flashing requires explicit authorization.

**Authorized flashing:** via `fiio-iap.swift`, the GD32 confirmed address
`0x08008000`, ACK `02 01` on erasing 95 pages and `02 02` after 193,344
bytes. SHA-256 of the binary sent:
`bbd89875a557a75a94d0fdbcbaf98b179ba361e0131c0ee22fbe7515a42aaca9`.
There was no independent flash readback; the display test is described below.

**On-device result:** initially the user was in PO; after one step
on the Mac the display showed `8000000` (hook called, no queue submission).
Upon selecting LO SE, they recorded `0115222` when increasing and `2225222` when decreasing.
In the second reading, the submission and dispatch counters went from 1 to 2;
result `5`, input `2`, output `2`, screen `2`: the remote event was
forwarded to the handler. The hook counter is modulo 10 and may have wrapped
around. This confirms the path to the handler in LO SE, but does not prove a change
in the local level or analog output; the diagnostic overlays the normal display.
The user subsequently confirmed that, in LO SE, the level on the display changed when
decreasing and increasing the volume using the Mac.

### Offline absolute model

A later CoreAudio reading found the range `−63..0 dB` on the K11's L/R
channels, both at `0 dB` at the time of the query. The isolated model
`absolute_volume_model.py` models the mapping of the integer values of this
range to `0..99`; its three tests pass. The same formula was later
implemented in the absolute candidate in Thumb.
With this mapping, `0 dB → 99` and `−2 dB → 96`, so the first change
could abruptly raise LO SE if the current level is lower. The user
authorized the jump that may occur during synchronization. The model does not
establish that level zero is silence or synchronize the Mac after physical movement
of the knob.

### PO / LO SE absolute candidate

The user requested that the Mac control change the local volume of the active output,
both PO and LO SE, preserving the two values separately. The candidate
`M79-ABSOLUTE-PO-LO-OFFLINE-UNVERIFIED.hex` maps `−63..0 dB →
0..99` for the active output, maintaining exclusive PO/LO SE selection. A pending
event identifies the source output and is discarded if the output has changed
before consumption. One output's volume is not overwritten by a command addressed
to the other; when switching outputs, the saved value is retained until another
volume message arrives from the Mac. The physical knob does not update the Mac slider
and a subsequent message from the Mac may replace the value set by the knob.

**Absolute implementation (`m79-absolute-hooks.s`):**

1. At the four parser points, if the input is USB (`UI_STATE + 6` equal to
   `1` or `2`) and the output is LO SE (`UI_STATE + 7 & 0x0F = 2`) or PO (`= 4`),
   it limits attenuation to the range `0..63` and calculates
   `floor(((63 − attenuation) × 99 + 31) / 63)`. UAC exposes 64 integer values
   in this range, so it cannot reach all 100 levels individually.
2. It places a byte in the interface queue encoding the level and source
   output: `0x20..0x83` for LO SE, `0x84..0xE7` for PO. Known physical
   events, including `0x0C`/`0x0D`, continue to pass to the original handler.
   A send failure or a queue that has not yet been initialized does not update
   the internal UAC state at that hook; there is no confirmation of a subsequent retry on the device.
3. In the interface task, it revalidates that the menu is closed, the screen is `1`/`2`, the input is USB,
   and the output is the source output. It writes the level to `UI_STATE + 3` for LO SE or `+ 1`
   for PO and requests a redraw via `0x080150B8`; the original interface loop
   should notice the change and update the gain. The event is discarded if
   any condition fails, including if the output has changed. Hardware testing
   confirmed the change on the LO SE display, not the update in PO
   or the analog gain.
4. To avoid double attenuation, the hook at `0x0801FB00` zeros both PC
   attenuation values in USB/PO and USB/LO SE. Outside these modes it retains the
   original calculation. The UAC state of both channels is mirrored by the parser itself;
   independent L/R balance support has not been demonstrated with this approach.

**Risk:** it removes UAC attenuation on both USB outputs to avoid double
attenuation; a new command with the Mac at maximum can set the active output to
99. The value 0 has not been demonstrated to be silence; mute continues through the
original path, not yet validated end to end in this variant. Perform the test
with the amplifier/headphones disconnected or muted and confirm the behavior
before listening.

All 51 emulation tests pass, with repeated scenarios for previous
prototypes, testing of the 64 integer inputs, and PO/LO isolation. The HEX passes
round-trip with `llvm-objcopy`. They do not simulate the entire USB chain, the real queue,
the physical display update, or the analog output. The image occupies the
range `0x08008000`–`0x080372BB`, 193,212 bytes, SHA-256
`4fa7cc0303ada12bd6171f026a20ef46b4d8201fe60c76d028c4d169613c8bbd`.
Generate in a new file with `--emit-absolute`.

**Authorized flash:** the GD32 confirmed the base `0x08008000`, returned
`02 01` upon erasure of the 95 pages and `02 02` after 193,212 bytes. SHA-256
of the binary sent:
`c60b4a49b77e7d0c5f8a3fbd4ee5c6a68364de9f4d27b0867916972ddd00ce87`.
There was no independent flash readback; the initial test is described below.

**Initial reported result:** the user confirmed that absolute control
works on the display in LO SE, but not in PO. The user clarified that in PO the
number on the display remains unchanged. The cause and the analog effect were not
isolated.

**PO diagnostic:** `M79-ABSOLUTE-TRACE-PO-LO-OFFLINE-UNVERIFIED.hex`
instruments the absolute candidate, without intentionally changing its mapping.
The display shows `HQDRIOS`: counts modulo 10 of calls to the hook, sends to the
queue and remote events received; result of the last dispatch; input,
output and screen. Result `1` = menu, `2` = screen, `3` = input, `4` = output
different from the event's, `5` = level changed, `6` = level already equal. The
counts are independent and may change at different times. The audio risks of
the absolute variant apply again; the diagnostic occupies the display and does not
prove analog gain. Range `0x08008000`–`0x080373A3`, 193,444 bytes,
SHA-256 `af59f893afaef77acbede4ecd2f8ab232551579226ad744f51a91e99308c2aa3`.
There are 65 offline tests, including repeated tests on the instrumented
and uninstrumented variants; the real queue, scheduling and display are not emulated.
After authorization, the GD32 confirmed base `0x08008000`, returned `02 01` for
erasure of the 95 pages and `02 02` after sending 193,444 bytes; SHA-256 of the
binary `57cd5813412b52b49cec0be6d434b028398c7ecd3ef574c6f72dfab4d178eda7`.
There was no readback.

**Result reported by the user in PO:** `62222C0` and, after lowering one
step on the Mac, `82222C0`. The hook advanced from 6 to 8 and the count of sends to the
queue remained at 2. The state of the last consumed event showed output `C`
and screen `0`, with result `2` (screen discarded); this state is historical, not
necessarily an instantaneous reading of the output. The readings are consistent
with two overly restrictive conditions in the previous patch: testing the
output by the entire nibble as `4`, when the original handler recognizes PO
by the low bits `& 3 == 0`; and discarding the normal screen `0`.

**Correction prepared offline:** `M79-ABSOLUTE-PO-FIX-OFFLINE-UNVERIFIED.hex`
classifies PO by the two low bits, accepts the normal screen `0` and changes to the
volume screen when applying a value. It does not alter the previous images: the option
`--emit-absolute-po-fix` assembles `FIX_PO` in `m79-absolute-hooks.s`. The flags
`0`, `4`, `8`, `C` and `1C`, discard after an output change, and preservation
of the other volume were tested. All 80 tests pass (including repeated tests
of the variants); the previous absolute, diagnostic and corrected HEX files
were reproduced byte for byte. The physical audio chain has not yet been tested.
Range `0x08008000`–`0x080372C7`, 193,224 bytes, 95 pages; SHA-256 of the HEX
`c0cce893afb70fcc300400bf1a40fdbd9f37e47e699c4bfaf1c00dedb03c9063`.

**Authorized flash:** the GD32 confirmed base `0x08008000`, ACK `02 01` upon
erasing 95 pages and ACK `02 02` after sending 193,224 bytes. SHA-256 of the binary:
`70ad5d9880255204d538c3297c4f4097dd3a4f68ee6314d9766f0d393ba21d64`.
No independent readback. A new flash requires explicit authorization.

**PO correction test:** the user confirmed that volume started working
in PO, but that with the Mac slider around 50% the display indicated 71. In the
subsequent CoreAudio query, the L/R channels were both at `−18 dB` and scalar
`0.5102041`; the current formula maps `−18 dB → 71`. Therefore, in that reading,
the firmware mapping corresponds to the dB received, but the Mac's visual scale
is not linear in dB. The conversion `−32 dB → 49` is predicted by the formula,
but was not measured on the device in that test.

**Subsequent measurements, read-only:** with the user adjusting the control,
CoreAudio returned equal L/R values at `−8 dB`, scalar `0.7621567`, and then
`−31 dB`, scalar `0.25799954`. Together with `−18 dB`, scalar `0.5102041`, the
three points match, within the reported rounding,
`scalar = ((63 + dB) / 63)²`. This is a fit to the points measured on this Mac,
not proof that the curve is the same on other systems or devices.

**Mac curve candidate:** `M79-MAC-CURVE-PO-LO-OFFLINE-UNVERIFIED.hex`
combines the PO correction with `round(99 × ((63 − attenuation) / 63)²)`, so that the
local number approximately tracks the scalar observed on the Mac. Modeled examples:
−31 dB → 26, −18 dB → 51, −8 dB → 75. There are only 64 integer input
values; it is not possible to reach all 100 levels via the Mac. All 86
firmware tests passed (including repeated scenarios) and all four model tests
passed; the HEX passed round-trip. None of this tests the real USB, audio or mute
chain. Range `0x08008000`–`0x080372D3`, 193,236 bytes, 95
pages; SHA-256
`aa46fbb61b01ad870f333d2d5e74f4d9095068cb7f11c7fe129fec1a1819ec62`.
Generate a new file with `--emit-macos-curve`; a new flash requires authorization.

**Authorized flash:** the GD32 confirmed `0x08008000`, ACK `02 01` upon erasing
95 pages and ACK `02 02` after receiving 193,236 bytes; SHA-256 of the binary
`99ea7a006ebd127be20467ca0765ceb8efb7228193b6dc3aaa29db8e3bf2a3ab`.
No independent readback; restart and testing on the device are still pending.

## Local volume readout and remote input switching

Static investigation of the original M79 (binary SHA-256 `9e572199...`), without
sending new reports to the device:

- The interface state is at `0x20000398`: the knob handler
  `0x08009DB0` uses byte `+1` for local PO volume, `+3` for LO SE,
  `+6` for input, and `+7` for output/flags. The current absolute patch
  writes the corresponding local levels. This identifies state in the GD32's
  RAM; **it does not show a USB path for reading it**.
- The UAC control that the Mac can query returns the volume requested by the
  host, not a confirmed reading of the local level. The curve formula only
  allows estimating the level after a command has actually been applied; it is
  unreliable after turning the knob, switching outputs, or dropping an event.
- In the selection code at `0x08009DB0`, the interface handler changes `+6`
  in the menu confirmation branches: USB uses `1`/`2`, coaxial `3`, and optical `4`,
  along with flags and auxiliary effects. These internal values **are not
  USB commands**; simply changing the byte without reproducing the transitions
  has not been validated.
- The GD32 I²C driver at `0x08016FD4` contains both receive and transmit
  paths; initialization binds a transmit buffer and the completion callback
  at `0x08017E24` is just `bx lr`. This does not demonstrate
  that the SA9312L reads the buffer, that it forwards data to the host, or that
  a HID command exists to read state or select input.
- In the previous test, Output ID `1` / `20 FF` did not produce detected I²C reception
  with a positive control, but it is only one report. Subsequently, the specific
  SA9312L firmware was read from EEPROM and revealed the dispatch described above;
  a safe report for reading local state has still not been demonstrated.

### Planning remote PO ↔ LO SE switching

The user agreed to investigate a new variant, without authorizing flashing.
In the original implementation, the double-click does more than change a byte:
the branch `0x0800a018`–`0x0800a07a` updates the selection, calls
`0x080150b8`, signals the object at `0x2000033c`, sends an item to the queue at
`0x200005e8`, and signals the object at `0x200005ec`. The existing variant changes
the jump that would select fixed LO, preserving the remaining logic. A new
implementation must preserve these effects and the independent volumes, and
avoid triggering the menu or interpreting repetition as two switches.

The parser also recognizes `0x30, value` pairs on both paths at
`0x08013226` and `0x080133f8`, but stores the value in existing state
(`0x20000678 + 0xd`). The semantics and possibility of a collision for this
command have not yet been established; **it is not safe to reserve it** merely
because it passes through the parser. Nor should volume values outside the Mac's
range be reused without assessing other hosts and effects on the original behavior.

The current suite was rerun with Unicorn: 86 tests passed. This
establishes an offline baseline; it does not validate the new proposal, analog
switching, or state readout. Up to that point no new image had been
generated or flashed.

### Offline remote selection candidate

After that analysis, the following candidate was created, but **not installed**:
`M79-REMOTE-OUTPUT-PO-LOSE-OFFLINE-UNVERIFIED.hex`:

- HEX SHA-256 `1999231aee9cfb4c2e1401808aae97a2dfb9c77d04c3123cf071c58bee89b93b`.
- Binary SHA-256 `1bde73a21e469df49edaf23bafced21862d27900e11d6f289af16c2b53e09f98`;
  193,476 bytes, `0x08008000`–`0x080373C3`, occupying 95 pages of 2 KiB
  (`0x08008000`–`0x080377FF`). Intel HEX round-trip confirmed.
- Generated from the original M79, preserving the Mac curve variant; two
  additional hooks at `0x08013240` and `0x080134C0` recognize **only** the exact
  I²C frames `7F A1` (PO) and `7F A2` (LO SE). Other data retains the
  original parser. The values are a new extension, not documented commands.
- Selection is explicit and idempotent. The handler uses the interface queue and
  reproduces the identified effects of the double-click: selection, redraw,
  signaling, persistence queue, and timer. With the menu open or the screen
  outside `0..2`, or an unexpected fixed LO state, the event is discarded.
  A HID response does not confirm queueing or an output change.
- `test_m79_remote_output.py` covers both real parser paths in
  Unicorn, nonmatching messages, queue failure, repetition, switching
  in both directions, volume preservation, and mocked auxiliary calls.
  The previous 86 tests and six new ones passed. The auxiliary calls are
  replaced by stubs: they do not prove scheduler, real queue, relays, audio, or
  persistence on the device.
- The helper `sa9312-select-output.swift` was only compiler-checked.
  After a positive EEPROM control, it sends the HID write format
  previously used for volume, but with `7F A1`/`7F A2`; these new
  frames **have not been tested on hardware**. The helper cannot
  independently identify which firmware is installed.
- It does not solve state readout. It does not modify the flasher and does not
  constitute authorization to erase or flash. For any flashing, obtain explicit
  authorization for this hash and check the model, bootloader, address, and pages.
- **Flashing subsequently authorized:** in update mode, bootloader
  `28e9:028b` reported base `0x08008000`; the hashes above were checked.
  95 pages were erased with ACK `02 01` and 193,476 bytes were sent with ACK
  `02 02`. There was no independent flash readback. Restart and remote testing
  were requested; do not infer functional success from the ACK.
- After the user reported the restart, an LO SE selection command was sent
  (`01 72 11 98 D6 7F 00 01 A2 ...`). The positive EEPROM control returned
  `WTC` and sequence `0x71`; the bridge responded with sequence `0x72` and zero length.
  The user confirmed the change to **LO SE** on the display. Then
  `01 72 11 98 D6 7F 00 01 A1 ...` was sent; the bridge responded and the user
  confirmed the change to **PO** on the display. Actual preservation of both
  volumes and the analog effect still need confirmation on the device.

### Offline candidate with toggle

`M79-REMOTE-TOGGLE-OFFLINE-UNVERIFIED.hex` retains the explicit selections and
adds the I²C frame `7F A3`, corresponding to
`01 72 11 98 D6 7F 00 01 A3 00 00 00 00 00 00 00`, to toggle PO ↔ LO SE.
The handler decides the destination from GD32 state when the event is consumed.
Unlike explicit commands, **toggle is not idempotent**: two
sends toggle twice; the helper never retries automatically after an error.

- HEX SHA-256 `9697d5a8ca18e6f4510ac7692ff698333a4aee2204a8b38af009e5ec989b25b0`;
  binary SHA-256 `603828694cfb7f5b8326e59fda05258946366f5b58ee945471475f8c143e4c7b`.
- 193,488 bytes, `0x08008000`–`0x080373CF`, 95 pages of 2 KiB;
  Intel HEX round-trip confirmed.
- 86 regression tests and nine variant tests passed offline,
  including both directions, two toggles, and discarding in the menu.
  USB, real scheduling, relays, and audio are not emulated.
- The image **has not been sent**. It does not implement output or
  volume readout; flashing it requires specific authorization.

### Offline candidate with toggle and volume steps

`M79-REMOTE-TOGGLE-STEPS-OFFLINE-UNVERIFIED.hex` replaces the toggle-only
candidate: it includes explicit selection, toggle, and volume steps in a
single image. In addition to codes `7F A1` (PO), `7F A2` (LO SE), and `7F A3`
(toggle), it adds `7F A4` (one step up) and `7F A5` (one step down).
The GD32 queues its own events and, in the interface context, forwards them
to the original knob events `0x0D` and `0x0C`. This operates on the local volume of the
active output, without needing to read its value or move the UAC slider. Events are
discarded when the menu is open, the screen is outside `0..2`, or the output is unrecognized.
On screen 2, the original handler may defer the step to the next iteration;
the real queue and scheduling are not emulated. Do not retry toggle or step
automatically after timeout: they are non-idempotent commands.

- HEX SHA-256 `09984a189290eda884076b4aedd2c85968ce2c5646d10d9d0a226554a9b02b2e`;
  binary SHA-256 `e5a4778d9346e6317c7881b712cfc2176c661a7a218b31a51c506817dc97c92b`.
- 193,568 bytes, `0x08008000`–`0x0803741F`, 95 pages of 2 KiB;
  Intel HEX round-trip confirmed.
- 86 regression tests and 14 variant tests passed offline, including
  the original knob handler, both outputs, limits 0/99, the deferred step,
  toggle, and both parsers. `sa9312-select-output.swift` accepts `up` and
  `down` only with `--installed-remote-steps-candidate`. There is no state
  readout or hardware test.
- **Flashing authorized:** `28e9:028b` reported base `0x08008000`, the
  hashes and 95 pages were checked; erasure responded `02 01` and the
  transfer of 193,568 bytes responded `02 02`. No independent readback;
  restart and physical test still pending.

To proceed, obtain FiiO/Savitech-specific firmware/documentation or
identify a verifiable bidirectional transport without sending unknown
commands. A Mac helper would only read the current UAC until a return path
from the GD32 exists; a patch only on the GD32 does not guarantee that the USB bridge
exposes it. Any new flashing requires specific authorization.

## External research: SA9312L and HID/I²C

- [Public SA9312L datasheet](https://pawpaw.cn/media/documents/2022-12/SA9312L_V10_201709041.pdf):
  describes HID, I²C and EEPROM; it states that the chip loads firmware from
  EEPROM, but does not document K11 R2R HID commands.
- [Fosi MD3 — SA9312L notes](https://github.com/benevolentfutures/fosi-md3/blob/HEAD/docs/savitech.md):
  the authors report reading EEPROM over HID on the MD3 using a protocol
  derived from the FiiO Q11 updater, and speculate whether the protocol could
  address other I²C devices. They did not test that hypothesis; the MD3 is not
  the K11. The project infers ROM for code and EEPROM for configuration, a
  hypothesis differing from the interpretation of the datasheet and other projects.
- [Fosi DS2 — firmware/EEPROM](https://github.com/M0Rf30/fosi-ds2-pipewire-config/blob/main/docs/firmware.md):
  the authors report that the DS2 accepts the read command, but they did not
  obtain an appropriate response, and warn that unknown commands may write to
  EEPROM or enter programming mode. These conclusions concern the DS2, not the K11.
- [JM98MAX-PEQ](https://github.com/erikyo/JM98MAX-PEQ) reports an HID→I²C
  tunnel for configuring another product's DAC. That project uses report ID
  `0x4B`, unlike the IDs observed in the K11's normal descriptor; it does not
  establish compatibility. Do not use commands or firmware from those devices on the K11.

After this external research, the Q11-derived read command was tested on the
K11 exclusively with target `0xA0`; the observations and limitations are
recorded in the EEPROM investigation section above.
