"""Integration test for the calibration flow; runs only when PostgreSQL is reachable."""
import threading
import time
import uuid

import psycopg
import pytest
from psycopg.rows import dict_row

from core.bootstrap import migrate
from core.config import DATABASE_URL
from core.errors import DomainError
from core.jobs import enqueue
from domain.calibration import learn_and_enable
from domain.contracts import BeadIn, Instrument
from domain.demo_calibration import readings
from domain.demo_coupons import coupons
from domain.coupons import insert_sample
from domain.matches import calculate
from domain.stock import registration_batch


def reachable():
    try:
        with psycopg.connect(DATABASE_URL, connect_timeout=2):
            return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not reachable(), reason="PostgreSQL is not reachable")


@pytest.fixture()
def conn():
    migrate()
    connection = psycopg.connect(DATABASE_URL, row_factory=dict_row)
    try:
        yield connection
    finally:
        connection.rollback()
        connection.close()


@pytest.fixture()
def scope(conn):
    suffix = uuid.uuid4().hex[:6].upper()
    admin = conn.execute(
        "INSERT INTO users(username,password,role) VALUES ('cal-tester','x','admin') "
        "ON CONFLICT(username) DO UPDATE SET username=EXCLUDED.username RETURNING id").fetchone()
    conn.execute(
        "INSERT INTO repair_objects(code,object_name,owner_ledger,repair_permitted,received_on) "
        "VALUES (%s,'校准集成测试物件','OWNER-T',true,'2026-11-29')", (f"OBJ-T{suffix}",))
    conn.execute(
        "INSERT INTO empty_sockets(code,object_code,mount_position,bore_mm,seat_depth_mm,"
        "target_r,target_g,target_b,prepared_by) VALUES (%s,%s,'测试孔',8.0,3.2,40,128,142,%s)",
        (f"SEAT-T{suffix}", f"OBJ-T{suffix}", admin["id"]))
    for sample in coupons():
        insert_sample(conn, sample, demo=True)
    return suffix


def add_batch(conn, code, shift_seed_readings):
    conn.execute("INSERT INTO calibration_batches(code,note) VALUES (%s,'集成测试批')", (code,))
    for reading in shift_seed_readings:
        conn.execute(
            "INSERT INTO calibration_cards(batch,card,plate,instrument,r,g,b) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (code, reading["card"], reading["plate"], reading["instrument"], *reading["rgb"]))


def add_bead(conn, code, rgb, instrument, batch):
    conn.execute(
        "INSERT INTO bead_inventory(code,archive_lot,provenance_note,diameter_mm,thickness_mm,"
        "dry_r,dry_g,dry_b,reflection_pct,instrument,calibration_batch) "
        "VALUES (%s,'ARCHIVE-T','集成测试备珠记录',7.82,3.0,%s,%s,%s,32,%s,%s)",
        (code, *rgb, instrument, batch))


def run_match(conn, socket):
    enqueue(conn, "bead_match", {"socket": socket, "medium": "clear-film"})
    calculate(conn, socket, "clear-film")
    return conn.execute(
        "SELECT evidence FROM repair_matches WHERE socket=%s ORDER BY job_id DESC LIMIT 1",
        (socket,)).fetchone()["evidence"]


def candidate(evidence, bead_code):
    return next(row for row in evidence["candidates"] if row["bead_code"] == bead_code)


def test_enable_then_match_applies_registration_batch(conn, scope):
    batch = f"CAL-T{scope}"
    add_batch(conn, batch, readings())
    enabled = learn_and_enable(conn, batch)
    assert enabled["status"] == "enabled"
    assert enabled["validation"]["within_verification_line"] is True
    assert enabled["validation"]["mean_delta_e76"] <= 6.0

    with pytest.raises(DomainError) as again:
        learn_and_enable(conn, batch)
    assert again.value.status == 409

    add_bead(conn, f"BT-{scope}-R", (43, 132, 145), "reference", None)
    add_bead(conn, f"BT-{scope}-N", (50, 127, 148), "new", batch)
    socket = f"SEAT-T{scope}"
    evidence = run_match(conn, socket)

    assert evidence["enabled_calibration_batches"] == [batch]
    reference = candidate(evidence, f"BT-{scope}-R")
    assert reference["calibration"] == {"instrument": "reference", "batch": None, "applied": False}
    converted = candidate(evidence, f"BT-{scope}-N")
    assert converted["calibration"] == {"instrument": "new", "batch": batch, "applied": True}
    assert converted["delta_e76"] is not None and converted["within_color_tolerance"]


def test_collecting_batch_is_skipped_as_a_whole(conn, scope):
    enabled_batch = f"CAL-E{scope}"
    add_batch(conn, enabled_batch, readings())
    learn_and_enable(conn, enabled_batch)
    pending_batch = f"CAL-P{scope}"
    add_batch(conn, pending_batch, readings())

    add_bead(conn, f"BT-{scope}-N1", (50, 127, 148), "new", pending_batch)
    add_bead(conn, f"BT-{scope}-N2", (49, 128, 147), "new", pending_batch)
    add_bead(conn, f"BT-{scope}-OK", (50, 127, 148), "new", enabled_batch)
    evidence = run_match(conn, f"SEAT-T{scope}")

    skipped = [candidate(evidence, f"BT-{scope}-N{n}") for n in (1, 2)]
    assert all(row["delta_e76"] is None and not row["within_color_tolerance"] for row in skipped)
    assert all(row["calibration"] == {"instrument": "new", "batch": pending_batch,
                                      "applied": False} for row in skipped)
    assert candidate(evidence, f"BT-{scope}-OK")["calibration"]["applied"] is True


def test_enable_rejects_inconsistent_pairs(conn, scope):
    batch = f"CAL-X{scope}"
    noisy = [dict(reading, rgb=[(channel + 40) % 256 for channel in reading["rgb"]])
             if reading["instrument"] == "new" and reading["plate"] == "PLATE-2" else reading
             for reading in readings()]
    add_batch(conn, batch, noisy)
    with pytest.raises(DomainError) as exc:
        learn_and_enable(conn, batch)
    assert exc.value.status == 409
    assert conn.execute("SELECT status FROM calibration_batches WHERE code=%s",
                        (batch,)).fetchone()["status"] == "collecting"


def test_enable_requires_three_plates(conn, scope):
    batch = f"CAL-S{scope}"
    add_batch(conn, batch, [reading for reading in readings() if reading["plate"] != "PLATE-3"])
    with pytest.raises(DomainError) as exc:
        learn_and_enable(conn, batch)
    assert exc.value.status == 409


def test_registration_stamps_current_batch(conn, scope):
    batch = f"CAL-T{scope}"
    add_batch(conn, batch, readings())
    body = BeadIn(code=f"BT-{scope}-A", archive_lot="ARCHIVE-T", provenance_note="集成测试登记备珠",
                  diameter_mm=7.8, thickness_mm=3.0, dry_rgb=(50, 127, 148), reflection_pct=32,
                  instrument=Instrument.NEW)
    with pytest.raises(DomainError):
        registration_batch(conn, body)
    learn_and_enable(conn, batch)
    assert registration_batch(conn, body) == batch
    explicit = BeadIn(**{**body.model_dump(), "code": f"BT-{scope}-B", "calibration_batch": batch})
    assert registration_batch(conn, explicit) == batch
    with pytest.raises(ValueError):
        BeadIn(**{**body.model_dump(), "instrument": Instrument.REFERENCE,
                  "calibration_batch": batch})


def test_enable_and_match_race_stays_consistent(conn, scope):
    """A batch enabled mid-run is applied to all its beads or skipped entirely."""
    batch = f"CAL-R{scope}"
    socket = f"SEAT-T{scope}"
    bead_codes = [f"BR-{scope}-{number}" for number in range(3)]
    add_batch(conn, batch, readings())
    for number, code in enumerate(bead_codes):
        add_bead(conn, code, (50 + number, 127, 148), "new", batch)
    conn.commit()
    try:
        def enabler():
            time.sleep(0.03)
            with psycopg.connect(DATABASE_URL, row_factory=dict_row) as other:
                learn_and_enable(other, batch)

        worker = threading.Thread(target=enabler)
        worker.start()
        outcomes = []
        for _ in range(20):
            enqueue(conn, "bead_match", {"socket": socket, "medium": "clear-film"})
            calculate(conn, socket, "clear-film")
            conn.execute("UPDATE jobs SET status='succeeded' WHERE kind='bead_match' AND status='queued'")
            evidence = conn.execute(
                "SELECT evidence FROM repair_matches WHERE socket=%s ORDER BY job_id DESC LIMIT 1",
                (socket,)).fetchone()["evidence"]
            applied = [row["calibration"]["applied"] for row in evidence["candidates"]
                       if row["bead_code"] in bead_codes]
            outcomes.append(applied)
            if any(applied):
                assert batch in evidence["enabled_calibration_batches"]
            time.sleep(0.005)
        worker.join()
        assert all(all(flags) or not any(flags) for flags in outcomes), outcomes
        transitions = sum(1 for before, after in zip(outcomes, outcomes[1:]) if before != after)
        assert transitions <= 1
        assert any(not any(flags) for flags in outcomes)
        assert any(all(flags) for flags in outcomes)
    finally:
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as cleanup:
            for code in bead_codes:
                cleanup.execute("DELETE FROM bead_inventory WHERE code=%s", (code,))
            cleanup.execute("DELETE FROM calibration_cards WHERE batch=%s", (batch,))
            cleanup.execute("DELETE FROM calibration_batches WHERE code=%s", (batch,))
