-- FKs whose child columns are NOT a leading prefix of any index on the child table.
SELECT c.conrelid::regclass AS child, c.conname,
       (SELECT string_agg(a.attname, ', ' ORDER BY k.ord) FROM unnest(c.conkey) WITH ORDINALITY k(attnum, ord)
          JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.attnum) AS fk_columns,
       c.confrelid::regclass AS parent,
       EXISTS (SELECT 1 FROM pg_index i
               WHERE i.indrelid = c.conrelid
                 AND (i.indkey::int2[])[0:cardinality(c.conkey) - 1] @> c.conkey
                 AND (i.indkey::int2[])[0:cardinality(c.conkey) - 1] <@ c.conkey) AS covered
FROM pg_constraint c
WHERE c.contype = 'f' AND c.connamespace = 'public'::regnamespace
ORDER BY covered, c.conrelid::regclass::text, c.conname;
SELECT pg_size_pretty(pg_database_size(current_database())) AS fixture_db_size;
