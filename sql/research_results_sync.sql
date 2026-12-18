-- Optional additive deployment. Review and apply through the target project's
-- SQL Editor. This deliberately leaves the manual research_records table alone.
BEGIN;

CREATE TABLE public.diagnostic_lab_results (
    user_id uuid NOT NULL REFERENCES auth.users(id),
    record_id text NOT NULL,
    content_sha256 text NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
    record_type text NOT NULL CHECK (record_type IN ('interview', 'grade')),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    PRIMARY KEY (user_id, record_id)
);
REVOKE ALL ON public.diagnostic_lab_results FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON public.diagnostic_lab_results TO authenticated;
ALTER TABLE public.diagnostic_lab_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.diagnostic_lab_results FORCE ROW LEVEL SECURITY;

CREATE POLICY diagnostic_lab_owner_read ON public.diagnostic_lab_results
    FOR SELECT TO authenticated USING (user_id = auth.uid());
CREATE POLICY diagnostic_lab_owner_insert ON public.diagnostic_lab_results
    FOR INSERT TO authenticated WITH CHECK (user_id = auth.uid());

-- Read-only, caller-privileged report. The client refuses to upload unless all
-- conditions are true. No keys, row content, or other users' IDs are returned.
CREATE FUNCTION public.diagnostic_lab_sync_readiness()
RETURNS jsonb
LANGUAGE sql STABLE SECURITY INVOKER SET search_path = pg_catalog
AS $$
    WITH target AS (
        SELECT oid, relrowsecurity, relforcerowsecurity
        FROM pg_class WHERE oid = 'public.diagnostic_lab_results'::regclass
    ), policies AS (
        SELECT p.*,
          regexp_replace(pg_get_expr(polqual, polrelid), '[[:space:]()]', '', 'g') AS read_rule,
          regexp_replace(pg_get_expr(polwithcheck, polrelid), '[[:space:]()]', '', 'g') AS insert_rule
        FROM pg_policy p JOIN target t ON p.polrelid = t.oid
    )
    SELECT jsonb_build_object(
        'contract', 'diagnostic-lab-sync-v1',
        'authenticated_user', current_user = 'authenticated' AND auth.uid() IS NOT NULL,
        'rls_forced', t.relrowsecurity AND t.relforcerowsecurity,
        'no_bypass', NOT (SELECT rolbypassrls OR rolsuper FROM pg_roles WHERE rolname = current_user),
        'owner_policies', (SELECT count(*) = 2
            AND count(*) FILTER (WHERE polpermissive
                AND polroles = ARRAY['authenticated'::regrole::oid]
                AND polcmd = 'r' AND read_rule = 'user_id=auth.uid' AND polwithcheck IS NULL) = 1
            AND count(*) FILTER (WHERE polpermissive
                AND polroles = ARRAY['authenticated'::regrole::oid]
                AND polcmd = 'a' AND insert_rule = 'user_id=auth.uid' AND polqual IS NULL) = 1
            FROM policies),
        'access_grants', has_schema_privilege('authenticated', 'public', 'USAGE')
            AND has_table_privilege('authenticated', t.oid, 'SELECT')
            AND has_table_privilege('authenticated', t.oid, 'INSERT')
            AND NOT has_any_column_privilege('authenticated', t.oid, 'UPDATE')
            AND NOT has_table_privilege('authenticated', t.oid, 'DELETE, TRUNCATE, TRIGGER')
            AND NOT has_any_column_privilege('anon', t.oid, 'SELECT, INSERT, UPDATE, REFERENCES')
            AND NOT has_table_privilege('anon', t.oid, 'DELETE, TRUNCATE, TRIGGER'),
        'unique_key', EXISTS (
            SELECT 1 FROM pg_constraint c WHERE c.conrelid = t.oid AND c.contype = 'p'
              AND NOT c.condeferrable AND c.convalidated
              AND c.conkey = ARRAY[
                (SELECT attnum FROM pg_attribute WHERE attrelid = t.oid AND attname = 'user_id'),
                (SELECT attnum FROM pg_attribute WHERE attrelid = t.oid AND attname = 'record_id')
              ]
        ),
        'no_custom_triggers', NOT EXISTS (
            SELECT 1 FROM pg_trigger WHERE tgrelid = t.oid AND NOT tgisinternal
        )
    ) FROM target t;
$$;

REVOKE ALL ON FUNCTION public.diagnostic_lab_sync_readiness() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.diagnostic_lab_sync_readiness() TO authenticated;

COMMIT;
