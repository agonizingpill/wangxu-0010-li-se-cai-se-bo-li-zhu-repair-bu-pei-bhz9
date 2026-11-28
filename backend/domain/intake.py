"""Restoration consent and documentation of each missing glass bead seat."""
from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain.contracts import ObjectIn, SocketIn

router = APIRouter(tags=["Accession and vacant seats"])
SOCKET_FIELDS = "code,object_code,mount_position,bore_mm,seat_depth_mm,target_r,target_g,target_b"


def get_socket(conn, code, *, lock=False):
    query = """
        SELECT s.*,o.repair_permitted,o.object_name FROM empty_sockets s
        JOIN repair_objects o ON o.code=s.object_code WHERE s.code=%s
        """
    row = conn.execute(query + (" FOR UPDATE OF s" if lock else ""), (code,)).fetchone()
    if row is None:
        raise DomainError(404, "Vacant seat not found")
    return row


@router.get("/artifacts")
def artifacts(limit: int = Query(25, ge=1, le=100), _actor=Depends(allow())):
    with transaction() as conn:
        rows = conn.execute("""
            SELECT o.code,o.object_name,o.owner_ledger,o.repair_permitted,o.received_on,count(s.code) AS empty_seats
            FROM repair_objects o LEFT JOIN empty_sockets s ON s.object_code=o.code
            GROUP BY o.code ORDER BY o.received_on DESC,o.code LIMIT %s
            """, (limit,)).fetchall()
        return {"artifacts": rows}


@router.post("/artifacts", status_code=201)
def add_artifact(body: ObjectIn, _actor=Depends(allow("admin"))):
    with transaction() as conn:
        return conn.execute("""
            INSERT INTO repair_objects(code,object_name,owner_ledger,repair_permitted,received_on)
            VALUES (%s,%s,%s,%s,%s) RETURNING *
            """, (body.code, body.object_name, body.owner_ledger, body.repair_permitted, body.received_on)).fetchone()


@router.post("/artifacts/{object_code}/sockets", status_code=201)
def log_socket(object_code: str, body: SocketIn, actor=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return conn.execute(f"""
            INSERT INTO empty_sockets(code,object_code,mount_position,bore_mm,seat_depth_mm,
                target_r,target_g,target_b,prepared_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING {SOCKET_FIELDS}
            """, (body.code, object_code, body.mount_position, body.bore_mm, body.seat_depth_mm,
                  *body.target_rgb, actor["id"])).fetchone()


@router.get("/sockets/{code}")
def socket_detail(code: str, _actor=Depends(allow())):
    with transaction() as conn:
        socket = get_socket(conn, code)
        socket.pop("prepared_by")
        placement = conn.execute("""
            SELECT id,bead_code,status FROM bead_locks WHERE socket=%s AND status<>'withdrawn'
            """, (code,)).fetchone()
        return {**socket, "placement": placement}
