"""STT engine selection from *measured* latency/accuracy records.

Engines are not chosen by reputation: each candidate carries recorded
measurements, and selection scores accuracy against latency under explicit
constraints, so a slow-but-accurate engine can be rejected for live use.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from typing import Iterable, Optional


@dataclass
class EngineRecord:
    name: str
    latency_ms: list[float] = field(default_factory=list)
    accuracy: list[float] = field(default_factory=list)  # 0..1 per sample

    def record(self, latency_ms: float, accuracy: float) -> None:
        if latency_ms < 0:
            raise ValueError("latency_ms must be >= 0")
        if not 0.0 <= accuracy <= 1.0:
            raise ValueError("accuracy must be within [0, 1]")
        self.latency_ms.append(float(latency_ms))
        self.accuracy.append(float(accuracy))

    @property
    def mean_latency_ms(self) -> Optional[float]:
        return statistics.fmean(self.latency_ms) if self.latency_ms else None

    @property
    def p95_latency_ms(self) -> Optional[float]:
        if not self.latency_ms:
            return None
        ordered = sorted(self.latency_ms)
        index = min(len(ordered) - 1, int(0.95 * len(ordered)))
        return ordered[index]

    @property
    def mean_accuracy(self) -> Optional[float]:
        return statistics.fmean(self.accuracy) if self.accuracy else None

    def score(self, *, latency_weight: float = 0.4) -> Optional[float]:
        """Accuracy minus a latency penalty (1s of latency ~= 0.4 accuracy)."""
        if self.mean_latency_ms is None or self.mean_accuracy is None:
            return None
        return self.mean_accuracy - latency_weight * (self.mean_latency_ms / 1000.0)


def select_stt_engine(
    records: Iterable[EngineRecord],
    *,
    max_p95_latency_ms: Optional[float] = None,
    min_accuracy: Optional[float] = None,
    latency_weight: float = 0.4,
) -> Optional[EngineRecord]:
    """Best measured engine under the constraints, or None if none qualify.

    Unmeasured engines never win: with no data there is no honest choice.
    """
    candidates = []
    for record in records:
        score = record.score(latency_weight=latency_weight)
        if score is None:
            continue
        if max_p95_latency_ms is not None and (
                record.p95_latency_ms or 0) > max_p95_latency_ms:
            continue
        if min_accuracy is not None and (record.mean_accuracy or 0) < min_accuracy:
            continue
        candidates.append((score, record))
    if not candidates:
        return None
    return max(candidates, key=lambda pair: pair[0])[1]
