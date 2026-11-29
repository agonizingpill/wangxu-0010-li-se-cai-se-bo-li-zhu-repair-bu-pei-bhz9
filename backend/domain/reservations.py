"""Enforce consent, archived provenance, fit and one active seat per spare bead."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain.contracts import BeadLockIn, LockState, WithdrawalIn
from domain.intake import get_socket
from domain.matches import load_match
from domain.stock import get_bead, physical_fit

router = APIRouter(tags=["Reversible reserve"])
FIELDS = "id,socket,bead_code,matching_job_id,status,locked_at,withdrawn_at,withdrawal_note"


def get_lock(conn, lock_id, *, lock=False):
    row = conn.execute("SELECT * FROM bead_locks WHERE id=%s" + (" FOR UPDATE" if lock else ""),
                       (lock_id,)).fetchone()
    if row is None:
        raise DomainError(404, "Bead reservation not found")
    return row


def eligible(socket, bead, match):
    if not physical_fit(socket, bead)["fits"]:
        raise DomainError(409, "Bead seating dimensions do not fit the documented socket")
    candidate = next((row for row in match["evidence"]["candidates"] if row["bead_code"] == bead["code"]), None)
    if candidate is None:
        raise DomainError(409, "Selected spare bead is not in this matching run")
    if candidate["delta_e76"] is None:
        raise DomainError(409, "Spare bead calibration batch was not enabled for this matching run")
    if not match["evidence"]["reference"]["within_validation_threshold"]:
        raise DomainError(409, "Mock medium has insufficient color validation")
    if not candidate["within_color_tolerance"]:
        raise DomainError(409, "Predicted post-set color exceeds the match tolerance")


@router.post("/sockets/{socket}/locks", status_code=201)
def reserve(socket: str, body: BeadLockIn, actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        seat = get_socket(conn, socket, lock=True)
        if not seat["repair_permitted"]:
            raise DomainError(409, "Owner ledger records exhibit-only permission")
        bead = get_bead(conn, body.bead_code, lock=True)
        match = load_match(conn, socket, body.job_id)
        eligible(seat, bead, match)
        occupied = conn.execute("""
            SELECT 1 FROM bead_locks WHERE status IN ('locked','witnessed') AND (socket=%s OR bead_code=%s)
            """, (socket, body.bead_code)).fetchone()
        if occupied:
            raise DomainError(409, "The spare bead or socket is already reserved or witnessed")
        return conn.execute(f"""
            INSERT INTO bead_locks(socket,bead_code,matching_job_id,locked_by)
            VALUES (%s,%s,%s,%s) RETURNING {FIELDS}
            """, (socket, body.bead_code, body.job_id, actor["id"])).fetchone()


@router.post("/bead-locks/{lock_id}/withdraw")
def withdraw(lock_id: int, body: WithdrawalIn, actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        row = get_lock(conn, lock_id, lock=True)
        if row["status"] != LockState.LOCKED:
            raise DomainError(409, "Only a pending placement reservation can be withdrawn")
        if row["locked_by"] != actor["id"] and actor["role"] != "admin":
            raise DomainError(403, "Only the reserving operator or lead can withdraw")
        return conn.execute(f"""
            UPDATE bead_locks SET status='withdrawn',withdrawn_at=now(),withdrawal_note=%s
            WHERE id=%s RETURNING {FIELDS}
            """, (body.note, lock_id)).fetchone()
