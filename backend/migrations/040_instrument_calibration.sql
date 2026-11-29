CREATE TABLE calibration_batches (
    code text PRIMARY KEY,
    note text NOT NULL DEFAULT '',
    status text NOT NULL DEFAULT 'collecting' CHECK (status IN ('collecting','enabled')),
    conversion jsonb,
    validation jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    enabled_at timestamptz,
    CHECK((status='enabled' AND conversion IS NOT NULL AND validation IS NOT NULL AND enabled_at IS NOT NULL)
        OR (status='collecting' AND conversion IS NULL AND validation IS NULL AND enabled_at IS NULL))
);
CREATE TABLE calibration_cards (
    batch text NOT NULL REFERENCES calibration_batches(code),
    card text NOT NULL,
    plate text NOT NULL,
    instrument text NOT NULL CHECK (instrument IN ('reference','new')),
    r smallint NOT NULL CHECK (r BETWEEN 0 AND 255),
    g smallint NOT NULL CHECK (g BETWEEN 0 AND 255),
    b smallint NOT NULL CHECK (b BETWEEN 0 AND 255),
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (batch,card,instrument)
);
CREATE INDEX calibration_cards_by_plate ON calibration_cards(batch,plate,card);
ALTER TABLE bead_inventory
    ADD COLUMN instrument text NOT NULL DEFAULT 'reference' CHECK (instrument IN ('reference','new')),
    ADD COLUMN calibration_batch text REFERENCES calibration_batches(code),
    ADD CONSTRAINT bead_calibration_matches_instrument
        CHECK ((instrument='reference' AND calibration_batch IS NULL)
            OR (instrument='new' AND calibration_batch IS NOT NULL));
