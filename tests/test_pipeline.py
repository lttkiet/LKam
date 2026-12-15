import tempfile
import unittest
from pathlib import Path

from src.config import AppConfig, StreamSettings
from src.pipeline import FramePipeline, cv2, np


def _make_sample_jpeg(width: int = 320, height: int = 240) -> bytes:
    if cv2 is not None and np is not None:
        img = np.zeros((height, width, 3), dtype=np.uint8)
        img[:, : width // 2] = (255, 0, 0)
        ok, buf = cv2.imencode(".jpg", img)
        assert ok
        return buf.tobytes()
    return b"\xff\xd8\xff\xe0test-jpeg-bytes\xff\xd9"


class TestPipeline(unittest.TestCase):
    def test_snapshot_and_status_without_vcam(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AppConfig(enable_vcam=False, output_dir=Path(tmp))
            settings = StreamSettings(width=320, height=240)
            pipeline = FramePipeline(cfg, settings)

            with self.assertRaises(RuntimeError):
                pipeline.save_snapshot()

            sample_jpeg = _make_sample_jpeg(320, 240)
            out = pipeline.process_jpeg(sample_jpeg)
            self.assertTrue(len(out) > 0)

            snap_path = pipeline.save_snapshot()
            self.assertTrue(snap_path.is_file())
            self.assertEqual(snap_path.read_bytes(), out)

            if cv2 is not None:
                settings.update({"rotation": 90, "flip_h": True})
                transformed = pipeline.process_jpeg(sample_jpeg)
                self.assertTrue(len(transformed) > 0)
                decoded = cv2.imdecode(
                    np.frombuffer(transformed, dtype=np.uint8), cv2.IMREAD_COLOR
                )
                self.assertEqual(decoded.shape[:2], (240, 320))
                # Left/right pillarbox columns should be black (aspect ratio preserved, not stretched)
                self.assertEqual(int(decoded[120, 0].sum()), 0)

                settings.update(
                    {
                        "rotation": 0,
                        "flip_h": False,
                        "framing": "fill",
                        "overlay_text": "LKam {time}",
                        "overlay_position": "top-right",
                    }
                )
                overlaid = pipeline.process_jpeg(sample_jpeg)
                decoded_overlay = cv2.imdecode(
                    np.frombuffer(overlaid, dtype=np.uint8), cv2.IMREAD_COLOR
                )
                self.assertEqual(decoded_overlay.shape[:2], (240, 320))
                self.assertNotEqual(overlaid, sample_jpeg)

                rec_path = pipeline.start_recording()
                pipeline.process_jpeg(sample_jpeg)
                stopped = pipeline.stop_recording()
                self.assertEqual(stopped, rec_path)
                self.assertTrue(rec_path.is_file())

            status = pipeline.get_status()
            self.assertTrue(status["connected"])
            self.assertGreaterEqual(status["total_frames"], 1)
            self.assertFalse(status["vcam_enabled"])
            pipeline.close()

    def test_overlay_stays_inside_frame_border(self):
        if cv2 is None or np is None:
            self.skipTest("opencv not available")
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AppConfig(enable_vcam=False, output_dir=Path(tmp))
            black = np.zeros((240, 320, 3), dtype=np.uint8)
            ok, buf = cv2.imencode(".jpg", black, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
            self.assertTrue(ok)
            for position in ("top-left", "top-right", "bottom-left", "bottom-right"):
                settings = StreamSettings(
                    width=320,
                    height=240,
                    overlay_text=(
                        "LKam LIVE overlay text with spaces 2026-12-15 12:00:00 "
                        "bottom right corner framing"
                    ),
                    overlay_position=position,
                )
                pipeline = FramePipeline(cfg, settings)
                out = pipeline.process_jpeg(buf.tobytes())
                decoded = cv2.imdecode(
                    np.frombuffer(out, dtype=np.uint8), cv2.IMREAD_COLOR
                )
                self.assertIsNotNone(decoded)
                self.assertGreater(int(decoded.max()), 180)
                self.assertLess(int(decoded[0].max()), 25, position)
                self.assertLess(int(decoded[-1].max()), 25, position)
                self.assertLess(int(decoded[:, 0].max()), 25, position)
                self.assertLess(int(decoded[:, -1].max()), 25, position)
                pipeline.close()

    def test_overlay_outline_matches_text_outline(self):
        if cv2 is None or np is None:
            self.skipTest("opencv not available")
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AppConfig(enable_vcam=False, output_dir=Path(tmp))
            settings = StreamSettings(
                width=720,
                height=480,
                overlay_text="fgfgfg test text",
                overlay_position="bottom-left",
            )
            pipeline = FramePipeline(cfg, settings)
            frame = np.full((480, 720, 3), 128, dtype=np.uint8)
            rendered = pipeline._apply_overlay(frame)
            white = rendered.min(axis=2) > 200
            dark = rendered.max(axis=2) < 40
            wy, wx = np.where(white)
            dy, dx = np.where(dark)
            self.assertGreater(len(wx), 0)
            self.assertGreater(len(dx), 0)
            left_outline = int(wx.min() - dx.min())
            right_outline = int(dx.max() - wx.max())
            top_outline = int(wy.min() - dy.min())
            bottom_outline = int(dy.max() - wy.max())
            self.assertLessEqual(abs(left_outline - right_outline), 2)
            self.assertLessEqual(abs(top_outline - bottom_outline), 2)
            pipeline.close()


if __name__ == "__main__":
    unittest.main()
