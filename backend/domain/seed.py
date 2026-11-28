"""Populate permission-ledger examples, spare beads and optical calibration."""
from domain.coupons import insert_sample
from domain.demo_coupons import coupons


def seed(conn):
    conn.execute("""
        INSERT INTO repair_objects(code,object_name,owner_ledger,repair_permitted,received_on)
        VALUES ('CHAIN-17','南桥馆玻璃珠披饰','OWNER-431',true,'2026-11-29'),
               ('CHAIN-18','借展的蓝珠臂环','OWNER-608',false,'2026-11-28')
        ON CONFLICT DO NOTHING
        """)
    worker = conn.execute("SELECT id FROM users WHERE username='operator'").fetchone()["id"]
    conn.execute("""
        INSERT INTO empty_sockets(code,object_code,mount_position,bore_mm,seat_depth_mm,target_r,target_g,target_b,prepared_by)
        VALUES ('SEAT-P7','CHAIN-17','右侧第七孔',8.0,3.2,40,128,142,%s),
               ('SEAT-L2','CHAIN-18','内缘第二孔',8.0,3.2,40,128,142,%s)
        ON CONFLICT DO NOTHING
        """, (worker, worker))
    conn.execute("""
        INSERT INTO bead_inventory(code,archive_lot,provenance_note,diameter_mm,thickness_mm,
                                   dry_r,dry_g,dry_b,reflection_pct)
        VALUES ('BEAD-POND','ARCHIVE-70','1926年账册内注明的同系列备珠',7.81,3.01,43,132,145,32),
               ('BEAD-WIDE','ARCHIVE-70','封存账册中的加大替片',8.65,3.03,43,132,145,33),
               ('BEAD-LIME','ARCHIVE-23','旧橱标签内的黄绿色玻璃珠',7.85,3.01,101,156,56,42),
               ('BEAD-TEAL','ARCHIVE-71','修复室配件册中的青绿色备珠',7.80,2.94,46,131,143,34)
        ON CONFLICT DO NOTHING
        """)
    for body in coupons():
        insert_sample(conn, body, demo=True)
