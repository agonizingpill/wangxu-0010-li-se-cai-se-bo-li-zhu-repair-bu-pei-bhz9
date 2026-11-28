"""Predict post-setting Lab using inverse-distance KNN and grouped validation."""
from collections import Counter
import hashlib
import json
from statistics import fmean

from sklearn.model_selection import GroupKFold
from sklearn.neighbors import KNeighborsRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from core.errors import DomainError
from domain.lab import delta_e, from_row

NEIGHBORS = 5
FOLDS = 3
MAX_VALIDATION_DELTA = 6.0
MAX_CANDIDATE_DELTA = 8.0


def feature(row):
    return (*from_row(row, "dry"), row["reflection_pct"])


def model():
    return make_pipeline(StandardScaler(), KNeighborsRegressor(n_neighbors=NEIGHBORS, weights="distance"))


def train(rows):
    panel_counts = Counter(row["panel"] for row in rows)
    selected = [row for row in rows if panel_counts[row["panel"]] >= 5]
    if len({row["panel"] for row in selected}) < FOLDS:
        raise DomainError(409, "At least three panels with five observations each are required")

    vectors = [feature(row) for row in selected]
    targets = [from_row(row, "set") for row in selected]
    panels = [row["panel"] for row in selected]
    validation = []
    for train_ids, test_ids in GroupKFold(FOLDS).split(vectors, targets, panels):
        estimate = model().fit([vectors[idx] for idx in train_ids], [targets[idx] for idx in train_ids])
        predicted = estimate.predict([vectors[idx] for idx in test_ids])
        delta = fmean(delta_e(targets[idx], result) for idx, result in zip(test_ids, predicted))
        validation.append({
            "held_out_panels": sorted({panels[idx] for idx in test_ids}),
            "mean_delta_e76": round(delta, 4),
        })
    overall = fmean(fold["mean_delta_e76"] for fold in validation)
    digest = hashlib.sha256(json.dumps(
        [(row["code"], row["panel"], values, target) for row, values, target in zip(selected, vectors, targets)],
        separators=(",", ":"),
    ).encode()).hexdigest()
    return model().fit(vectors, targets), {
        "model": "distance-weighted KNN",
        "neighbors": NEIGHBORS,
        "samples": len(selected),
        "feature_names": ["L-star", "a-star", "b-star", "reflection_pct"],
        "reference_sha256": digest,
        "validation": validation,
        "mean_delta_e76": round(overall, 4),
        "within_validation_threshold": overall <= MAX_VALIDATION_DELTA,
    }
