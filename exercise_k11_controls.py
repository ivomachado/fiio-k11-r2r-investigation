"""Bounded physical exercise: three cycles, no retries, abort on mismatch.

Only for the M79-READBACK-NACK candidate after the user authorizes the
exercise. The helper cannot independently verify which image is installed.
This script changes the active output and volume temporarily.
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if sys.argv != [sys.argv[0], "--run-3-cycles"]:
    raise SystemExit("Uso: python3 exercise_k11_controls.py --run-3-cycles")


def call(*args):
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=15)
    if result.returncode:
        raise RuntimeError(f"comando abortado ({result.returncode}): {result.stderr.strip()}")
    return result.stdout


def read(expected_output, expected_volume):
    text = call("swift", "sa9312-readback-probe.swift",
                "--installed-readback-nack-candidate", "--active-only").strip()
    match = re.fullmatch(r"Saída: (PO|LO SE); volume: (\d+)", text)
    if not match:
        raise RuntimeError(f"resposta inesperada: {text!r}")
    actual = (match[1], int(match[2]))
    expected = (expected_output, expected_volume)
    print(f"  leitura {actual[0]} {actual[1]}", flush=True)
    if actual != expected:
        raise RuntimeError(f"esperado {expected}, recebido {actual}")


def send(command):
    call("swift", "sa9312-select-output.swift", "--installed-readback-nack-candidate", command)


try:
    read("LO SE", 40)
    for cycle in range(1, 4):
        print(f"Ciclo {cycle}/3", flush=True)
        for command, output, volume in (
            ("po", "PO", 33),
            ("up", "PO", 34),
            ("down", "PO", 33),
            ("lo-se", "LO SE", 40),
            ("up", "LO SE", 41),
            ("down", "LO SE", 40),
        ):
            send(command)
            read(output, volume)
    print("Concluído: LO SE 40; sem retries.", flush=True)
except (RuntimeError, subprocess.TimeoutExpired) as error:
    raise SystemExit(f"Abortado sem retry nem restauração automática: {error}")
