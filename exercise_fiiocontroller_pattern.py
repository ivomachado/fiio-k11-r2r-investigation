"""Bounded K11 diagnostic: preflight, set volume, preflight, read state.

Uses the existing native helpers and never retries a failed action. This
approximates the local FiioController source, not its installed binary timing.
It cannot detect frozen physical buttons if status replies continue to work.
"""
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CANDIDATE = "--installed-exact-volume-candidate"


def run(argv, timeout=20):
    print("+", " ".join(str(x) for x in argv), flush=True)
    completed = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    print(completed.stdout, end="", flush=True)
    if completed.stderr:
        print(completed.stderr, end="", file=sys.stderr, flush=True)
    if completed.returncode:
        raise RuntimeError(f"helper failed ({completed.returncode})")
    return completed.stdout


def main():
    if sys.argv[1:] != ["--po-adjacent-20-cycles"]:
        raise SystemExit("Uso: exercise_fiiocontroller_pattern.py --po-adjacent-20-cycles")
    with tempfile.TemporaryDirectory(prefix="fiio-pattern-") as tmp:
        write = Path(tmp) / "set-volume"
        read = Path(tmp) / "read-state"
        run(["swiftc", str(ROOT / "sa9312-select-output.swift"), "-o", str(write)], timeout=60)
        run(["swiftc", str(ROOT / "sa9312-readback-probe.swift"), "-o", str(read)], timeout=60)
        # This initial reading is itself preceded by an EEPROM preflight.
        status = run([str(read), CANDIDATE])
        match = re.search(r"saída PO; PO (\d+);", status)
        if not match:
            raise RuntimeError("Expected PO output; no volume change sent")
        initial = int(match.group(1))
        adjacent = initial - 1 if initial > 0 else 1
        for i in range(20):
            level = adjacent if i % 2 == 0 else initial
            print(f"\nCiclo {i + 1}/20: volume {level}", flush=True)
            run([str(write), CANDIDATE, "set", str(level)])
            time.sleep(0.15)
            status = run([str(read), CANDIDATE])
            if not re.search(rf"saída PO; PO {level};", status):
                raise RuntimeError("Unexpected output/volume; stopping without retry")
            if i < 19:
                time.sleep(2)
        print("Concluído: 20 ciclos; verifique os botões físicos.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        raise SystemExit(f"Abortado: {exc}")
