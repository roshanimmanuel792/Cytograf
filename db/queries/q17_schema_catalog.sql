-- Q17: live schema catalogue for the site. Exact row count per table via query_to_xml (dynamic SQL without PL/pgSQL),
-- plus constraint counts by kind, indexes and triggers from the system catalogs.
SELECT c.relname AS table_name,
       (xpath('/row/n/text()', query_to_xml(format('SELECT count(*) AS n FROM %I', c.relname), false, true, '')))[1]::text::bigint AS n_rows,
       count(DISTINCT k.oid) FILTER (WHERE k.contype = 'p') AS n_pk,
       count(DISTINCT k.oid) FILTER (WHERE k.contype = 'f') AS n_fk,
       count(DISTINCT k.oid) FILTER (WHERE k.contype = 'u') AS n_unique,
       count(DISTINCT k.oid) FILTER (WHERE k.contype = 'c') AS n_check,
       (SELECT count(*) FROM pg_index i WHERE i.indrelid = c.oid) AS n_indexes,
       (SELECT count(*) FROM pg_trigger t WHERE t.tgrelid = c.oid AND NOT t.tgisinternal) AS n_triggers
FROM pg_class c
LEFT JOIN pg_constraint k ON k.conrelid = c.oid
WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'r' AND c.relname <> 'alembic_version'
GROUP BY c.oid, c.relname
ORDER BY c.relname
