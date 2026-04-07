-- Fractional Shares Migration
-- Run against existing databases to update column types.
-- Existing integer values convert losslessly to NUMERIC(18, 2).

ALTER TABLE trades ALTER COLUMN quantity TYPE NUMERIC(18, 2);
ALTER TABLE holdings ALTER COLUMN quantity TYPE NUMERIC(18, 2);
ALTER TABLE trades ADD COLUMN IF NOT EXISTS amount NUMERIC(18, 2);
