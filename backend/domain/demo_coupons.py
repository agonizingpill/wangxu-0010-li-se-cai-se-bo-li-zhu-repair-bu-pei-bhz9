"""Simulate instrument readings and dry mock-set shifts for four palette families."""
from random import Random

from domain.contracts import Medium, SampleIn

PALETTE = (
    ((43, 132, 145), (-3, -4, -3), 32),
    ((101, 156, 56), (-2, -5, -4), 42),
    ((168, 85, 52), (-2, -3, -2), 24),
    ((70, 92, 169), (-3, -2, -3), 36),
)


def coupons():
    random = Random(7711)
    for panel in range(1, 6):
        for number, (center, shift, reflection) in enumerate(PALETTE, 1):
            for sample in range(1, 5):
                raw = [channel + random.randint(-5, 5) for channel in center]
                cured = [channel + gain + random.randint(-1, 1) for channel, gain in zip(raw, shift)]
                yield SampleIn(
                    code=f"TEST-{panel}-{number}{sample}", panel=f"MOCK-{panel}", medium=Medium.CLEAR,
                    dry_rgb=raw, cured_rgb=cured, reflection_pct=reflection + random.uniform(-4, 4),
                )
