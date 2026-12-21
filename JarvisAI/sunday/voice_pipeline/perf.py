"""Performance baseline recorder: measure first, then detect regressions."""

from __future__ import annotations

import json
import statistics
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional, Union


class PerformanceRecorder:
    def __init__(self) -> None:
        self._samples: dict[str, list[float]] = {}

    def record(self, name: str, duration_ms: float) -> None:
        if duration_ms < 0:
            raise ValueError("duration_ms must be >= 0")
        self._samples.setdefault(name, []).append(float(duration_ms))

    @contextmanager
    def measure(self, name: str) -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            self.record(name, (time.perf_counter() - start) * 1000.0)

    def baseline(self, name: str) -> Optional[dict[str, float]]:
        samples = self._samples.get(name)
        if not samples:
            return None
        ordered = sorted(samples)
        return {
            "count": float(len(samples)),
            "mean_ms": statistics.fmean(samples),
            "p50_ms": statistics.median(samples),
            "p95_ms": ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))],
            "max_ms": ordered[-1],
        }

    def compare(self, name: str, current_ms: float, *, tolerance: float = 0.2) -> dict:
        """Compare a new measurement with the recorded baseline mean."""
        base = self.baseline(name)
        if base is None:
            return {"name": name, "status": "no_baseline", "current_ms": current_ms}
        limit = base["mean_ms"] * (1.0 + tolerance)
        return {
            "name": name,
            "status": "regression" if current_ms > limit else "ok",
            "current_ms": current_ms,
            "baseline_mean_ms": base["mean_ms"],
            "limit_ms": limit,
        }

    def report(self) -> dict[str, dict[str, float]]:
        return {name: self.baseline(name) or {} for name in sorted(self._samples)}

    def save(self, path: Union[str, Path]) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self._samples, indent=2), encoding="utf-8")
        return target

    @classmethod
    def load(cls, path: Union[str, Path]) -> "PerformanceRecorder":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        recorder = cls()
        for name, samples in data.items():
            for sample in samples:
                recorder.record(name, float(sample))
        return recorder
