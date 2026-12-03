-- Issue #147: covering index for barcode_scans.pairing_id FK lookups.
-- Run outside a transaction. Safe to run repeatedly.
CREATE INDEX CONCURRENTLY IF NOT EXISTS barcode_scans_pairing_id_idx
    ON public.barcode_scans (pairing_id);
