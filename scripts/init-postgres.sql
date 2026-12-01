-- Run with psql -d postgres -f scripts/init-postgres.sql using a database administrator.
-- Set LIBRA_USERS_DB_PASSWORD and LIBRA_LOANS_DB_PASSWORD in the process environment first.
\set ON_ERROR_STOP on
\getenv users_password LIBRA_USERS_DB_PASSWORD
\getenv loans_password LIBRA_LOANS_DB_PASSWORD
\if :{?users_password}
\else
  DO $$ BEGIN RAISE EXCEPTION 'Set LIBRA_USERS_DB_PASSWORD'; END $$;
\endif
\if :{?loans_password}
\else
  DO $$ BEGIN RAISE EXCEPTION 'Set LIBRA_LOANS_DB_PASSWORD'; END $$;
\endif
SELECT length(:'users_password') >= 12 AND length(:'loans_password') >= 12 AS password_lengths_valid \gset
\if :password_lengths_valid
\else
  DO $$ BEGIN RAISE EXCEPTION 'Use database passwords of at least 12 characters'; END $$;
\endif
SELECT format('CREATE ROLE libra_users LOGIN PASSWORD %L', :'users_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'libra_users') \gexec
SELECT format('CREATE ROLE libra_loans LOGIN PASSWORD %L', :'loans_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'libra_loans') \gexec
SELECT 'CREATE DATABASE users_db OWNER libra_users'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'users_db') \gexec
SELECT 'CREATE DATABASE loans_db OWNER libra_loans'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'loans_db') \gexec
REVOKE CONNECT ON DATABASE users_db FROM PUBLIC;
REVOKE CONNECT ON DATABASE loans_db FROM PUBLIC;
GRANT CONNECT ON DATABASE users_db TO libra_users;
GRANT CONNECT ON DATABASE loans_db TO libra_loans;
\connect users_db
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO libra_users;
\connect loans_db
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO libra_loans;
