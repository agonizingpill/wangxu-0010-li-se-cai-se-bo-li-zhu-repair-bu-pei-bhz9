CREATE TABLE adhesive_samples (
    code text PRIMARY KEY,
    panel text NOT NULL,
    medium text NOT NULL CHECK (medium IN ('clear-film','neutral-bed')),
    dry_r smallint NOT NULL CHECK (dry_r BETWEEN 0 AND 255),
    dry_g smallint NOT NULL CHECK (dry_g BETWEEN 0 AND 255),
    dry_b smallint NOT NULL CHECK (dry_b BETWEEN 0 AND 255),
    set_r smallint NOT NULL CHECK (set_r BETWEEN 0 AND 255),
    set_g smallint NOT NULL CHECK (set_g BETWEEN 0 AND 255),
    set_b smallint NOT NULL CHECK (set_b BETWEEN 0 AND 255),
    reflection_pct double precision NOT NULL CHECK (reflection_pct BETWEEN 0 AND 100)
);
CREATE INDEX adhesive_panel_samples ON adhesive_samples(medium,panel,code);
CREATE TABLE repair_matches (
    job_id bigint PRIMARY KEY REFERENCES jobs(id),
    socket text NOT NULL REFERENCES empty_sockets(code),
    medium text NOT NULL CHECK (medium IN ('clear-film','neutral-bed')),
    evidence jsonb NOT NULL,
    scored_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX repair_matches_per_socket ON repair_matches(socket,job_id DESC);
CREATE UNIQUE INDEX one_pending_bead_match
    ON jobs((payload->>'socket')) WHERE kind='bead_match' AND status='queued';
