CREATE TABLE repair_objects (
    code text PRIMARY KEY,
    object_name text NOT NULL,
    owner_ledger text NOT NULL,
    repair_permitted boolean NOT NULL,
    received_on date NOT NULL
);
CREATE TABLE empty_sockets (
    code text PRIMARY KEY,
    object_code text NOT NULL REFERENCES repair_objects(code),
    mount_position text NOT NULL,
    bore_mm double precision NOT NULL CHECK (bore_mm BETWEEN 1 AND 32),
    seat_depth_mm double precision NOT NULL CHECK (seat_depth_mm BETWEEN 0.5 AND 25),
    target_r smallint NOT NULL CHECK (target_r BETWEEN 0 AND 255),
    target_g smallint NOT NULL CHECK (target_g BETWEEN 0 AND 255),
    target_b smallint NOT NULL CHECK (target_b BETWEEN 0 AND 255),
    prepared_by bigint NOT NULL REFERENCES users(id),
    UNIQUE(object_code,mount_position)
);
CREATE TABLE bead_inventory (
    code text PRIMARY KEY,
    archive_lot text NOT NULL,
    provenance_note text NOT NULL,
    diameter_mm double precision NOT NULL CHECK (diameter_mm BETWEEN 1 AND 35),
    thickness_mm double precision NOT NULL CHECK (thickness_mm BETWEEN 0.5 AND 30),
    dry_r smallint NOT NULL CHECK (dry_r BETWEEN 0 AND 255),
    dry_g smallint NOT NULL CHECK (dry_g BETWEEN 0 AND 255),
    dry_b smallint NOT NULL CHECK (dry_b BETWEEN 0 AND 255),
    reflection_pct double precision NOT NULL CHECK (reflection_pct BETWEEN 0 AND 100)
);
