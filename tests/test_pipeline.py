import tempfile
import unittest
from pathlib import Path
from unittest import mock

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

    def test_software_auto_requires_explicit_mode(self):
        if cv2 is None or np is None:
            self.skipTest("opencv not available")
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AppConfig(enable_vcam=False, output_dir=Path(tmp))
            frame = np.zeros((240, 320, 3), dtype=np.uint8)
            frame[:, :, 0] = 20
            frame[:, :, 1] = 30
            frame[:, :, 2] = 80
            settings = StreamSettings(width=320, height=240)
            pipeline = FramePipeline(cfg, settings)
            unchanged = pipeline.process_bgr(frame.copy())
            decoded_unchanged = cv2.imdecode(
                np.frombuffer(unchanged, dtype=np.uint8), cv2.IMREAD_COLOR
            )
            self.assertAlmostEqual(
                float(decoded_unchanged.mean()), float(frame.mean()), delta=1.0
            )
            settings.update(
                {
                    "exposure_mode": "software_auto",
                    "balance_mode": "software_auto",
                    "focus_mode": "software_auto",
                }
            )
            changed = pipeline.process_bgr(frame.copy())
            decoded_changed = cv2.imdecode(
                np.frombuffer(changed, dtype=np.uint8), cv2.IMREAD_COLOR
            )
            self.assertGreater(float(decoded_changed.mean()), float(frame.mean()) * 1.5)
            pipeline.close()

    def test_manual_mode_uses_software_only_without_hardware(self):
        if cv2 is None or np is None:
            self.skipTest("opencv not available")
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AppConfig(enable_vcam=False, output_dir=Path(tmp))
            frame = np.zeros((240, 320, 3), dtype=np.uint8)
            frame[:, :, 0] = 40
            frame[:, :, 1] = 60
            frame[:, :, 2] = 100
            settings = StreamSettings(
                width=320,
                height=240,
                exposure_mode="manual",
                exposure_value=100,
            )
            pipeline = FramePipeline(cfg, settings)
            hardware_handled = pipeline.process_bgr(frame.copy())
            decoded_hw = cv2.imdecode(
                np.frombuffer(hardware_handled, dtype=np.uint8), cv2.IMREAD_COLOR
            )
            self.assertAlmostEqual(
                float(decoded_hw.mean()), float(frame.mean()), delta=1.0
            )
            pipeline.set_manual_hardware_support(
                {"exposure": False, "balance": True, "focus": True}
            )
            software_handled = pipeline.process_bgr(frame.copy())
            decoded_sw = cv2.imdecode(
                np.frombuffer(software_handled, dtype=np.uint8), cv2.IMREAD_COLOR
            )
            self.assertGreater(float(decoded_sw.mean()), float(frame.mean()) * 1.5)
            pipeline.close()

    def test_face_target_prefers_largest_face_and_roi(self):
        if cv2 is None or np is None:
            self.skipTest("opencv not available")
        faces = np.array(
            [
                [10, 10, 30, 30, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.9],
                [100, 50, 80, 80, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.8],
            ],
            dtype=np.float32,
        )
        box = FramePipeline._largest_face_box(faces, 320, 240)
        self.assertIsNotNone(box)
        assert box is not None
        self.assertAlmostEqual(box[0], 100 / 320, places=3)
        self.assertAlmostEqual(box[1], 50 / 240, places=3)
        self.assertAlmostEqual(box[2], 80 / 320, places=3)
        self.assertAlmostEqual(box[3], 80 / 240, places=3)
        frame = np.full((240, 320, 3), 128, dtype=np.uint8)
        for y in range(5, 60, 10):
            for x in range(5, 80, 10):
                if (x // 10 + y // 10) % 2 == 0:
                    frame[y : y + 10, x : x + 10] = 255
        face_roi = (0.0, 0.0, 0.25, 0.25)
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AppConfig(enable_vcam=False, output_dir=Path(tmp))
            pipeline = FramePipeline(cfg, StreamSettings(width=320, height=240))
            face_score = pipeline._focus_sharpness(frame, face_roi)
            center_score = pipeline._focus_sharpness(frame)
            self.assertGreater(face_score, center_score * 5.0)
            pipeline.close()

    def test_fixed_vcam_spec_is_not_restarted_for_requested_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AppConfig(enable_vcam=True, output_dir=Path(tmp))
            settings = StreamSettings(width=640, height=480, fps=30)
            pipeline = FramePipeline(cfg, settings)
            fake_camera = mock.MagicMock()
            fake_camera.device = "Test VCam"
            fake_cls = mock.MagicMock()
            fake_cls.output_spec.return_value = (1280, 720, 30)
            fake_cls.return_value = fake_camera
            with mock.patch("src.pipeline.VirtualCamera", fake_cls):
                pipeline._ensure_vcam(640, 480, 30)
                pipeline._ensure_vcam(1280, 720, 30)
                pipeline._ensure_vcam(1920, 1080, 60)
                self.assertEqual(fake_cls.call_count, 1)
                self.assertEqual(fake_cls.call_args.kwargs["width"], 1280)
                self.assertEqual(fake_cls.call_args.kwargs["height"], 720)
                self.assertEqual(fake_cls.call_args.kwargs["fps"], 30)
                self.assertEqual(pipeline._vcam_size, (1280, 720, 30))
                pipeline.close()
            fake_camera.close.assert_called_once()

    def test_preview_callback_and_deferred_jpeg(self):
        if cv2 is None or np is None:
            self.skipTest("opencv not available")
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AppConfig(enable_vcam=False, output_dir=Path(tmp))
            settings = StreamSettings(width=320, height=240)
            pipeline = FramePipeline(cfg, settings)
            seen_status: list[dict] = []

            def on_frame(raw: bytes, w: int, h: int) -> None:
                seen_status.append(pipeline.get_status())

            pipeline.on_rgb_frame = on_frame
            frame = np.full((240, 320, 3), 90, dtype=np.uint8)
            out = pipeline.process_bgr(frame.copy(), encode_preview=False)
            self.assertEqual(out, b"")
            self.assertEqual(len(seen_status), 1)
            self.assertEqual(seen_status[0]["total_frames"], 1)
            self.assertIsNone(pipeline.latest_jpeg)
            snap = pipeline.save_snapshot()
            decoded = cv2.imdecode(
                np.frombuffer(snap.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR
            )
            self.assertIsNotNone(decoded)
            self.assertEqual(decoded.shape[:2], (240, 320))
            pipeline.close()

    def test_face_box_is_drawn_only_in_preview(self):
        if cv2 is None or np is None:
            self.skipTest("opencv not available")
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AppConfig(enable_vcam=False, output_dir=Path(tmp))
            settings = StreamSettings(
                width=320,
                height=240,
                focus_mode="software_auto",
                focus_target="face",
            )
            pipeline = FramePipeline(cfg, settings)
            pipeline.set_manual_hardware_support(
                {"exposure": True, "balance": True, "focus": True}
            )
            preview_frames: list[tuple[bytes, int, int]] = []
            pipeline.on_rgb_frame = lambda raw, w, h: preview_frames.append((raw, w, h))
            frame = np.full((240, 320, 3), 128, dtype=np.uint8)
            with mock.patch.object(
                pipeline,
                "_detect_closest_face",
                return_value=(0.25, 0.25, 0.5, 0.5),
            ):
                out_jpeg = pipeline.process_bgr(frame.copy())
            self.assertEqual(len(preview_frames), 1)
            raw, w, h = preview_frames[0]
            preview = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3)
            green = (
                (preview[:, :, 1] > 200)
                & (preview[:, :, 0] < 80)
                & (preview[:, :, 2] < 80)
            )
            self.assertTrue(green[60, 80:241].any())
            self.assertTrue(green[180, 80:241].any())
            self.assertTrue(green[60:181, 80].any())
            self.assertTrue(green[60:181, 240].any())
            decoded = cv2.imdecode(
                np.frombuffer(out_jpeg, dtype=np.uint8), cv2.IMREAD_COLOR
            )
            self.assertFalse(
                (
                    (decoded[:, :, 1].astype(int) > 180)
                    & (decoded[:, :, 0].astype(int) < 100)
                    & (decoded[:, :, 2].astype(int) < 100)
                ).any()
            )
            pipeline.close()

    def test_face_target_setting_controls_detection(self):
        if cv2 is None or np is None:
            self.skipTest("opencv not available")
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AppConfig(enable_vcam=False, output_dir=Path(tmp))
            settings = StreamSettings(
                width=320,
                height=240,
                focus_mode="software_auto",
                focus_target="face",
            )
            pipeline = FramePipeline(cfg, settings)
            pipeline.set_manual_hardware_support(
                {"exposure": True, "balance": True, "focus": True}
            )
            frame = np.zeros((240, 320, 3), dtype=np.uint8)
            with mock.patch.object(
                pipeline,
                "_detect_closest_face",
                return_value=(0.1, 0.1, 0.3, 0.3),
            ) as detect:
                pipeline.process_bgr(frame.copy())
                self.assertEqual(detect.call_count, 1)
                self.assertEqual(pipeline.active_focus_target, "face")
                settings.update({"focus_target": "center"})
                pipeline.process_bgr(frame.copy())
                self.assertEqual(detect.call_count, 1)
                self.assertEqual(pipeline.active_focus_target, "center")
            pipeline.close()

    def test_software_focus_drives_hardware_only_when_supported(self):
        if cv2 is None or np is None:
            self.skipTest("opencv not available")
        with tempfile.TemporaryDirectory() as tmp:
            cfg = AppConfig(enable_vcam=False, output_dir=Path(tmp))
            settings = StreamSettings(
                width=320,
                height=240,
                focus_mode="software_auto",
            )
            pipeline = FramePipeline(cfg, settings)
            commands: list[float] = []
            pipeline.on_focus_command = commands.append
            frame = np.zeros((240, 320, 3), dtype=np.uint8)
            for y in range(0, 240, 20):
                for x in range(0, 320, 20):
                    if (x // 20 + y // 20) % 2 == 0:
                        frame[y : y + 20, x : x + 20] = 255
            pipeline.set_manual_hardware_support(
                {"exposure": True, "balance": True, "focus": True}
            )
            pipeline.process_bgr(frame.copy())
            self.assertEqual(commands, [0.0])
            pipeline.set_manual_hardware_support(
                {"exposure": True, "balance": True, "focus": False}
            )
            pipeline.process_bgr(frame.copy())
            self.assertEqual(commands, [0.0])
            pipeline.close()

    def test_overlay_shadow_matches_text_shape(self):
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
            shadow = rendered.max(axis=2) < 100
            wy, wx = np.where(white)
            sy, sx = np.where(shadow)
            self.assertGreater(len(wx), 0)
            self.assertGreater(len(sx), 0)
            self.assertGreaterEqual(int(sx.min()), int(wx.min()) - 1)
            self.assertGreaterEqual(int(sy.min()), int(wy.min()) - 1)
            self.assertLessEqual(int(sx.max()) - int(wx.max()), 3)
            self.assertLessEqual(int(sy.max()) - int(wy.max()), 3)
            pipeline.close()


if __name__ == "__main__":
    unittest.main()
