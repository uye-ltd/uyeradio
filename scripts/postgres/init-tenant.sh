#!/bin/sh
# Provision the uyeradio tenant on first start of the local Postgres container, mirroring
# infra-postgres postgres/tenant.sql: database `uyeradio` owned by `uyeradio_owner` (migrations),
# runtime role `uyeradio_app` limited to row access in tables the owner creates.
# The postgres image runs this once, when the data volume is empty.
set -eu

psql --set ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
  --set owner_password="$UYERADIO_OWNER_PASSWORD" \
  --set app_password="$UYERADIO_APP_PASSWORD" <<'SQL'
CREATE ROLE uyeradio_owner LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'owner_password';
CREATE ROLE uyeradio_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'app_password';
CREATE DATABASE uyeradio OWNER uyeradio_owner;
ALTER DATABASE uyeradio CONNECTION LIMIT 20;
REVOKE ALL ON DATABASE uyeradio FROM PUBLIC;
GRANT CONNECT, TEMPORARY ON DATABASE uyeradio TO uyeradio_app;

\connect uyeradio
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO uyeradio_app;
ALTER DEFAULT PRIVILEGES FOR ROLE uyeradio_owner
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO uyeradio_app;
ALTER DEFAULT PRIVILEGES FOR ROLE uyeradio_owner
  GRANT USAGE, SELECT ON SEQUENCES TO uyeradio_app;
ALTER DEFAULT PRIVILEGES FOR ROLE uyeradio_owner
  GRANT EXECUTE ON FUNCTIONS TO uyeradio_app;
SQL
