"""Unit tests for the cross-instrument conversion math and bead decisions."""
from random import Random
from statistics import fmean

import pytest

from domain.calibration import (apply_conversion, bead_dry_lab, fit_conversion,
                                holdout_evaluation)
from domain.demo_calibration import NEW_INSTRUMENT_SHIFT, readings
from domain.estimator import MAX_VALIDATION_DELTA
from domain.lab import delta_e, to_lab


def shifted_pairs(shift=(6, -4, 3), plates=4, cards=5, seed=99):
    random = Random(seed)
    result = {}
    for plate in range(plates):
        pairs = []
        for _ in range(cards):
            ref_rgb = [random.randint(30, 220) for _ in range(3)]
            new_rgb = [min(255, max(0, channel + gain + random.randint(-1, 1)))
                       for channel, gain in zip(ref_rgb, shift)]
            pairs.append((to_lab(new_rgb), to_lab(ref_rgb)))
        result[f"P{plate}"] = pairs
    return result


def test_fit_then_apply_recovers_reference_color():
    plates = shifted_pairs()
    conversion = fit_conversion([pair for pairs in plates.values() for pair in pairs])
    errors = [delta_e(apply_conversion(conversion, new), ref)
              for pairs in plates.values() for new, ref in pairs]
    raw = [delta_e(new, ref) for pairs in plates.values() for new, ref in pairs]
    assert fmean(errors) < 2.0
    assert fmean(errors) < fmean(raw) / 3


def test_raw_new_instrument_reading_is_biased_without_conversion():
    plates = shifted_pairs()
    raw = [delta_e(new, ref) for pairs in plates.values() for new, ref in pairs]
    assert fmean(raw) > 3.0


def test_holdout_evaluation_stays_within_original_verification_line():
    folds, overall = holdout_evaluation(shifted_pairs())
    assert len(folds) == 4
    assert all(fold["cards"] == 5 for fold in folds)
    assert overall < MAX_VALIDATION_DELTA


def test_holdout_flags_an_inconsistent_instrument():
    plates = shifted_pairs()
    plates["P3"] = [(new, (ref[0] + 25, ref[1], ref[2])) for new, ref in plates["P3"]]
    _, overall = holdout_evaluation(plates)
    assert overall > MAX_VALIDATION_DELTA


def test_fit_handles_degenerate_channel():
    pairs = [((50.0, 10.0, -5.0), (52.0, 12.0, -3.0)),
             ((50.0, 20.0, 5.0), (52.0, 22.0, 7.0))]
    conversion = fit_conversion(pairs)
    assert apply_conversion(conversion, (50.0, 15.0, 0.0)) == pytest.approx((52.0, 17.0, 2.0))


def make_bead(code, instrument, batch, rgb=(43, 132, 145)):
    return {"code": code, "instrument": instrument, "calibration_batch": batch,
            "dry_r": rgb[0], "dry_g": rgb[1], "dry_b": rgb[2], "reflection_pct": 32.0}


def test_reference_bead_compares_directly():
    dry_lab, calibration = bead_dry_lab(make_bead("B1", "reference", None), {})
    assert dry_lab == to_lab((43, 132, 145))
    assert calibration == {"instrument": "reference", "batch": None, "applied": False}


def test_new_bead_uses_its_registration_batch():
    plates = shifted_pairs()
    conversion = fit_conversion([pair for pairs in plates.values() for pair in pairs])
    conversions = {"CAL-1": conversion, "CAL-2": fit_conversion([pair for pairs in shifted_pairs(shift=(2, 2, 2)).values() for pair in pairs])}
    shifted_rgb = [43 + 6, 132 - 4, 145 + 3]
    dry_lab, calibration = bead_dry_lab(make_bead("B2", "new", "CAL-1", shifted_rgb), conversions)
    assert calibration == {"instrument": "new", "batch": "CAL-1", "applied": True}
    assert delta_e(dry_lab, to_lab((43, 132, 145))) < 2.0


def test_new_bead_without_enabled_batch_is_skipped():
    dry_lab, calibration = bead_dry_lab(make_bead("B3", "new", "CAL-9"), {})
    assert dry_lab is None
    assert calibration == {"instrument": "new", "batch": "CAL-9", "applied": False}


def test_same_batch_decision_is_uniform_within_one_snapshot():
    plates = shifted_pairs()
    conversions = {"CAL-1": fit_conversion([pair for pairs in plates.values() for pair in pairs])}
    beads = [make_bead(f"B{n}", "new", "CAL-1") for n in range(4)]
    beads += [make_bead("B9", "new", "CAL-2")]
    decisions = [bead_dry_lab(bead, conversions)[1]["applied"] for bead in beads]
    assert decisions == [True, True, True, True, False]


def test_demo_seed_calibration_would_pass_verification_line():
    plates = {}
    for reading in readings():
        plates.setdefault(reading["plate"], {}).setdefault(reading["card"], {})[reading["instrument"]] = reading["rgb"]
    pairs = {}
    for plate, cards in plates.items():
        pairs[plate] = [(to_lab(rgb["new"]), to_lab(rgb["reference"])) for rgb in cards.values()]
    assert len(pairs) >= 3 and all(len(p) >= 3 for p in pairs.values())
    _, overall = holdout_evaluation(pairs)
    assert overall < MAX_VALIDATION_DELTA
    assert len(NEW_INSTRUMENT_SHIFT) == 3
