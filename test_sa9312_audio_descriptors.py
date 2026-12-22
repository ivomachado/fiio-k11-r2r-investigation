import unittest
from pathlib import Path

from inspect_sa9312_audio_descriptors import ROOT, audio_features, configuration


class AudioDescriptorsTest(unittest.TestCase):
    def test_known_feature_unit_controls(self):
        data = (ROOT / "sa9312-k11-code-offset5.bin").read_bytes()
        self.assertEqual(audio_features(data), {
            2: (0x11CD, (0x03, 0x0C, 0x0C)),
            1: (0x1477, (0x01, 0x02, 0x02)),
        })

    def test_corrupted_image_is_rejected(self):
        data = bytearray((ROOT / "sa9312-k11-code-offset5.bin").read_bytes())
        data[0x11D6] ^= 1
        with self.assertRaises(ValueError):
            audio_features(bytes(data))

    def test_malformed_descriptor_is_rejected(self):
        data = bytearray((ROOT / "sa9312-k11-code-offset5.bin").read_bytes())
        data[0x1175] = 0
        with self.assertRaises(ValueError):
            configuration(bytes(data), 0x116C)


if __name__ == "__main__":
    unittest.main()
