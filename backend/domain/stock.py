"""Catalog individual archive beads and calculate simulated mechanical fit."""
from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain.contracts import BeadIn, Instrument

router = APIRouter(prefix="/bead-stock", tags=["Provenance and size shelves"])


def get_bead(conn, code, *, lock=False):
    row = conn.execute("SELECT * FROM bead_inventory WHERE code=%s" + (" FOR UPDATE" if lock else ""),
                       (code,)).fetchone()
    if row is None:
        raise DomainError(404, "Archived spare bead not found")
    return row


def physical_fit(socket, bead):
    side_clearance = round(socket["bore_mm"] - bead["diameter_mm"], 4)
    depth_clearance = round(socket["seat_depth_mm"] - bead["thickness_mm"], 4)
    return {
        "diameter_clearance_mm": side_clearance, "depth_clearance_mm": depth_clearance,
        "fits": 0.05 <= side_clearance <= 0.35 and 0 <= depth_clearance <= 0.6,
    }


def inventory(conn, limit):
    return conn.execute("""
        SELECT b.*,NOT EXISTS(SELECT 1 FROM bead_locks l WHERE l.bead_code=b.code
                                   AND l.status IN ('locked','witnessed')) AS available
        FROM bead_inventory b ORDER BY b.code LIMIT %s
        """, (limit,)).fetchall()


@router.get("")
def shelves(limit: int = Query(40, ge=1, le=150), _actor=Depends(allow())):
    with transaction() as conn:
        return {"beads": inventory(conn, limit)}


def registration_batch(conn, body):
    """Stamp a new-instrument bead with the calibration batch current at registration."""
    if body.instrument == Instrument.REFERENCE:
        return None
    if body.calibration_batch is not None:
        found = conn.execute("SELECT 1 FROM calibration_batches WHERE code=%s",
                             (body.calibration_batch,)).fetchone()
        if found is None:
            raise DomainError(404, "Calibration batch not found")
        return body.calibration_batch
    row = conn.execute("""
        SELECT code FROM calibration_batches WHERE status='enabled'
        ORDER BY enabled_at DESC,code DESC LIMIT 1
        """).fetchone()
    if row is None:
        raise DomainError(409, "No enabled calibration batch is available for the new instrument")
    return row["code"]


@router.post("", status_code=201)
def register_bead(body: BeadIn, _actor=Depends(allow("admin"))):
    with transaction() as conn:
        batch = registration_batch(conn, body)
        return conn.execute("""
            INSERT INTO bead_inventory(code,archive_lot,provenance_note,diameter_mm,thickness_mm,
                                       dry_r,dry_g,dry_b,reflection_pct,instrument,calibration_batch)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *
            """, (body.code, body.archive_lot, body.provenance_note, body.diameter_mm, body.thickness_mm,
                  *body.dry_rgb, body.reflection_pct, body.instrument.value, batch)).fetchone()
