#!/usr/bin/env bash
# Postgres init script — runs ONCE on first volume creation.
# Creates one database + dedicated user per service (least privilege).
set -euo pipefail

# Required env (passed by docker-compose):
#   AUTH_DB_NAME,  AUTH_DB_USER,  AUTH_DB_PASSWORD
#   IAM_DB_NAME,   IAM_DB_USER,   IAM_DB_PASSWORD
#   OSINT_DB_NAME, OSINT_DB_USER, OSINT_DB_PASSWORD

create_db_and_user() {
  local db="$1" user="$2" password="$3"

  echo "[init] Creating user '$user' and database '$db'"

  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" <<-SQL
    CREATE USER "$user" WITH ENCRYPTED PASSWORD '$password';
    CREATE DATABASE "$db" OWNER "$user" ENCODING 'UTF8' TEMPLATE template0;
    REVOKE CONNECT ON DATABASE "$db" FROM PUBLIC;
    GRANT  CONNECT ON DATABASE "$db" TO "$user";
SQL

  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$db" <<-SQL
    CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
    CREATE EXTENSION IF NOT EXISTS "citext";
    CREATE EXTENSION IF NOT EXISTS "pgcrypto";
    -- Per-DB grants so the service user has the privileges it needs but nothing more
    GRANT USAGE ON SCHEMA public TO "$user";
    GRANT ALL PRIVILEGES ON SCHEMA public TO "$user";
    ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO "$user";
    ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO "$user";
SQL
}

create_db_and_user "$AUTH_DB_NAME"  "$AUTH_DB_USER"  "$AUTH_DB_PASSWORD"
create_db_and_user "$IAM_DB_NAME"   "$IAM_DB_USER"   "$IAM_DB_PASSWORD"
create_db_and_user "$OSINT_DB_NAME" "$OSINT_DB_USER" "$OSINT_DB_PASSWORD"

echo "[init] Done."
