"""Inspect descriptor tables in the read-only SA9312L K11 image.

Does not access the device or modify any firmware.
"""

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXPECTED = "42e0fc7403d9d62bea8ea2c75a0c4e81b95ce82fa28e5ce259d50dd429a5fa5e"


def configuration(image: bytes, base: int):
    if image[base:base + 2] != b"\x09\x02":
        raise ValueError(f"not a USB configuration at {base:#x}")
    total = int.from_bytes(image[base + 2:base + 4], "little")
    end = base + total
    if end > len(image):
        raise ValueError("configuration extends past image")
    descriptors = []
    offset = base
    while offset < end:
        length = image[offset]
        if length < 2 or offset + length > end:
            raise ValueError(f"malformed descriptor at {offset:#x}")
        descriptors.append((offset, image[offset:offset + length]))
        offset += length
    if offset != end:
        raise ValueError("configuration length mismatch")
    return descriptors


def audio_features(image: bytes):
    if hashlib.sha256(image).hexdigest() != EXPECTED:
        raise ValueError("unexpected analysis image")
    result = {}
    for version, base in ((2, 0x116C), (1, 0x142E)):
        features = [(offset, descriptor) for offset, descriptor in configuration(image, base)
                    if len(descriptor) >= 6 and descriptor[1:3] == b"\x24\x06"]
        if len(features) != 1:
            raise ValueError(f"unexpected UAC{version} feature units")
        offset, feature = features[0]
        if version == 2:
            if len(feature) != 18 or feature[3:5] != b"\x0a\x03":
                raise ValueError("unexpected UAC2 feature layout")
            controls = tuple(int.from_bytes(feature[i:i + 4], "little") for i in (5, 9, 13))
        else:
            if len(feature) != 10 or feature[3:6] != b"\x0a\x03\x01":
                raise ValueError("unexpected UAC1 feature layout")
            controls = tuple(feature[6:9])
        result[version] = (offset, controls)
    return result


if __name__ == "__main__":
    data = (ROOT / "sa9312-k11-code-offset5.bin").read_bytes()
    for version, (offset, controls) in audio_features(data).items():
        print(f"UAC{version} feature unit at {offset:#06x}: master/L/R " +
              "/".join(f"{value:#x}" for value in controls))
