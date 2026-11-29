"""Queue optical matching and preserve the size/color shortlist for approval."""
from fastapi import APIRouter, Depends
from psycopg.types.json import Jsonb

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from core.jobs import enqueue
from domain.calibration import bead_dry_lab, enabled_conversions
from domain.contracts import MatchIn
from domain.coupons import samples
from domain.estimator import MAX_CANDIDATE_DELTA, train
from domain.intake import get_socket
from domain.lab import delta_e, from_row
from domain.stock import inventory, physical_fit

router = APIRouter(tags=["Candidate matching"])


def load_match(conn, socket, job=None):
    row = conn.execute("""
        SELECT job_id,socket,medium,evidence,scored_at FROM repair_matches
        WHERE socket=%s AND (%s::bigint IS NULL OR job_id=%s) ORDER BY job_id DESC LIMIT 1
        """, (socket, job, job)).fetchone()
    if row is None:
        raise DomainError(404, "Completed match for this socket not found")
    return row


@router.post("/sockets/{socket}/match", status_code=202)
def enqueue_match(socket: str, body: MatchIn, _actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        get_socket(conn, socket, lock=True)
        queued = conn.execute("""
            SELECT id,kind,status,payload FROM jobs
            WHERE kind='bead_match' AND status='queued' AND payload->>'socket'=%s
            """, (socket,)).fetchone()
        if queued:
            if queued["payload"]["medium"] != body.medium:
                raise DomainError(409, "A different mock medium is already queued for this socket")
            queued.pop("payload")
            return queued
        return enqueue(conn, "bead_match", {"socket": socket, "medium": body.medium.value})


@router.get("/sockets/{socket}/match")
def score(socket: str, _actor=Depends(allow())):
    with transaction() as conn:
        return load_match(conn, socket)


def calculate(conn, socket_code, medium):
    socket = get_socket(conn, socket_code, lock=True)
    target = from_row(socket, "target")
    fitted, model_evidence = train(samples(conn, medium))
    conversions = enabled_conversions(conn)
    candidates = []
    for bead in inventory(conn, 150):
        fit = physical_fit(socket, bead)
        dry_lab, calibration = bead_dry_lab(bead, conversions)
        candidate = {"bead_code": bead["code"], "archive_lot": bead["archive_lot"],
                     "available": bead["available"], **fit, "calibration": calibration}
        if dry_lab is None:
            candidates.append({**candidate, "predicted_lab": None, "delta_e76": None,
                               "within_color_tolerance": False})
            continue
        predicted = fitted.predict([(*dry_lab, bead["reflection_pct"])])[0]
        color_delta = round(delta_e(predicted, target), 4)
        candidate.update(predicted_lab=[round(float(value), 4) for value in predicted],
                         delta_e76=color_delta,
                         within_color_tolerance=color_delta <= MAX_CANDIDATE_DELTA)
        candidates.append(candidate)
    candidates.sort(key=lambda row: (row["delta_e76"] is None, not row["fits"], not row["available"],
                                     row["delta_e76"] or 0.0, row["bead_code"]))
    evidence = {"target_lab": [round(value, 4) for value in target],
                "reference": model_evidence,
                "enabled_calibration_batches": sorted(conversions),
                "candidates": candidates}
    queued = conn.execute("""
        SELECT id FROM jobs WHERE kind='bead_match' AND status='queued' AND payload->>'socket'=%s
        """, (socket_code,)).fetchone()
    conn.execute("""
        INSERT INTO repair_matches(job_id,socket,medium,evidence) VALUES (%s,%s,%s,%s)
        """, (queued["id"], socket_code, medium, Jsonb(evidence)))
    return {"socket": socket_code, "medium": medium, "candidate_count": len(candidates),
            "physical_fit_count": sum(row["fits"] for row in candidates)}
