"""Contrast-detect software focus controller for cameras with hardware focus control."""

from __future__ import annotations

FOCUS_MIN = 0.0
FOCUS_MAX = 100.0


def _clamp(value: float) -> float:
    return max(FOCUS_MIN, min(FOCUS_MAX, float(value)))


class SoftwareFocusController:
    """Sweeps and refines lens focus position using frame sharpness feedback."""

    SETTLE_FRAMES = 3
    SETTLE_SECONDS = 0.6
    SWEEP_POSITIONS: tuple[float, ...] = (
        0.0,
        12.5,
        25.0,
        37.5,
        50.0,
        62.5,
        75.0,
        87.5,
        100.0,
    )
    REFINE_OFFSETS: tuple[float, ...] = (-6.25, -3.125, 0.0, 3.125, 6.25)
    TRACK_DROP_RATIO = 0.8
    LOW_FRAMES_BEFORE_SEARCH = 8

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._phase = "idle"
        self._position = 50.0
        self._candidates: list[float] = []
        self._candidate_index = 0
        self._best_pos = 50.0
        self._best_score = -1.0
        self._reference_score = 0.0
        self._low_frames = 0
        self._frames_left = 0
        self._settle_until: float | None = None

    @property
    def phase(self) -> str:
        return self._phase

    @property
    def position(self) -> float:
        return self._position

    def update(self, score: float, now: float | None = None) -> float | None:
        if now is None:
            if self._frames_left > 0:
                self._frames_left -= 1
                return None
        elif self._settle_until is not None:
            if now < self._settle_until:
                return None
            self._settle_until = None
        if self._phase == "idle":
            return self._start_search(now)
        if self._phase in ("sweep", "refine"):
            return self._measure_search(score, now)
        if self._phase == "track":
            return self._track(score, now)
        return None

    def _start_search(self, now: float | None) -> float:
        self._phase = "sweep"
        self._candidates = list(self.SWEEP_POSITIONS)
        self._candidate_index = 0
        self._best_pos = self._position
        self._best_score = -1.0
        self._low_frames = 0
        return self._issue(self._candidates[0], now)

    def _issue(self, position: float, now: float | None) -> float:
        self._position = round(_clamp(position), 3)
        if now is None:
            self._frames_left = self.SETTLE_FRAMES
            self._settle_until = None
        else:
            self._frames_left = 0
            self._settle_until = now + self.SETTLE_SECONDS
        return self._position

    def _measure_search(self, score: float, now: float | None) -> float | None:
        position = self._candidates[self._candidate_index]
        if score > self._best_score:
            self._best_score = score
            self._best_pos = position
        if self._candidate_index + 1 < len(self._candidates):
            self._candidate_index += 1
            return self._issue(self._candidates[self._candidate_index], now)
        if self._phase == "sweep":
            best = self._best_pos
            self._phase = "refine"
            self._candidates = sorted(
                {round(_clamp(best + offset), 3) for offset in self.REFINE_OFFSETS}
            )
            self._candidate_index = 0
            return self._issue(self._candidates[0], now)
        self._phase = "track"
        self._reference_score = max(self._best_score, 0.0)
        self._low_frames = 0
        return self._issue(self._best_pos, now)

    def _track(self, score: float, now: float | None) -> float | None:
        if score >= self._reference_score * self.TRACK_DROP_RATIO:
            self._low_frames = 0
            if score > self._reference_score:
                self._reference_score = score
            else:
                self._reference_score = self._reference_score * 0.95 + score * 0.05
            return None
        self._low_frames += 1
        if self._low_frames >= self.LOW_FRAMES_BEFORE_SEARCH:
            return self._start_search(now)
        return None
