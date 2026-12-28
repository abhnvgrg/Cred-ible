"""The score. Everyone starts at 300 and five habits earn the other 600 points.

Each habit earns points along one straight line, from none to all, so a better habit
never costs points and the points on screen always add up to the score. The line ends
and points live in scorecard.json, which training/train.py writes.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
from math import exp
from pathlib import Path

from .schemas import CashFlowSignal
from .score_bands import SCORE_MIN

SCORECARD_PATH = Path(__file__).with_name("scorecard.json")


@dataclass(frozen=True)
class Signal:
    key: str
    group: str
    zero_at: float
    full_at: float
    points: int
    average: int

    def share(self, value: float) -> float:
        return min(1.0, max(0.0, (value - self.zero_at) / (self.full_at - self.zero_at)))


@dataclass(frozen=True)
class Earned:
    signal: Signal
    value: float | None
    points: int

    @property
    def lost(self) -> int:
        return self.signal.points - self.points


@dataclass(frozen=True)
class Scored:
    score: int
    signals: tuple[Earned, ...]

    @property
    def missing(self) -> tuple[str, ...]:
        return tuple(earned.signal.key for earned in self.signals if earned.value is None)


@dataclass(frozen=True)
class Scorecard:
    signals: tuple[Signal, ...]
    odds_base: float
    odds_per_point: float
    loan_base: float
    loan_per_income_share: float
    trained_on: dict[str, object]

    @classmethod
    def from_dict(cls, data: dict) -> Scorecard:
        return cls(
            signals=tuple(Signal(key=key, **signal) for key, signal in data["signals"].items()),
            odds_base=data["odds"]["base"],
            odds_per_point=data["odds"]["per_point"],
            loan_base=data["loan_size"]["base"],
            loan_per_income_share=data["loan_size"]["per_income_share"],
            trained_on=data["trained_on"],
        )

    def score(self, flow: CashFlowSignal) -> Scored:
        earned = []
        for signal in self.signals:
            value = getattr(flow, signal.key)
            # Something the statement does not show earns what the average borrower earned.
            points = signal.average if value is None else round(signal.points * signal.share(value))
            earned.append(Earned(signal, value, points))
        return Scored(SCORE_MIN + sum(item.points for item in earned), tuple(earned))

    def paid_odds(self, score: float) -> float:
        """Log odds of paying back on time."""
        return self.odds_base + self.odds_per_point * (score - SCORE_MIN)

    def miss_rate(self, score: float) -> float:
        """Share of the training borrowers with this score who missed payments."""
        return 1 / (1 + exp(self.paid_odds(score)))

    def miss_rate_with_loan(self, score: float, income_share: float) -> float:
        """The same, for a loan whose monthly payment takes this share of income."""
        return 1 / (1 + exp(self.paid_odds(score) + self.loan_base - self.loan_per_income_share * income_share))


@lru_cache(maxsize=1)
def load_scorecard() -> Scorecard:
    return Scorecard.from_dict(json.loads(SCORECARD_PATH.read_text(encoding="utf-8")))
