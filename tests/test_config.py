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

    def test_invalid_updates_are_ignored(self):
        s = StreamSettings()
        s.update(
            {
                "width": 99999,
                "rotation": 45,
                "facing": "sideways",
                "fps": 200,
                "framing": "stretch",
                "overlay_position": "center",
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
