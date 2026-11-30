-- Inspection batches freeze the reference samples used for every judgment of
-- their return cells, and record whether the shared polarimeter channels were
-- approved as normal or reversed.
CREATE TABLE inspection_batches(
    code text PRIMARY KEY,
    circuit_code text NOT NULL REFERENCES fountain_circuits(code),
    reference_digest text NOT NULL CHECK(length(reference_digest)=64),
    opened_by text REFERENCES users(username),
    opened_at timestamptz NOT NULL DEFAULT now(),
    approved_orientation text CHECK(approved_orientation IN ('normal','reversed')),
    approved_by text REFERENCES users(username),
    approved_at timestamptz,
    CHECK((approved_orientation IS NULL)=(approved_by IS NULL)),
    CHECK((approved_orientation IS NULL)=(approved_at IS NULL)));
CREATE UNIQUE INDEX inspection_batches_open ON inspection_batches(circuit_code)
    WHERE approved_orientation IS NULL;
CREATE TABLE batch_reference_examples(
    batch_code text NOT NULL REFERENCES inspection_batches(code),
    code text NOT NULL, vertical float NOT NULL, horizontal float NOT NULL,
    red float NOT NULL, nir float NOT NULL, roughness float NOT NULL,
    class text NOT NULL CHECK(class IN ('leaf','shadow')),
    PRIMARY KEY(batch_code,code));
ALTER TABLE grid_alerts ADD COLUMN batch_code text REFERENCES inspection_batches(code);
CREATE INDEX grid_alerts_batch ON grid_alerts(batch_code);
ALTER TABLE spectral_diagnoses ADD COLUMN method text NOT NULL DEFAULT 'single'
    CHECK(method IN ('single','dual','confirmed'));
ALTER TABLE spectral_diagnoses ADD COLUMN orientation_scores jsonb;
ALTER TABLE spectral_diagnoses ADD COLUMN batch_code text REFERENCES inspection_batches(code);
ALTER TABLE spectral_diagnoses ADD COLUMN confirmed boolean NOT NULL DEFAULT false;
CREATE TABLE diagnosis_voids(
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    alert_code text NOT NULL UNIQUE REFERENCES grid_alerts(code),
    reason text NOT NULL,
    voided_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE signing_suspensions(
    alert_code text PRIMARY KEY REFERENCES grid_alerts(code),
    reason text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now());
ALTER TABLE grid_closures ADD COLUMN orientation text
    CHECK(orientation IN ('normal','reversed','dual'));
ALTER TABLE grid_closures ADD COLUMN scores jsonb;
ALTER TABLE grid_closures ADD COLUMN dry_view_ref text;
ALTER TABLE grid_closures ADD COLUMN batch_code text REFERENCES inspection_batches(code);
