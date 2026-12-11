-- Run interactively as the database administrator in loans_db after migrations.
\set ON_ERROR_STOP on
BEGIN;
SELECT current_database() = 'loans_db' AS correct_database \gset
\if :correct_database
\else
  DO $$ BEGIN RAISE EXCEPTION 'Connect to loans_db first'; END $$;
\endif
CREATE ROLE libra_loan_export NOLOGIN NOINHERIT;
GRANT CONNECT ON DATABASE loans_db TO libra_loan_export;
GRANT USAGE ON SCHEMA public TO libra_loan_export;
GRANT SELECT (id, book_id, book_title, status, borrowed_at, due_at, returned_at, created_at, updated_at)
  ON TABLE public.loans TO libra_loan_export;
ALTER ROLE libra_loan_export SET default_transaction_read_only = on;
\password libra_loan_export
ALTER ROLE libra_loan_export LOGIN;
COMMIT;
