"""Append dry mock-set observations and query the available calibration scope."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain.contracts import Medium, SampleIn

router = APIRouter(prefix="/adhesive-coupons", tags=["Matched mock observations"])


def insert_sample(conn, body: SampleIn, *, demo=False):
    conflict = "ON CONFLICT DO NOTHING" if demo else ""
    return conn.execute(f"""
        INSERT INTO adhesive_samples
            (code,panel,medium,dry_r,dry_g,dry_b,set_r,set_g,set_b,reflection_pct)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) {conflict} RETURNING code,panel,medium
        """, (body.code, body.panel, body.medium.value, *body.dry_rgb, *body.cured_rgb,
              body.reflection_pct)).fetchone()


def samples(conn, medium):
    return conn.execute("""
        SELECT * FROM adhesive_samples WHERE medium=%s ORDER BY panel,code LIMIT 500
        """, (medium,)).fetchall()


@router.post("", status_code=201)
def enter_sample(body: SampleIn, _actor=Depends(allow("admin"))):
    with transaction() as conn:
        return insert_sample(conn, body)


@router.get("/coverage")
def coverage(medium: Medium, _actor=Depends(allow())):
    with transaction() as conn:
        rows = conn.execute("""
            SELECT panel,count(*) AS sample_count FROM adhesive_samples
            WHERE medium=%s GROUP BY panel ORDER BY panel
            """, (medium.value,)).fetchall()
        return {"medium": medium.value, "panels": rows}
