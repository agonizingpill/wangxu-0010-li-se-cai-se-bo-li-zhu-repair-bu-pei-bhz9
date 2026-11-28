CREATE TABLE bead_locks (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    socket text NOT NULL REFERENCES empty_sockets(code),
    bead_code text NOT NULL REFERENCES bead_inventory(code),
    matching_job_id bigint NOT NULL REFERENCES repair_matches(job_id),
    status text NOT NULL DEFAULT 'locked' CHECK(status IN ('locked','withdrawn','witnessed')),
    locked_by bigint NOT NULL REFERENCES users(id),
    locked_at timestamptz NOT NULL DEFAULT now(),
    withdrawn_at timestamptz,
    withdrawal_note text,
    CHECK((status='withdrawn' AND withdrawn_at IS NOT NULL AND withdrawal_note IS NOT NULL)
        OR (status<>'withdrawn' AND withdrawn_at IS NULL AND withdrawal_note IS NULL))
);
CREATE UNIQUE INDEX bead_has_one_active_socket ON bead_locks(bead_code) WHERE status IN ('locked','witnessed');
CREATE UNIQUE INDEX socket_has_one_active_bead ON bead_locks(socket) WHERE status IN ('locked','witnessed');
CREATE TABLE placement_witnesses (
    lock_id bigint PRIMARY KEY REFERENCES bead_locks(id),
    witness_id bigint NOT NULL REFERENCES users(id),
    observed_lab jsonb NOT NULL CHECK(jsonb_typeof(observed_lab)='array'),
    observed_delta_e double precision NOT NULL CHECK(observed_delta_e>=0),
    note text NOT NULL,
    witnessed_at timestamptz NOT NULL DEFAULT now()
);
