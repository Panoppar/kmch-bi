#!/bin/bash
# Runs once, when warehouse-db first boots on an empty volume (sourced by the
# mysql image's entrypoint from /docker-entrypoint-initdb.d). Fills the
# '@NAME@' password placeholders in 00_init_schemas_and_grants.sql from the
# container's environment (set from .env in docker-compose.yml), escaped for a
# SQL string, and runs the result. Stops the first boot if a password is unset.
# Sourced, not executed: no `set -e/-u` here, they would leak into the entrypoint.

template=/opt/kmch-bi/00_init_schemas_and_grants.sql
for name in DWH_DB_PASSWORD DWH_METABASE_RO_PASSWORD DWH_METABASE_APP_PASSWORD \
            DWH_KMCH_ML_RO_PASSWORD DWH_KMCH_ML_RW_PASSWORD; do
    if [ -z "${!name:-}" ]; then
        echo "00_init_schemas_and_grants.sh: $name is not set (check .env)" >&2
        exit 1
    fi
done

rendered=$(awk '
    function sqlstr(s) { gsub(/\\/, "\\\\", s); gsub(/\047/, "\\\047", s); return s }
    {
        out = ""; line = $0
        while (match(line, /@DWH_[A-Z0-9_]*PASSWORD@/)) {
            name = substr(line, RSTART + 1, RLENGTH - 2)
            if (!(name in ENVIRON)) { print "unknown placeholder @" name "@" > "/dev/stderr"; exit 1 }
            out = out substr(line, 1, RSTART - 1) sqlstr(ENVIRON[name])
            line = substr(line, RSTART + RLENGTH)
        }
        print out line
    }' "$template") || { echo "00_init_schemas_and_grants.sh: could not fill $template" >&2; exit 1; }

if declare -F docker_process_sql >/dev/null; then
    docker_process_sql <<<"$rendered"
else
    mysql --protocol=socket -uroot -p"${MYSQL_ROOT_PASSWORD}" <<<"$rendered"
fi
