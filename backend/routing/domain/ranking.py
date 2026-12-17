"""Route scoring and recommendation. Pure functions.

Each checkpoint covers the miles from itself to the next checkpoint (`segment_miles`).
Ranking keys, lower is better (No Travel miles first, then the brief's order):
    no_travel_miles, severe_miles, high_miles, avg_risk, duration
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .risk import Risk

LEVELS = ("low", "moderate", "high", "severe", "no_travel")


@dataclass(frozen=True)
class ScoredSegment:
    risk: Risk | None  # None = no forecast data for this checkpoint
    miles: float


@dataclass
class RouteScore:
    miles_by_level: dict[str, float] = field(default_factory=dict)
    no_data_miles: float = 0.0
    avg_risk: float = 0.0
    max_risk: Risk = Risk.LOW
    duration_s: float = 0.0

    @property
    def drivable(self) -> bool:
        return self.miles_by_level.get("no_travel", 0.0) == 0.0

    def key(self) -> tuple:
        m = self.miles_by_level
        return (
            round(m.get("no_travel", 0.0), 1),
            round(m.get("severe", 0.0), 1),
            round(m.get("high", 0.0), 1),
            round(self.avg_risk, 2),
            round(self.duration_s),
        )


def score_route(segments: list[ScoredSegment], duration_s: float) -> RouteScore:
    miles = {name: 0.0 for name in LEVELS}
    no_data = 0.0
    weighted = 0.0
    known = 0.0
    worst = Risk.LOW
    for seg in segments:
        if seg.risk is None:
            no_data += seg.miles
            continue
        miles[seg.risk.label] += seg.miles
        weighted += int(seg.risk) * seg.miles
        known += seg.miles
        worst = max(worst, seg.risk)
    return RouteScore(
        miles_by_level=miles,
        no_data_miles=no_data,
        avg_risk=weighted / known if known else 0.0,
        max_risk=worst,
        duration_s=duration_s,
    )


def rank_routes(scores: dict[str, RouteScore]) -> list[str]:
    """Route ids, best first. Ties on every key keep the input order."""
    return sorted(scores, key=lambda rid: scores[rid].key())


def explain(scores: dict[str, RouteScore]) -> str:
    """Why the winner won, in ranking order.

    Walks the criteria and mentions each one on which at least one other route is worse, until
    one separates the winner from the runner-up.
    """
    order = rank_routes(scores)
    if len(order) == 1:
        return "Only one route available."
    best = scores[order[0]].key()
    others = [scores[r].key() for r in order[1:]]
    clauses = []
    for i, value in enumerate(best):
        worse = [k[i] for k in others if k[i] != value]
        if worse:
            clauses.append(_clause(i, value, min(worse)))
        if others[0][i] != value:
            break
    if not clauses:
        return "Routes are equivalent on every criterion; the first was chosen."
    text = ", then ".join(clauses)
    return text[0].upper() + text[1:] + "."


def _clause(i: int, a: float, b: float) -> str:
    if i == 0:
        return f"least No Travel exposure ({a:g} mi vs {b:g} mi)"
    if i == 1:
        return f"fewest Severe miles ({a:g} vs {b:g})"
    if i == 2:
        return f"fewest High miles ({a:g} vs {b:g})"
    if i == 3:
        return f"lowest average risk ({a:.2f} vs {b:.2f})"
    return f"shortest travel time ({a / 60:.0f} min vs {b / 60:.0f} min)"