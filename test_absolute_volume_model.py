import unittest

from absolute_volume_model import lo_level_for_attenuation, macos_scalar_level_for_attenuation


class AbsoluteVolumeModelTest(unittest.TestCase):
    def test_limits_and_middle(self):
        self.assertEqual(lo_level_for_attenuation(-63), 0)
        self.assertEqual(lo_level_for_attenuation(0), 99)
        self.assertEqual(lo_level_for_attenuation(-32), 49)
        self.assertEqual(lo_level_for_attenuation(-2), 96)

    def test_monotonic_and_complete_usb_range(self):
        levels = [lo_level_for_attenuation(db) for db in range(-63, 1)]
        self.assertEqual(levels, sorted(levels))
        self.assertEqual(len(set(levels)), 64)

    def test_rejects_unconfirmed_inputs(self):
        for invalid in (-64, 1, -0.5, "0"):
            with self.assertRaises(ValueError):
                lo_level_for_attenuation(invalid)

    def test_proposed_macos_curve(self):
        self.assertEqual(macos_scalar_level_for_attenuation(-63), 0)
        self.assertEqual(macos_scalar_level_for_attenuation(-32), 24)
        self.assertEqual(macos_scalar_level_for_attenuation(-18), 51)
        self.assertEqual(macos_scalar_level_for_attenuation(0), 99)
        levels = [macos_scalar_level_for_attenuation(db) for db in range(-63, 1)]
        self.assertEqual(levels, sorted(levels))


if __name__ == "__main__":
    unittest.main()
