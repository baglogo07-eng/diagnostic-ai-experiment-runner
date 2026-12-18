-- Run in the Supabase SQL Editor. Reads catalog metadata only.
-- Policy expressions are shown for review against the intended authenticated
-- user and record type. This report does not impersonate a JWT or test writes.
WITH target AS (
    SELECT c.oid, c.relnamespace, c.relrowsecurity, c.relforcerowsecurity
    FROM pg_catalog.pg_class AS c
    JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
      AND c.relname = 'research_records'
      AND c.relkind IN ('r', 'p')
),
indexed_keys AS (
    SELECT i.indexrelid, i.indisvalid, i.indisready, i.indimmediate,
           i.indpred IS NOT NULL AS is_partial,
           ARRAY(
               SELECT COALESCE(a.attname::text, '<expression>')
               FROM unnest(i.indkey) WITH ORDINALITY AS k(attnum, position)
               LEFT JOIN pg_catalog.pg_attribute AS a
                   ON a.attrelid = i.indrelid AND a.attnum = k.attnum
               WHERE k.position <= i.indnkeyatts
               ORDER BY COALESCE(a.attname::text, '<expression>')
           ) AS key_columns
    FROM target AS t
    JOIN pg_catalog.pg_index AS i ON i.indrelid = t.oid
    WHERE i.indisunique
),
matching_indexes AS (
    SELECT i.indexrelid::regclass::text AS index_name,
           c.conname AS constraint_name,
           pg_get_indexdef(i.indexrelid) AS definition,
           i.is_partial, i.indisvalid AS is_valid, i.indisready AS is_ready,
           i.indimmediate AS is_immediate,
           (NOT i.is_partial AND i.indisvalid AND i.indisready AND i.indimmediate)
               AS usable_for_sync
    FROM indexed_keys AS i
    LEFT JOIN pg_catalog.pg_constraint AS c
        ON c.conindid = i.indexrelid AND c.contype IN ('p', 'u')
    WHERE i.key_columns = ARRAY['record_id', 'record_type', 'user_id']
),
policies AS (
    SELECT policyname, permissive, roles, cmd,
           qual AS using_expression, with_check AS with_check_expression
    FROM pg_catalog.pg_policies
    WHERE schemaname = 'public' AND tablename = 'research_records'
),
api_roles AS (
    SELECT expected.role_name, r.oid, r.rolbypassrls
    FROM (VALUES ('anon'), ('authenticated'), ('service_role')) AS expected(role_name)
    LEFT JOIN pg_catalog.pg_roles AS r ON r.rolname = expected.role_name
),
role_grants AS (
    SELECT r.role_name, r.oid IS NOT NULL AS role_exists, r.rolbypassrls AS bypasses_rls,
           has_schema_privilege(r.oid, t.relnamespace, 'USAGE') AS schema_usage,
           has_table_privilege(r.oid, t.oid, 'INSERT') AS table_insert,
           has_table_privilege(r.oid, t.oid, 'SELECT') AS table_select,
           (
               SELECT bool_and(CASE WHEN a.attnum IS NULL THEN false ELSE
                   has_column_privilege(r.oid, t.oid, a.attnum, 'INSERT') END)
               FROM (VALUES ('user_id'), ('record_type'), ('record_id'),
                            ('payload'), ('updated_at')) AS required(column_name)
               LEFT JOIN pg_catalog.pg_attribute AS a
                   ON a.attrelid = t.oid AND a.attname = required.column_name
                   AND a.attnum > 0 AND NOT a.attisdropped
           ) AS insert_sync_columns,
           (
               SELECT bool_and(CASE WHEN a.attnum IS NULL THEN false ELSE
                   has_column_privilege(r.oid, t.oid, a.attnum, 'SELECT') END)
               FROM (VALUES ('user_id'), ('record_type'), ('record_id')) AS required(column_name)
               LEFT JOIN pg_catalog.pg_attribute AS a
                   ON a.attrelid = t.oid AND a.attname = required.column_name
                   AND a.attnum > 0 AND NOT a.attisdropped
           ) AS select_conflict_and_return_columns
    FROM api_roles AS r
    LEFT JOIN target AS t ON true
)
SELECT EXISTS (SELECT 1 FROM target) AS table_exists,
       (SELECT relrowsecurity FROM target) AS rls_enabled,
       (SELECT relforcerowsecurity FROM target) AS rls_forced,
       -- A matching deferrable index can make ON CONFLICT fail even when
       -- an immediate matching index exists alongside it.
       COALESCE((SELECT bool_or(usable_for_sync)
                        AND NOT bool_or(is_valid AND NOT is_partial AND NOT is_immediate)
                 FROM matching_indexes), false) AS sync_conflict_target_usable,
       COALESCE((SELECT jsonb_agg(to_jsonb(i) ORDER BY index_name)
                 FROM matching_indexes AS i), '[]'::jsonb) AS matching_unique_indexes,
       COALESCE((SELECT jsonb_agg(to_jsonb(p) ORDER BY policyname)
                 FROM policies AS p), '[]'::jsonb) AS rls_policies,
       (SELECT jsonb_agg(to_jsonb(g) ORDER BY role_name)
        FROM role_grants AS g) AS effective_api_grants;
