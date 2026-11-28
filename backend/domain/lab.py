"""D65 sRGB to Lab conversion and Euclidean delta E (1976)."""
from math import dist
from typing import Sequence

D65 = (0.95047, 1.0, 1.08883)
SRGB_TO_XYZ = (
    (0.4124564, 0.3575761, 0.1804375),
    (0.2126729, 0.7151522, 0.0721750),
    (0.0193339, 0.1191920, 0.9503041),
)


def linear(channel: int) -> float:
    value = channel / 255
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def lab_piece(value: float) -> float:
    delta = 6 / 29
    return value ** (1 / 3) if value > delta ** 3 else value / (3 * delta ** 2) + 4 / 29


def to_lab(rgb: Sequence[int]) -> tuple[float, float, float]:
    vector = tuple(linear(channel) for channel in rgb)
    x, y, z = (
        lab_piece(sum(weight * channel for weight, channel in zip(row, vector)) / white)
        for row, white in zip(SRGB_TO_XYZ, D65)
    )
    return (116 * y - 16, 500 * (x - y), 200 * (y - z))


def from_row(row: dict, prefix: str):
    return to_lab(tuple(row[f"{prefix}_{channel}"] for channel in "rgb"))


def delta_e(left, right):
    return dist(left, right)
