"""EEPROM-preflight + GD32 status polling; no volume commands.

Approximates the controller's local source. Stops on failed/malformed responses;
successful replies cannot establish that physical controls still work.
"""
import subprocess
import sys
import tempfile
import time
from itertools import count
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    if sys.argv[1:] not in (["--70-polls"], ["--120-polls"], ["--until-failure"]):
        raise SystemExit("Uso: exercise_fiiocontroller_poll.py --70-polls|--120-polls|--until-failure")
    indefinite = sys.argv[1] == "--until-failure"
    total = 70 if sys.argv[1] == "--70-polls" else 120
    with tempfile.TemporaryDirectory(prefix="fiio-poll-") as tmp:
        helper = Path(tmp) / "read-state"
        subprocess.run(["swiftc", str(ROOT / "sa9312-readback-probe.swift"), "-o", str(helper)],
                       check=True, timeout=60)
        for i in (count() if indefinite else range(total)):
            started = time.monotonic()
            result = subprocess.run(
                [str(helper), "--installed-exact-volume-candidate", "--active-only"],
                capture_output=True, text=True, timeout=12,
            )
            label = str(i + 1) if indefinite else f"{i + 1}/{total}"
            print(f"{datetime.now().isoformat(timespec='seconds')} {label} "
                  f"{result.stdout.strip()} {result.stderr.strip()}", flush=True)
            if result.returncode or not result.stdout.startswith("Saída: "):
                raise RuntimeError(f"poll {i + 1} failed; stopping")
            if indefinite or i != total - 1:
                time.sleep(max(0, 2 - (time.monotonic() - started)))
        print(f"{total} consultas completas; confirme os controles físicos.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Abortado: {exc}")
