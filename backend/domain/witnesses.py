"""Archive simulated final placements under a distinct, color-checked witness."""
from fastapi import APIRouter, Depends, Query
from psycopg.types.json import Jsonb

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain.contracts import LockState, WitnessIn
from domain.intake import get_socket
from domain.lab import delta_e, from_row, to_lab
from domain.reservations import get_lock

router = APIRouter(tags=["Placement witness"])
WITNESS_COLOR_DELTA = 7.0


@router.post("/bead-locks/{lock_id}/witness", status_code=201)
def witness(lock_id: int, body: WitnessIn, actor=Depends(allow("admin"))):
    with transaction() as conn:
        row = get_lock(conn, lock_id, lock=True)
        if row["status"] != LockState.LOCKED:
            raise DomainError(409, "Placement is not awaiting a witness")
        if row["locked_by"] == actor["id"]:
            raise DomainError(409, "Reservation and placement need distinct staff")
        if row["bead_code"] != body.bead_code:
            raise DomainError(409, "Witness bead code differs from the reserved spare")
        seat = get_socket(conn, row["socket"])
        found = to_lab(body.observed_rgb)
        measured_delta = round(delta_e(found, from_row(seat, "target")), 4)
        if measured_delta > WITNESS_COLOR_DELTA:
            raise DomainError(409, "Observed placement does not meet final optical tolerance")
        certificate = conn.execute("""
            INSERT INTO placement_witnesses(lock_id,witness_id,observed_lab,observed_delta_e,note)
            VALUES (%s,%s,%s,%s,%s) RETURNING lock_id,observed_lab,observed_delta_e,note,witnessed_at
            """, (lock_id, actor["id"], Jsonb([round(value, 4) for value in found]),
                  measured_delta, body.note)).fetchone()
        conn.execute("UPDATE bead_locks SET status='witnessed' WHERE id=%s", (lock_id,))
        return {"bead_code": row["bead_code"], "socket": row["socket"], **certificate}


@router.get("/completed-placements")
def completed(artifact: str | None = None, limit: int = Query(20, ge=1, le=100), _actor=Depends(allow())):
    with transaction() as conn:
        rows = conn.execute("""
            SELECT l.id AS lock_id,l.socket,l.bead_code,b.archive_lot,s.object_code,
                   w.observed_lab,w.observed_delta_e,w.note,w.witnessed_at
            FROM placement_witnesses w JOIN bead_locks l ON l.id=w.lock_id
            JOIN empty_sockets s ON s.code=l.socket JOIN bead_inventory b ON b.code=l.bead_code
            WHERE (%s::text IS NULL OR s.object_code=%s) ORDER BY w.witnessed_at DESC,w.lock_id DESC LIMIT %s
            """, (artifact, artifact, limit)).fetchall()
        return {"placements": rows}
