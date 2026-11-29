"""Simulate paired color-card readings from the reference and new instruments."""
from random import Random

CENTERS = ((43, 132, 145), (101, 156, 56), (168, 85, 52), (70, 92, 169))
NEW_INSTRUMENT_SHIFT = (6, -4, 3)


def clamp(channel):
    return min(255, max(0, channel))


def readings():
    random = Random(4402)
    for plate in range(1, 4):
        for number, center in enumerate(CENTERS, 1):
            base = [channel + random.randint(-4, 4) for channel in center]
            card = f"CARD-{plate}{number}"
            yield {"card": card, "plate": f"PLATE-{plate}", "instrument": "reference", "rgb": base}
            shifted = [clamp(channel + gain + random.randint(-1, 1))
                       for channel, gain in zip(base, NEW_INSTRUMENT_SHIFT)]
            yield {"card": card, "plate": f"PLATE-{plate}", "instrument": "new", "rgb": shifted}
