import unittest

from src.config import StreamSettings


class TestConfig(unittest.TestCase):
    def test_defaults_and_valid_updates(self):
        s = StreamSettings()
        self.assertEqual((s.width, s.height, s.fps), (854, 480, 30))
        updated = s.update(
            {
                "width": 1920,
                "height": 1080,
                "fps": 60,
                "rotation": 90,
                "flip_h": True,
                "facing": "user",
                "brightness": 25,
                "contrast": 1.25,
                "saturation": 1.5,
                "zoom": 1.8,
                "zoom_x": 0.25,
                "zoom_y": 0.75,
                "sharpness": 0.7,
                "grayscale": True,
                "framing": "fill",
                "overlay_text": "LKam",
                "overlay_position": "top-right",
                "streaming": True,
            }
        )
        self.assertEqual(updated["brightness"], 25)
        self.assertEqual(updated["contrast"], 1.25)
        self.assertEqual(updated["saturation"], 1.5)
        self.assertEqual(updated["zoom"], 1.8)
        self.assertEqual(updated["sharpness"], 0.7)
        self.assertTrue(updated["grayscale"])
        self.assertEqual(updated["framing"], "fill")
        self.assertEqual(updated["overlay_text"], "LKam")
        self.assertEqual(updated["overlay_position"], "top-right")
        self.assertTrue(updated["streaming"])
        self.assertEqual(updated["width"], 1920)
        self.assertEqual(updated["height"], 1080)
        self.assertEqual(updated["fps"], 60)
        self.assertEqual(updated["rotation"], 90)
        self.assertTrue(updated["flip_h"])
        self.assertEqual(updated["facing"], "user")

    def test_per_feature_modes_and_values(self):
        s = StreamSettings()
        self.assertEqual(s.exposure_mode, "hardware_auto")
        self.assertEqual(s.balance_mode, "hardware_auto")
        self.assertEqual(s.focus_mode, "hardware_auto")
        self.assertEqual(s.focus_target, "face")
        updated = s.update(
            {
                "exposure_mode": "software_auto",
                "exposure_value": 80,
                "balance_mode": "manual",
                "balance_temperature": 6200,
                "focus_mode": "manual",
                "focus_value": 25,
                "focus_target": "center",
            }
        )
        self.assertEqual(updated["exposure_mode"], "software_auto")
        self.assertEqual(updated["balance_mode"], "manual")
        self.assertEqual(updated["focus_mode"], "manual")
        self.assertEqual(updated["exposure_value"], 80)
        self.assertEqual(updated["balance_temperature"], 6200)
        self.assertEqual(updated["focus_value"], 25)
        self.assertEqual(updated["focus_target"], "center")
        anchored = s.update({"overlay_position": "center", "overlay_opacity": 40})
        self.assertEqual(anchored["overlay_position"], "center")
        self.assertEqual(anchored["overlay_opacity"], 40)
        s.update(
            {
                "exposure_mode": "invalid",
                "exposure_value": 500,
                "balance_temperature": 100,
                "focus_value": -5,
                "focus_target": "invalid",
            }
        )
        self.assertEqual(s.exposure_mode, "software_auto")
        self.assertEqual(s.exposure_value, 100)
        self.assertEqual(s.balance_temperature, 2000)
        self.assertEqual(s.focus_value, 0)
        self.assertEqual(s.focus_target, "center")

    def test_invalid_updates_are_ignored(self):
        s = StreamSettings()
        s.update(
            {
                "width": 99999,
                "rotation": 45,
                "facing": "sideways",
                "fps": 200,
                "framing": "squish",
                "overlay_position": "diagonal",
            }
        )
        self.assertEqual(s.width, 854)
        self.assertEqual(s.rotation, 0)
        self.assertEqual(s.facing, "environment")
        self.assertEqual(s.fps, 30)
        self.assertEqual(s.framing, "fit")
        self.assertEqual(s.overlay_position, "bottom-left")


if __name__ == "__main__":
    unittest.main()
