import unittest

from src.focus import SoftwareFocusController


def _score(position: float, peak: float) -> float:
    return max(0.05, 1.0 - abs(position - peak) / 100.0)


def _run(controller: SoftwareFocusController, peak: float, frames: int) -> list[float]:
    commands: list[float] = []
    for _ in range(frames):
        command = controller.update(_score(controller.position, peak))
        if command is not None:
            commands.append(command)
    return commands


class TestSoftwareFocusController(unittest.TestCase):
    def test_sweeps_refines_and_converges_on_peak(self):
        controller = SoftwareFocusController()
        commands = _run(controller, 37.5, 140)
        self.assertGreater(len(commands), 4)
        self.assertEqual(controller.phase, "track")
        self.assertAlmostEqual(controller.position, 37.5, delta=4.0)
        self.assertLessEqual(commands[0], 0.0)

    def test_rescans_when_sharpness_drops(self):
        controller = SoftwareFocusController()
        _run(controller, 25.0, 140)
        self.assertAlmostEqual(controller.position, 25.0, delta=4.0)
        commands = _run(controller, 75.0, 220)
        self.assertGreater(len(commands), 4)
        self.assertEqual(controller.phase, "track")
        self.assertAlmostEqual(controller.position, 75.0, delta=4.0)

    def test_reset_returns_to_idle(self):
        controller = SoftwareFocusController()
        _run(controller, 50.0, 20)
        self.assertNotEqual(controller.phase, "idle")
        controller.reset()
        self.assertEqual(controller.phase, "idle")
        self.assertEqual(controller.position, 50.0)


if __name__ == "__main__":
    unittest.main()
