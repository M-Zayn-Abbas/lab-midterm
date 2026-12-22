# ---------- Database: PostgreSQL with our schema built in ----------
FROM postgres:16-alpine

# Every .sql file in this folder runs once, when the data directory is empty (first start)
COPY init.sql /docker-entrypoint-initdb.d/01-init.sql

# POSTGRES_DB / POSTGRES_USER / POSTGRES_PASSWORD are NOT baked in (they are secrets):
# they are passed at run time by docker-compose (.env) or Kubernetes (Secret).

EXPOSE 5432

# Healthy = Postgres accepts connections for our user and database
HEALTHCHECK --interval=5s --timeout=3s --start-period=10s --retries=10 \
  CMD pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB" || exit 1
