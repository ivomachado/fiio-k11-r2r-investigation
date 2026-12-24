"""Reproduce controller-style polling, volume and output actions until failure.

Requires the device to have been restarted and the controller app to be closed.
Stops on the first timeout, malformed response, unexpected state, or signal;
never retries or restores state after a failed action. A valid status cannot
prove physical buttons work. This approximates the app, not its exact timing.
"""
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CANDIDATE = "--installed-exact-volume-candidate"
STATE = re.compile(r"saída (PO|LO SE); PO (\d+); LO SE (\d+);")


def run(command):
    result = subprocess.run(command, capture_output=True, text=True, timeout=12)
    if result.returncode:
        raise RuntimeError(f"exit={result.returncode} stdout={result.stdout!r} stderr={result.stderr!r}")
    return result.stdout


def main():
    if sys.argv[1:] != ["--until-failure"]:
        raise SystemExit("Uso: exercise_fiiocontroller_until_failure.py --until-failure")
    with tempfile.TemporaryDirectory(prefix="fiio-soak-") as tmp:
        read, write = Path(tmp) / "read", Path(tmp) / "write"
        for source, binary in (("sa9312-readback-probe.swift", read),
                               ("sa9312-select-output.swift", write)):
            subprocess.run(["swiftc", str(ROOT / source), "-o", str(binary)],
                           check=True, timeout=60)

        def state():
            output = run([str(read), CANDIDATE])
            match = STATE.search(output)
            if not match:
                raise RuntimeError(f"invalid status: {output!r}")
            return match.group(1), int(match.group(2)), int(match.group(3))

        output, po, lo = state()
        original = {"PO": po, "LO SE": lo}
        alternate = {key: value - 1 if value > 0 else 1 for key, value in original.items()}
        cycle = 0
        action_count = 0
        next_action = time.monotonic() + 30
        while True:
            cycle += 1
            started = time.monotonic()
            wanted = None
            expected_output = output
            # Read approximately every two seconds, but issue at most one
            # volume/output command every 30 seconds. Do not catch up missed
            # actions in a burst after slow I/O or host sleep.
            if started >= next_action:
                step = action_count % 4
                if step in (0, 1):
                    wanted = alternate[output] if step == 0 else original[output]
                    action = ["set", str(wanted)]
                else:
                    expected_output = "LO SE" if output == "PO" else "PO"
                    action = ["po" if expected_output == "PO" else "lo-se"]
                print(f"{datetime.now().isoformat(timespec='seconds')} ação {action}", flush=True)
                run([str(write), CANDIDATE, *action])
                action_count += 1
                next_action = time.monotonic() + 30
                time.sleep(0.15)
            observed, po, lo = state()
            active_volume = po if observed == "PO" else lo
            print(f"{datetime.now().isoformat(timespec='seconds')} leitura #{cycle}: "
                  f"state={observed} po={po} lo={lo}", flush=True)
            if observed != expected_output or (wanted is not None and active_volume != wanted):
                raise RuntimeError("unexpected output/volume: stopping without retry")
            output = observed
            time.sleep(max(0, 2 - (time.monotonic() - started)))


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Abortado: {exc}")
    except KeyboardInterrupt:
        raise SystemExit("Interrompido pelo usuário; nenhum comando de restauração enviado.")
