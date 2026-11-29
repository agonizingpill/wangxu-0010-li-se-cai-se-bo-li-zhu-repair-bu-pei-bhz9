"""Pair two-instrument card readings and freeze the cross-instrument conversion.

The reference instrument produced every archived reading, so beads measured by
the new instrument are biased in direct comparison. Each calibration batch
collects color-card readings from both instruments, paired on (batch, card)
whenever the late counterpart arrives. Enabling a batch learns a per-channel
CIELAB scale/offset from the pairs, requires the leave-one-plate-out mean
delta E to stay within the original verification line, then freezes the
conversion in the same transaction so a concurrent match run either applies
the batch to every bead registered under it or skips the batch entirely.
"""
from statistics import fmean

from fastapi import APIRouter, Depends
from psycopg.types.json import Jsonb

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain.contracts import CalibrationBatchIn, Instrument, ReadingsIn
from domain.estimator import MAX_VALIDATION_DELTA
from domain.lab import delta_e, from_row, to_lab

router = APIRouter(prefix="/calibration-batches", tags=["Instrument calibration"])

MIN_PLATES = 3
MIN_CARDS_PER_PLATE = 3
BATCH_FIELDS = "code,note,status,conversion,validation,created_at,enabled_at"


def fit_conversion(pairs):
    """Learn per-channel CIELAB scale/offset from (new_lab, reference_lab) pairs."""
    scale, offset = [], []
    for channel in range(3):
        readings = [(pair[0][channel], pair[1][channel]) for pair in pairs]
        mean_new = fmean(new for new, _ in readings)
        mean_ref = fmean(ref for _, ref in readings)
        variance = fmean((new - mean_new) ** 2 for new, _ in readings)
        if variance < 1e-9:
            gain = 1.0
        else:
            gain = fmean((new - mean_new) * (ref - mean_ref) for new, ref in readings) / variance
        scale.append(round(gain, 6))
        offset.append(round(mean_ref - gain * mean_new, 6))
    return {"space": "cielab", "scale": scale, "offset": offset}


def apply_conversion(conversion, lab):
    return tuple(gain * value + shift
                 for gain, shift, value in zip(conversion["scale"], conversion["offset"], lab))


def holdout_evaluation(plates):
    """Leave one whole plate out per fold and average the card-level delta E."""
    folds = []
    for plate in sorted(plates):
        trained = fit_conversion(
            [pair for held_out, pairs in plates.items() if held_out != plate for pair in pairs])
        deltas = [delta_e(apply_conversion(trained, new), ref) for new, ref in plates[plate]]
        folds.append({"held_out_plate": plate, "cards": len(deltas),
                      "mean_delta_e76": round(fmean(deltas), 4)})
    return folds, round(fmean(fold["mean_delta_e76"] for fold in folds), 4)


def enabled_conversions(conn):
    """Snapshot the frozen conversions in one read.

    A match run calls this once, so a batch enabled concurrently is either
    visible for every bead registered under it or skipped for the whole batch.
    """
    rows = conn.execute(
        "SELECT code,conversion FROM calibration_batches WHERE status='enabled'").fetchall()
    return {row["code"]: row["conversion"] for row in rows}


def bead_dry_lab(bead, conversions):
    """Resolve a bead's dry Lab and the calibration trail for the match evidence.

    Reference-instrument beads compare as usual. New-instrument beads keep the
    batch recorded at registration; when that batch is not enabled in this
    run's snapshot the bead is skipped (dry_lab None) rather than compared raw.
    """
    calibration = {"instrument": bead["instrument"], "batch": bead["calibration_batch"],
                   "applied": False}
    if bead["instrument"] == Instrument.REFERENCE:
        calibration["batch"] = None
        return from_row(bead, "dry"), calibration
    conversion = conversions.get(bead["calibration_batch"])
    if conversion is None:
        return None, calibration
    calibration["applied"] = True
    return apply_conversion(conversion, from_row(bead, "dry")), calibration


def learn_and_enable(conn, code):
    batch = conn.execute(
        "SELECT * FROM calibration_batches WHERE code=%s FOR UPDATE", (code,)).fetchone()
    if batch is None:
        raise DomainError(404, "Calibration batch not found")
    if batch["status"] == "enabled":
        raise DomainError(409, "Calibration batch is already enabled and its conversion is frozen")
    rows = conn.execute("""
        SELECT r.card,r.plate,r.r AS ref_r,r.g AS ref_g,r.b AS ref_b,
               n.r AS new_r,n.g AS new_g,n.b AS new_b
        FROM calibration_cards r
        JOIN calibration_cards n ON n.batch=r.batch AND n.card=r.card AND n.instrument='new'
        WHERE r.batch=%s AND r.instrument='reference' ORDER BY r.plate,r.card
        """, (code,)).fetchall()
    plates = {}
    for row in rows:
        pair = (to_lab((row["new_r"], row["new_g"], row["new_b"])),
                to_lab((row["ref_r"], row["ref_g"], row["ref_b"])))
        plates.setdefault(row["plate"], []).append(pair)
    if len(plates) < MIN_PLATES or any(len(pairs) < MIN_CARDS_PER_PLATE for pairs in plates.values()):
        raise DomainError(409, "Paired readings require at least three plates with three cards each")
    folds, overall = holdout_evaluation(plates)
    if overall > MAX_VALIDATION_DELTA:
        raise DomainError(
            409, "Held-out plate mean color difference exceeds the original verification line")
    unpaired = conn.execute("""
        SELECT count(*) AS unpaired FROM calibration_cards c
        WHERE c.batch=%s AND NOT EXISTS(
            SELECT 1 FROM calibration_cards o
            WHERE o.batch=c.batch AND o.card=c.card AND o.instrument<>c.instrument)
        """, (code,)).fetchone()["unpaired"]
    conversion = fit_conversion([pair for pairs in plates.values() for pair in pairs])
    validation = {"method": "leave-one-plate-out",
                  "paired_cards": sum(len(pairs) for pairs in plates.values()),
                  "unpaired_readings": unpaired, "folds": folds, "mean_delta_e76": overall,
                  "verification_line": MAX_VALIDATION_DELTA, "within_verification_line": True}
    return conn.execute(f"""
        UPDATE calibration_batches SET status='enabled',conversion=%s,validation=%s,enabled_at=now()
        WHERE code=%s RETURNING {BATCH_FIELDS}
        """, (Jsonb(conversion), Jsonb(validation), code)).fetchone()


def get_batch(conn, code, *, lock=False):
    row = conn.execute("SELECT * FROM calibration_batches WHERE code=%s" + (" FOR UPDATE" if lock else ""),
                       (code,)).fetchone()
    if row is None:
        raise DomainError(404, "Calibration batch not found")
    return row


@router.post("", status_code=201)
def create_batch(body: CalibrationBatchIn, _actor=Depends(allow("admin"))):
    with transaction() as conn:
        return conn.execute(f"""
            INSERT INTO calibration_batches(code,note) VALUES (%s,%s) RETURNING {BATCH_FIELDS}
            """, (body.code, body.note)).fetchone()


@router.post("/{code}/readings", status_code=201)
def submit_readings(code: str, body: ReadingsIn, _actor=Depends(allow("admin"))):
    with transaction() as conn:
        batch = get_batch(conn, code, lock=True)
        if batch["status"] != "collecting":
            raise DomainError(409, "Calibration batch is enabled and its readings are frozen")
        seen_pairs = set()
        plates_by_card = {}
        for reading in body.readings:
            key = (reading.card, reading.instrument)
            if key in seen_pairs:
                raise DomainError(409, "Same card and instrument appears twice in this submission")
            seen_pairs.add(key)
            if plates_by_card.setdefault(reading.card, reading.plate) != reading.plate:
                raise DomainError(409, "Card is recorded on a different plate in this submission")
        for reading in body.readings:
            existing = conn.execute("""
                SELECT plate FROM calibration_cards WHERE batch=%s AND card=%s LIMIT 1
                """, (code, reading.card)).fetchone()
            if existing and existing["plate"] != reading.plate:
                raise DomainError(409, "Card is already recorded on a different plate in this batch")
            conn.execute("""
                INSERT INTO calibration_cards(batch,card,plate,instrument,r,g,b)
                VALUES (%s,%s,%s,%s,%s,%s,%s)
                """, (code, reading.card, reading.plate, reading.instrument.value, *reading.rgb))
        return pairing_status(conn, code)


def pairing_status(conn, code):
    row = conn.execute("""
        SELECT (SELECT count(*) FROM calibration_cards WHERE batch=%s) AS readings,
               count(*) AS cards,
               count(*) FILTER (WHERE paired) AS paired_cards,
               count(DISTINCT plate) AS plates
        FROM (
            SELECT card,plate,bool_or(instrument='reference') AND bool_or(instrument='new') AS paired
            FROM calibration_cards WHERE batch=%s GROUP BY card,plate
        ) cards
        """, (code, code)).fetchone()
    return {"batch": code, **row}


@router.get("")
def batches(_actor=Depends(allow())):
    with transaction() as conn:
        rows = conn.execute(f"""
            SELECT {BATCH_FIELDS} FROM calibration_batches ORDER BY created_at DESC,code DESC
            """).fetchall()
        return {"batches": rows}


@router.get("/{code}")
def batch_detail(code: str, _actor=Depends(allow())):
    with transaction() as conn:
        batch = get_batch(conn, code)
        cards = conn.execute("""
            SELECT card,plate,
                   MAX(r) FILTER (WHERE instrument='reference') AS reference_r,
                   MAX(g) FILTER (WHERE instrument='reference') AS reference_g,
                   MAX(b) FILTER (WHERE instrument='reference') AS reference_b,
                   MAX(r) FILTER (WHERE instrument='new') AS new_r,
                   MAX(g) FILTER (WHERE instrument='new') AS new_g,
                   MAX(b) FILTER (WHERE instrument='new') AS new_b
            FROM calibration_cards WHERE batch=%s GROUP BY card,plate ORDER BY plate,card
            """, (code,)).fetchall()
        return {**batch, "cards": cards}


@router.post("/{code}/enable")
def enable(code: str, _actor=Depends(allow("admin"))):
    with transaction() as conn:
        return learn_and_enable(conn, code)
